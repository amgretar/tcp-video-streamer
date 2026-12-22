"""Display-only USB failover. The primary TCP receiver keeps trying throughout."""
from time import perf_counter_ns as now

from auxiliary import Auxiliary
from udp_picture import draw_udp, reset_lens

MS = 1_000_000
GRACE = 2_000 * MS
WARNING = 5_000 * MS
RECOVERY = 1_000 * MS
RETRY = 3_000 * MS


class UsbFallback:
    """Owned by the main thread. Borrow hybrid UDP or open one temporary feed."""

    def __init__(self, receiver, tick):
        self.r = receiver
        self.temporary = None
        self.active = False
        self.deadline = tick + GRACE
        self.retry_at = 0
        self.hybrid_error = False
        self.connection = self.last_picture = None
        self.until = self.recovered_until = 0
        self.failed_draw = False
        self.controls = self.strip = None

    def close(self):
        reset_lens()
        if self.temporary is not None:
            feed, self.temporary = self.temporary, None
            feed.close()
        self.active = self.hybrid_error = False
        self.connection = self.last_picture = None
        self.retry_at = self.until = self.recovered_until = 0
        self.failed_draw = False

    def restart(self, log, tick, *, resume=False):
        if self.active:
            log.event("USB fallback stopped by connection or settings change")
        # A normal return from Raw keeps the original expiry, never a new second.
        remaining = self.recovered_until if resume else 0
        self.close()
        self.recovered_until = remaining
        self.deadline = tick + GRACE

    def recovering(self, tick):
        # Only a successful UDP draw sets connection. It survives a pause
        # in the shared feed until a preferred picture is actually shown.
        return self.connection is not None or tick < self.recovered_until

    def native_ok(self, log, tick):
        """Stop the temporary reader on recovery. The hybrid reader belongs to r."""
        recovered = self.connection is not None
        if self.temporary is not None or recovered:
            self.close()
        if recovered:
            self.recovered_until = tick + RECOVERY
            log.event("USB fallback ended. Native presentation restored")
        self.hybrid_error = False
        self.retry_at = 0
        self.deadline = tick + GRACE

    def hybrid_failed(self, tick):
        # Repeatedly tearing down a swap chain on every native frame would
        # make the fallback flicker. Leave time between compositor retries.
        self.hybrid_error = True
        if self.active:
            self.retry_at = tick + RETRY

    def poll(self, display, win, log, tick, strip=None, framing=None):
        """Submit one new, fresh shared picture if needed. Never wait for UDP."""
        r = self.r
        if (r.opts.source != "usb" or r.cut.is_set() or r.released.is_set()
                or r.reset.is_set() or r.stop.is_set()):
            self.restart(log, tick)
            return False
        if tick < self.deadline:
            return False
        feed = r.aux
        if feed is None:
            if self.temporary is None:
                self.temporary = Auxiliary(r.opts)
                self.temporary.start()
                log.event("USB fallback requested. Waiting for shared video on USB")
            feed = self.temporary
        item = feed.fetch()
        if item is None:
            # A compositor retry must never hold back a working native
            # picture when the shared feed itself disappeared.
            if self.hybrid_error:
                self.retry_at = 0
            if self.active:
                log.event("USB fallback paused. No fresh shared picture")
                self.last_picture = None
                self.active = False
            return False
        session, first, frame = item
        key = (feed, session)
        picture = (session, first)
        if self.active and self.connection == key and self.last_picture == picture:
            return True
        new_link = self.connection != key
        if display.handle:
            display.close()
        try:
            warn = new_link or tick < self.until
            if framing and framing.active:
                shown = draw_udp(win, frame, warn, strip, framing)
            else:
                shown = draw_udp(win, frame, warn, strip)
        except (ValueError, RuntimeError, OSError) as exc:
            if not self.failed_draw:
                log.event("USB fallback display unavailable. " + str(exc))
            self.failed_draw = True
            self.active = False
            return False
        if not shown:
            return False
        self.failed_draw = False
        if new_link:
            self.connection = key
            self.until = now() + WARNING
            reason = "hybrid overlay unavailable" if self.hybrid_error else "native picture unavailable"
            log.event(f"USB fallback started. {reason}. Shared USB session {session}. Recording stays native.")
        elif not self.active:
            log.event("USB fallback resumed on the same connection")
        if not self.active and self.hybrid_error:
            self.retry_at = tick + RETRY
        self.active = True
        self.last_picture = picture
        return True

