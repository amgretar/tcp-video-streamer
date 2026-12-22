"""Portable viewer settings. Values are stored as readable names, not SDL codes."""

from copy import deepcopy
from dataclasses import asdict, dataclass, field
from ipaddress import IPv4Address
import json
import os
from string import ascii_uppercase, digits
from tempfile import NamedTemporaryFile

import pygame as pg
from paths import local_path
from color_lut import DEFAULT_LUT, valid_name


ACTIONS = {
    "properties": ("Properties", "P"),
    "raw": ("Raw video", "Space"),
    "fullscreen": ("Fullscreen", "F"),
    "logging": ("Logging", "L"),
    "recording": ("Recording", "V"),
    "details": ("Details", "I"),
    "disconnect": ("Disconnect", "K"),
    "reconnect": ("Reconnect", "R"),
    "quit": ("Quit", "Q"),
}
KEY_CODES = {s: ord(s.lower()) for s in ascii_uppercase + digits}
KEY_CODES["Space"] = pg.K_SPACE
KEY_CODES.update({f"F{i}": getattr(pg, f"K_F{i}") for i in range(1, 13)})
KEY_NAMES = {v: k for k, v in KEY_CODES.items()}
FILE = "settings/preferences.json"
OSD_PORT = 9003
MODES = {"usb": "Visor Native USB", "wifi": "DJI Standard Wi-Fi", "tcp": "Custom TCP"}
DEFAULTS = {"usb": ("192.168.60.2", 9100, 0), "wifi": ("192.168.2.1", 9003, 0),
            "tcp": ("192.168.60.2", 9100, 0)}
FRAMING_LIMITS = {
    "lens": (-100, 100), "edge": (-100, 100), "zoom": (100, 300),
    "left": (0, 45), "right": (0, 45), "top": (0, 45), "bottom": (0, 45),
}


def set_source_flags(opts):
    """Keep the USB preference across profile changes. Only USB has an overlay."""
    opts.osd = opts.source == "usb" and opts.usb_osd


def endpoint(opts):
    """Return the primary endpoint. USB Liveview handles its own fixed UDP port."""
    return opts.host, opts.port


def source_name(opts):
    name = MODES[opts.source]
    if opts.osd:
        return f"{name} + Hybrid OSD | {opts.host} | TCP {opts.port} + UDP {OSD_PORT}"
    return f"{name} | {opts.host}:{opts.port}"


def validate_endpoint(host, port, buffer_kib):
    try:
        if not isinstance(host, str):
            raise ValueError
        IPv4Address(host)
    except ValueError:
        raise ValueError("Enter an IPv4 address such as 192.168.2.1.") from None
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Enter a port from 1 to 65535.")
    if type(buffer_kib) is not int or not 0 <= buffer_kib <= 65536:
        raise ValueError("Enter a buffer size from 0 to 65536 KiB.")


def default_keys():
    return {name: key for name, (_, key) in ACTIONS.items()}


@dataclass(frozen=True)
class Framing:
    """Diagnostics percentages. Bypassing adjustments keeps all seven values."""
    lens: float = 0
    zoom: float = 100
    left: float = 0
    right: float = 0
    top: float = 0
    bottom: float = 0
    enabled: bool = False
    edge: float = 0  # Last for compatibility with existing positional callers.
    lens_on: bool = True
    edge_on: bool = True
    zoom_on: bool = True
    crop_on: bool = True
    lut_on: bool = False
    lut: str = DEFAULT_LUT

    @property
    def active(self):
        return self.enabled and (self.lut_on or self.geometry_active)

    @property
    def geometry_active(self):
        return self.enabled and bool(
            (self.lens_on and self.lens) or (self.edge_on and self.edge)
            or (self.zoom_on and self.zoom != 100)
            or (self.crop_on and any((self.left, self.right, self.top, self.bottom))))

    @property
    def coefficients(self):
        """Shared inverse radial map, with r = 1 at a source corner."""
        k1 = -0.0032 * self.lens if self.lens_on else 0.0
        # Keep d(r + k1*r^3 + k2*r^5)/dr >= 0.01. For k2 < 0 the
        # minimum is at an endpoint in r^2. Positive k2 only adds slope.
        k2 = max(-0.0016 * self.edge, -(0.99 + 3 * k1) / 5) if self.edge_on else 0.0
        return k1, k2

    @property
    def edge_limited(self):
        return self.edge_on and self.coefficients[1] > -0.0016 * self.edge + 1e-12

    def validate(self):
        if any(type(v) is not bool for v in (self.enabled, self.lens_on, self.edge_on,
                                             self.zoom_on, self.crop_on, self.lut_on)):
            raise ValueError("Invalid image adjustment switch.")
        if not valid_name(self.lut):
            raise ValueError("Select a .cube file from the LUTs folder.")
        for name, (low, high) in FRAMING_LIMITS.items():
            value = getattr(self, name)
            # Reject booleans, non-numbers and nonfinite values.
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"Enter {name} between {low}% and {high}%.")


def migrate(saved):
    """Normalize the 2.9 flags and the former separate USB profiles in memory."""
    if not isinstance(saved, dict) or not isinstance(saved.get("profiles", {}), dict):
        raise ValueError("Expected a settings object with connection profiles.")
    if "framing" in saved:
        try:
            framing = Framing(**saved["framing"])
            framing.validate()
        except (ValueError, TypeError) as exc:
            # A damaged image setting must not change the selected connection.
            print(f"Using default image adjustments. {exc}", flush=True)
            framing = Framing()
        saved["framing"] = framing
    source = saved.get("source", "usb")
    legacy = saved.pop("hybrid", False)
    if type(legacy) is not bool or type(saved.get("osd", False)) is not bool:
        raise ValueError("Invalid USB OSD setting.")
    saved["osd"] = legacy or saved.get("osd", False) or source in ("osd", "hybrid")

    profiles = saved.setdefault("profiles", {})
    # The old "osd" endpoint carried only UDP, even for a custom port.
    # The old "hybrid" endpoint described native TCP, like "usb".
    profiles.pop("osd", None)
    hybrid = profiles.pop("hybrid", None)
    if hybrid is not None and ("usb" not in profiles or tuple(profiles["usb"]) == DEFAULTS["usb"]):
        profiles["usb"] = hybrid
    active = "usb" if source in ("osd", "hybrid") else source
    if active not in MODES:
        raise ValueError("Unknown video source.")
    saved["source"] = active
    # Full settings store the active values at the top level. Fall back to
    # the selected profile for partial files, or always for retired USB UDP.
    fallback = profiles.pop(active, DEFAULTS[active])
    if source == "hybrid" and hybrid is not None:
        fallback = hybrid
    for key, value in zip(("host", "port", "buffer_kib"), fallback, strict=True):
        if source == "osd" or key not in saved:
            saved[key] = value
    return saved


@dataclass
class Preferences:
    host: str = "192.168.60.2"
    port: int = 9100
    buffer_kib: int = 0
    details: bool = True
    hotkeys: dict = field(default_factory=default_keys)

    source: str = "usb"
    profiles: dict = field(default_factory=dict)
    osd: bool = False  # USB checkbox, remembered even while Wi-Fi or TCP is active
    framing: Framing = field(default_factory=Framing)

    def endpoints(self):
        return {**DEFAULTS, **self.profiles, self.source: (self.host, self.port, self.buffer_kib)}

    def validate(self):
        if self.source not in MODES or not isinstance(self.profiles, dict):
            raise ValueError("Unknown video source.")
        for mode, values in self.profiles.items():
            if mode not in MODES or not isinstance(values, (list, tuple)) or len(values) != 3:
                raise ValueError("Invalid saved connection.")
            validate_endpoint(*values)
        validate_endpoint(self.host, self.port, self.buffer_kib)
        if type(self.osd) is not bool:
            raise ValueError("Invalid USB OSD setting.")
        if type(self.details) is not bool:
            raise ValueError("Invalid statistics setting.")
        if not isinstance(self.framing, Framing):
            raise ValueError("Invalid image adjustments.")
        self.framing.validate()
        if (not isinstance(self.hotkeys, dict) or self.hotkeys.keys() != ACTIONS.keys()
                or any(k not in KEY_CODES for k in self.hotkeys.values())
                or len(set(self.hotkeys.values())) != len(ACTIONS)):
            raise ValueError("Assign one different key to each shortcut.")

    @classmethod
    def load(cls):
        try:
            saved = json.loads(local_path(FILE).read_text(encoding="utf-8"))
            obj = cls(**migrate(saved))
            obj.validate()
            return obj
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            print(f"Cannot load {FILE}. Using defaults. {exc}", flush=True)
        return cls()

    def save(self):
        self.validate()
        _write(local_path(FILE), asdict(self))

    def apply_to(self, opts):
        opts.source, opts.profiles = self.source, self.endpoints()
        opts.usb_osd = self.osd
        set_source_flags(opts)
        opts.host, opts.port, opts.buffer_kib = self.host, self.port, self.buffer_kib
        opts.hotkeys, opts.details = self.hotkeys.copy(), self.details
        opts.framing = self.framing


def _write(path, saved):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    try:
        with tmp:
            json.dump(saved, tmp, indent=2, allow_nan=False)
            tmp.write("\n")
        os.replace(tmp.name, path)
    finally:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)


def save_framing(framing):
    """Save only the image adjustments, leaving launch overrides out of the file."""
    if not isinstance(framing, Framing):
        raise ValueError("Invalid image adjustments.")
    framing.validate()
    path = local_path(FILE)
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        saved = {}
    except RecursionError as exc:
        raise ValueError("Invalid settings file.") from exc
    if not isinstance(saved, dict):
        raise ValueError("Expected a settings object.")
    saved["framing"] = asdict(framing)
    # Validate the original connection data without migrating it on disk.
    try:
        Preferences(**migrate(deepcopy(saved))).validate()
    except (TypeError, RecursionError) as exc:
        raise ValueError("Invalid settings file.") from exc
    _write(path, saved)

