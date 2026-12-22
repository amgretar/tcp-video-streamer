"""Pin DJI Liveview IPv4 traffic to an active Windows Wi-Fi interface."""

import ctypes as C
from ipaddress import IPv4Address, IPv4Network
import socket


IP_UNICAST_IF = 31  # Winsock ws2ipdef.h, absent from the bundled Python
IF_TYPE_IEEE80211 = 71
IF_OPER_STATUS_UP = 1
IP_DAD_STATE_PREFERRED = 4
GAA_FLAG_INCLUDE_GATEWAYS = 0x80
ERROR_BUFFER_OVERFLOW = 111
ERROR_NO_DATA = 232

# Windows SDK iptypes.h. Only the leading fields through FirstGatewayAddress
# are needed. Leave unused strings as opaque pointers, including adapter names.
DWORD, PTR = C.c_uint32, C.c_void_p


class _Adapter(C.Structure):
    _fields_ = [
        ("length", DWORD), ("index", DWORD), ("next", PTR), ("name", PTR),
        ("unicast", PTR), ("anycast", PTR), ("multicast", PTR), ("dns", PTR),
        ("suffix", PTR), ("description", PTR), ("friendly", PTR),
        ("mac", C.c_ubyte * 8), ("mac_length", DWORD), ("flags", DWORD),
        ("mtu", DWORD), ("kind", DWORD), ("status", DWORD), ("ipv6_index", DWORD),
        ("zones", DWORD * 16), ("prefixes", PTR), ("tx", C.c_uint64),
        ("rx", C.c_uint64), ("wins", PTR), ("gateways", PTR),
    ]


class _Address(C.Structure):
    # IP_ADAPTER_GATEWAY_ADDRESS_LH and IP_ADAPTER_UNICAST_ADDRESS_LH
    # start with the same header and SOCKET_ADDRESS.
    _fields_ = [("length", DWORD), ("flags", DWORD), ("next", PTR),
                ("sockaddr", PTR), ("size", C.c_int)]

    def ipv4(self):
        if self.sockaddr and self.size >= 16:
            raw = C.string_at(self.sockaddr, 8)
            if int.from_bytes(raw[:2], "little") == socket.AF_INET:
                return IPv4Address(raw[4:8])


class _Unicast(_Address):
    _fields_ = [
        ("origin", DWORD), ("suffix_origin", DWORD), ("dad", DWORD),
        ("valid", DWORD), ("preferred", DWORD), ("lease", DWORD),
        ("prefix", C.c_ubyte),
    ]


def _walk(ptr, record):
    while ptr:
        item = C.cast(ptr, C.POINTER(record)).contents
        if item.length >= C.sizeof(record):
            yield item
        ptr = item.next


def _adapters():
    """Keep the backing buffer alive while walking its links on each join."""
    query = C.WinDLL("iphlpapi.dll", winmode=0x800).GetAdaptersAddresses
    query.argtypes = DWORD, DWORD, PTR, PTR, C.POINTER(DWORD)
    query.restype = DWORD
    size = DWORD(15 * 1024)
    for _ in range(3):
        buf = C.create_string_buffer(size.value)
        code = query(socket.AF_INET, GAA_FLAG_INCLUDE_GATEWAYS, None, buf, C.byref(size))
        if code == 0:
            yield from _walk(C.addressof(buf), _Adapter)
            return
        if code == ERROR_NO_DATA:
            return
        if code != ERROR_BUFFER_OVERFLOW:
            raise C.WinError(code)
    raise OSError("Network adapters changed. Check the goggles Wi-Fi connection.")


def _select(peer):
    matches, gateways = set(), set()
    for adapter in _adapters():
        if (adapter.kind != IF_TYPE_IEEE80211 or adapter.status != IF_OPER_STATUS_UP
                or not adapter.index):
            continue
        for addr in _walk(adapter.unicast, _Unicast):
            if addr.dad != IP_DAD_STATE_PREFERRED or not 1 <= addr.prefix <= 32:
                continue
            local = addr.ipv4()
            if local is None or local == peer or peer not in IPv4Network((local, addr.prefix), strict=False):
                continue
            match = adapter.index, str(local)
            matches.add(match)
            if any(g.ipv4() == peer for g in _walk(adapter.gateways, _Address)):
                gateways.add(match)
    choices = gateways or matches
    if not choices:
        raise OSError(f"No active Wi-Fi link to {peer}. Join the goggles Wi-Fi and check the IP.")
    if len(choices) != 1:
        raise OSError(f"Multiple Wi-Fi addresses match {peer}. Keep one matching Wi-Fi link active.")
    return choices.pop()


def bind_wifi(sock, host):
    """Call before UDP connect. Failure must close this socket and retry."""
    peer = IPv4Address(host)
    if peer.is_loopback:
        sock.bind(("127.0.0.1", 0))
        return "Loopback (127.0.0.1)"
    index, local = _select(peer)
    # IP_UNICAST_IF takes an index in network byte order. The local bind
    # also fixes the source address and the destination for incoming replies.
    try:
        sock.setsockopt(socket.IPPROTO_IP, IP_UNICAST_IF, index.to_bytes(4, "big"))
        sock.bind((local, 0))
    except OSError as exc:
        raise OSError(f"Cannot bind Wi-Fi interface {index} ({local}). Check the goggles Wi-Fi. {exc}") from exc
    return f"Wi-Fi interface {index} ({local})"


def _quality_fields(data):
    """Read the fixed WLAN_REALTIME_CONNECTION_QUALITY and first link prefixes."""
    import struct
    if len(data) < 24:
        return ""
    phy, quality, rx, tx, mlo, links = struct.unpack_from("<6I", data)
    fields = [f"signal {quality}%"] if quality <= 100 else []
    for label, rate in (("RX", rx), ("TX", tx)):
        if 0 < rate < 0xffffffff:
            fields.append(f"{label} {rate/1000:g} Mbps")
    if links and len(data) >= 40:
        # UCHAR link ID, 3 padding bytes, center frequency, bandwidth, RSSI.
        freq, width, rssi = struct.unpack_from("<IIi", data, 28)
        # The SDK calls this field MHz but documents kHz. Handle both scales.
        mhz = freq / 1000 if freq >= 1_000_000 else freq
        if phy != 1 and 2000 <= mhz <= 71000:
            fields.append(f"{mhz:g} MHz")
        if -127 <= rssi < 0:
            fields.append(f"{rssi} dBm")
        if mlo and links > 1:
            fields.append(f"first of {links} links")
    return ", ".join(fields)


def _realtime_quality(index):
    """Query opcode 19 only. No scan or location-sensitive connection query."""
    ip = C.WinDLL("iphlpapi.dll", winmode=0x800)
    wlan = C.WinDLL("wlanapi.dll", winmode=0x800)
    luid, guid = C.c_uint64(), (DWORD * 4)()
    ip.ConvertInterfaceIndexToLuid.argtypes = DWORD, PTR
    ip.ConvertInterfaceLuidToGuid.argtypes = PTR, PTR
    if (ip.ConvertInterfaceIndexToLuid(index, C.byref(luid))
            or ip.ConvertInterfaceLuidToGuid(C.byref(luid), C.byref(guid))):
        return ""
    wlan.WlanOpenHandle.argtypes = DWORD, PTR, PTR, PTR
    wlan.WlanCloseHandle.argtypes = PTR, PTR
    wlan.WlanQueryInterface.argtypes = PTR, PTR, DWORD, PTR, PTR, PTR, PTR
    wlan.WlanFreeMemory.argtypes = (PTR,)
    wlan.WlanFreeMemory.restype = None
    version, handle = DWORD(), PTR()
    if wlan.WlanOpenHandle(2, None, C.byref(version), C.byref(handle)):
        return ""
    try:
        size, buf = DWORD(), PTR()
        rc = wlan.WlanQueryInterface(handle, C.byref(guid), 19, None,
                                     C.byref(size), C.byref(buf), None)
        if rc or not buf:
            return ""
        try:
            return _quality_fields(C.string_at(buf, min(size.value, 40)))
        finally:
            wlan.WlanFreeMemory(buf)
    finally:
        wlan.WlanCloseHandle(handle, None)


def link_quality(index):
    """Best-effort association metrics for the log worker, never the UDP loop."""
    unavailable = "Wi-Fi link quality unavailable"
    if not isinstance(index, int) or not 0 < index <= 0xffffffff:
        return unavailable
    try:
        sample = _realtime_quality(index)
        if sample:
            return sample
    except (OSError, AttributeError):
        pass
    # Earlier Windows versions may supply only link speeds, in bits per second.
    try:
        for adapter in _adapters():
            if (adapter.index == index and adapter.kind == IF_TYPE_IEEE80211
                    and adapter.status == IF_OPER_STATUS_UP):
                rates = [f"{label} {rate/1e6:g} Mbps"
                         for label, rate in (("RX", adapter.rx), ("TX", adapter.tx))
                         if 0 < rate < 0xffffffffffffffff]
                return ", ".join(rates) or unavailable
    except (OSError, AttributeError):
        pass
    return unavailable
