"""TCP Video Streamer, D3D11 video surfaces. Only the small status strip is CPU text."""

from copy import copy
from functools import lru_cache
import textwrap
import time
import pygame as pg
import av

from diagnostic_strip import badge, bundled_font, recovery_badge, usb_preview_badge, wifi_badge
from paths import APP, NAME, TITLE
from theme import BG, MUTED, TEXT
from preferences import ACTIONS, KEY_CODES, MODES, Framing, endpoint, save_framing, source_name
from properties_dialog import Properties
from gpu_native import API, Display, GPUError, hwnd_for, diagnostics_events

from receiver import MS, Receiver, now
from telemetry import Log
from usb_fallback import UsbFallback, RETRY


STALE = 120 * MS
HUD_MODES = {"usb": "NATIVE", "wifi": "WI-FI", "tcp": "TCP"}


class WifiWarning:
    """Share one warning interval between Diagnostics and Raw on each link."""

    def __init__(self):
        self.link = None
        self.until = 0

    def strip(self, link, tick, fallback=None, provisional=False):
        if provisional:
            return wifi_badge(True)
        # A decoder reset can change the frame session without a new connection.
        if link is not None and (link is not self.link or tick < self.until):
            return wifi_badge(False)
        return fallback

    def presented(self, link, tick):
        # Only a successful present starts the timer. Failed frames never do.
        if link is not None and link is not self.link:
            self.link = link
            self.until = tick + 5000 * MS


class WifiHold:
    """Own one presented texture. A redraw never advances the video clock."""

    def __init__(self):
        self.surface = self.tag = self.link = None
        self.marked = self.deferred = self.reported = False
        self.origin = self.retry_at = self.retry_delay = 0
        self.redraw = False

    def release(self, log, tick, reason):
        if self.surface is None:
            return
        self.surface.close()
        self.surface = self.tag = self.link = None
        if self.marked:
            log.event(f"Wi-Fi pause ended. {reason} at {(tick-self.origin)/MS:.1f} ms.")
        self.marked = self.deferred = self.reported = False
        self.retry_at = self.retry_delay = 0
        self.redraw = False

    def remember(self, surface, tag, link, log, tick):
        self.release(log, tick, "New picture")
        self.surface, self.tag, self.link = surface, tag, link
        # A late repair can produce a newly decoded but already old picture.
        self.origin = tag.first

    def can_keep(self, r):
        # A held texture belongs to this viewer, not to a new decoder. The
        # viewer explicitly releases it when replacing the receiver.
        return (self.surface is not None and r.wifi and r.raw_session is None
                and not r.cut.is_set() and not r.released.is_set() and not r.stop.is_set())

    def current(self, r):
        return (self.surface is not None and self.tag.session == r.session
                and self.link is r.radio and r.connected.is_set() and not r.await_key
                and not r.released.is_set() and not r.cancelled() and r.raw_session is None)

    def pause_due(self, tick):
        # A just-delivered synchronized frame should not flash a pause label
        # a few milliseconds later. Keep the stricter preview warning timing.
        since = self.origin if self.tag.provisional else self.tag.done
        return tick - since >= 350 * MS

    def show_pause(self, r, display, framing, log, tick):
        """Draw a static warning once and restore it if the window changes."""
        if not self.can_keep(r):
            return False
        if tick < self.retry_at:
            return True
        # Prefer the next real frame if already waiting. Defer just once,
        # so a failed or stale replacement cannot suppress the warning.
        if not self.deferred and r.fresh_pending(tick):
            self.deferred = True
            return True
        strip = wifi_badge(self.tag.provisional, True)
        ready = display.prepare(self.surface, strip, r, framing)
        if not self.can_keep(r):
            return False
        if not ready or not display.present():
            # A busy or minimized window is no reason to flash the idle screen.
            # Back off redraws only. Fresh video is still tried every pass.
            self.retry_delay = min(250 * MS, 2 * self.retry_delay or 8 * MS)
            self.retry_at = tick + self.retry_delay
            return True
        self.retry_at = self.retry_delay = 0
        self.redraw = False
        if not self.marked:
            self.marked = True
            log.event(f"Wi-Fi paused. Holding picture {self.tag.idx} in session {self.tag.session}.")
        return True


def keys(raw_key, properties_key):
    for event in pg.event.get():
        if event.type in (pg.QUIT, pg.WINDOWCLOSE):
            return "exit"
        if event.type == pg.KEYDOWN and not getattr(event, "repeat", False):
            if getattr(event, "mod", 0) & (pg.KMOD_CTRL | pg.KMOD_ALT | pg.KMOD_GUI):
                continue
            if event.key == raw_key:
                return "diagnostics"
            if event.key == properties_key:
                return "properties"
    return None


@lru_cache(maxsize=1)
def _dragon_source():
    """Trim transparent padding so the scale refers to the emblem itself."""
    for name in ("dragon.png", "viewer.png"):
        try:
            image = pg.image.load(str(APP / "native" / name))
            bounds = image.get_bounding_rect(min_alpha=128)
            if bounds.width and bounds.height:
                return image.subsurface(bounds).premul_alpha()
        except (OSError, ValueError, pg.error):
            continue
    return None  # Missing artwork should never interrupt a connection.


@lru_cache(maxsize=1)
def _scaled_dragon(height):
    image = _dragon_source()
    if image is None:
        return None
    width = max(1, round(height * image.get_width() / image.get_height()))
    return pg.transform.smoothscale(image, (width, height))


def idle_screen(win, strip, message):
    """Draw only on the idle SDL surface, never on a decoded frame."""
    canvas = win.get_surface()
    canvas.fill(BG)
    w, h = canvas.get_size()
    if w < 40 or h < 40:
        return
    buf, bw, bh = strip
    canvas.blit(pg.image.frombytes(buf, (bw, bh), "BGRA"), (0, 0))

    # Reserve space for status below the mark and controls above it. At the
    # minimum window height keep two message lines legible below the dragon.
    center = w // 2
    top = max(bh + 8, round(h * 0.135))
    image = _dragon_source()
    if image is not None:
        height = min(round(0.618 * h), (w - 40) * image.get_height() // image.get_width())
        logo = _scaled_dragon(max(1, height))
        canvas.blit(logo, logo.get_rect(midtop=(center, top)),
                    special_flags=pg.BLEND_PREMULTIPLIED)
        top += logo.get_height()
    else:
        top = max(bh, h // 2 - 44)

    title = bundled_font(min(30, max(16, h // 30)), bold=True).render(NAME.upper(), True, TEXT)
    size = min(21, max(14, h // 40))
    face = bundled_font(size)
    wrap = max(28, min(78, int((w - 36) / (0.55 * size))))
    lines = textwrap.wrap(message, width=wrap)[:6]
    rows = [title] + [face.render(line, True, MUTED) for line in lines]
    space = max(1, h - top - 6)
    gap = max(3, min(12, h // 80))
    content = sum(row.get_height() for row in rows) + gap
    y = top + max(0, min(round(h * 0.042), (space - content) // 2))
    scale = min(1, (h - y - 4) / content)
    for i, row in enumerate(rows):
        if i == 1:
            y += round(gap * scale)
        factor = min(scale, (w - 30) / max(1, row.get_width()))
        if factor < 1:
            row = pg.transform.smoothscale(
                row, (max(1, round(row.get_width() * factor)), max(1, round(row.get_height() * factor)))
            )
        canvas.blit(row, row.get_rect(midtop=(center, y)))
        y += row.get_height()
    win.flip()


def raw_blocker(r, tag):
    if r.cut.is_set() or r.released.is_set() or r.reset.is_set():
        return "Reconnect first"
    if not r.connected.is_set():
        return "Waiting for a video connection"
    if r.await_key:
        return "Wait for a complete picture. If still blank, use Reconnect."
    if tag is None or tag.session != r.session:
        return "Wait for live video. If still blank, restart the video source on the bench."
    if getattr(tag, "provisional", False):
        return "Wi-Fi recovery preview. Raw requires a stream keyframe."
    # Both native and hybrid USB retain the 2.9 policy on fresh pictures.
    if tag.corrupt and not r.allow_flagged:
        return "Decoder flagged damaged pictures"
    if now() - tag.first > STALE:
        return "Picture is over 120 ms old"
    return None


def play_raw(r, display, session, previous_expiry, warning=None, recovered_until=0):
    """Carry any remaining Wi-Fi warning or USB recovery notice into Raw."""
    raw_key = KEY_CODES[r.opts.hotkeys["raw"]]
    properties_key = KEY_CODES[r.opts.hotkeys["properties"]]
    visible_until = previous_expiry
    recover_by = now() + 800 * MS
    reason = "No new decoded picture"
    rejected_at = 0
    while True:
        action = keys(raw_key, properties_key)
        if action:
            return action
        if r.end:
            return r.failure or "Video worker stopped"
        if r.session != session or r.await_key or not r.connected.is_set():
            return "Video stream interrupted"
        t = now()
        if visible_until and (t > visible_until or r.raw_issue):
            if display.blank():
                visible_until = 0
        if t > recover_by:
            return r.raw_issue or (
                reason if t - rejected_at < STALE else "No new decoded picture"
            )
        if not r.raw_available.wait(0.005):
            continue
        pair = r.fetch_raw()
        if pair is None:
            continue
        origin, surface = pair
        try:
            radio = r.radio if warning else None
            expiry = -surface.pts + STALE
            if origin != session or session != r.session or r.raw_issue:
                continue
            draw = now()
            if draw > expiry:
                rejected_at = now()
                reason = "Pictures are over 120 ms old"
                continue
            strip = warning.strip(radio, draw) if warning else None
            if draw < recovered_until:
                strip = recovery_badge()
            try:
                accepted = display.prepare(surface, strip, r) and display.present()
            except GPUError:
                if r.opts.source != "usb":
                    raise
                return "USB display unavailable"
            if r.opts.source == "usb" and r.aux and display.overlay_error and r.aux.fetch():
                return "Hybrid rendering unavailable"
            if not accepted:
                rejected_at = now()
                reason = "Display did not accept a new picture"
                continue
            if warning and radio is not warning.link:
                warning.presented(radio, now())
            visible_until = expiry
            recover_by = expiry - STALE + 800 * MS
            reason = "No new decoded picture"
        finally:
            surface.close()


def switch_view(r, win, display, full, tag, log, warning=None, recovered_until=0):
    log.event("Raw entered on the existing stream and decoder")
    r.switch_raw(tag.session)
    try:
        pg.mouse.set_visible(False)
        if not full:
            win.set_fullscreen(desktop=True)
            display.hwnd = hwnd_for(win)
        action = play_raw(r, display, tag.session, tag.first + STALE, warning, recovered_until)
    finally:
        r.switch_raw(None)
        pg.mouse.set_visible(True)
        if not full:
            win.set_windowed()
            display.hwnd = hwnd_for(win)
        log.resume(r)
    if action in ("diagnostics", "properties"):
        log.event("Raw ended - returned to Diagnostics")
    elif action != "exit":
        log.event("Raw paused - " + action)
    return action


def reconfigure(r, log, display, prefs):
    """Change source without reusing decoder state or another endpoint's headers."""
    old = r.opts
    opts = copy(old)
    prefs.apply_to(opts)
    changed = old.source != opts.source or endpoint(old) != endpoint(opts)
    if not changed and old.buffer_kib == opts.buffer_kib:
        if old.osd != opts.osd:
            r.toggle_overlay(opts)
            display.reset_overlay()
            log.event(f"Video source | {source_name(opts)}")
        r.opts = opts
        return r
    if changed:
        opts.settings_from = None
    recording = r.recorder.active
    r.close()
    log.update(r)
    if display.handle:
        display.blank()
        display.close()
    new = Receiver(opts, native_decoder=r.native_decoder)
    new.enable_recording()
    # Keep the current diagnostic log monotonic across the connection boundary.
    new.session, new.idx, new.errors = r.session, r.idx, r.errors
    new.total, new.pictures = r.total, r.pictures
    if recording:
        new.recorder.toggle()
    log.event(f"Video source | {source_name(opts)}")
    log.cut = 0
    log.newcut = False
    log.resume(new)
    new.start()
    return new


def bindings_for(opts):
    return tuple(opts.hotkeys[a] for a in ACTIONS)


def run_gpu(o):
    log = Log(o.logs, o)
    r = Receiver(o)
    win = display = dialog = fallback = None
    hold = WifiHold()
    try:
        api = API.load()
        r.native_decoder = api.decoder
        pg.display.init()
        pg.font.init()
        pg.mouse.set_visible(True)
        r.enable_recording()
        av.logging.restore_default_callback()
        av.logging.set_libav_level(av.logging.FATAL)
        dw, dh = pg.display.get_desktop_sizes()[0]
        dims = (min(1340, max(700, dw - 96)), min(820, max(460, dh - 105)))
        win = pg.Window(TITLE, size=dims, resizable=True)
        try:
            win.set_icon(pg.image.load(str(APP / "native" / "viewer.png")))
        except (OSError, pg.error):
            pass  # A missing window icon must never interrupt video.
        win.minimum_size = (480, 300)
        full = False
        display = Display(api, win)
        r.start()
        fallback = UsbFallback(r, now()) if o.source == "usb" else None
        warning = WifiWarning() if r.wifi else None
        hud = o.details
        bindings = bindings_for(o)
        shortcuts = {KEY_CODES[k]: a for a, k in o.hotkeys.items()}
        last_label = last_title = last_idle = None
        caption_live = False
        last_blank = next_caption = 0
        session = -1
        last_stamp = None
        notice = ""
        notice_until = 0
        idle = True
        while True:
            resized = False
            for event in diagnostics_events():
                origin = getattr(event, "window", None)
                if event.type == pg.QUIT or (event.type == pg.WINDOWCLOSE and origin == win):
                    return
                if origin == win and event.type in (pg.WINDOWRESIZED, pg.WINDOWSIZECHANGED):
                    resized = True
                if dialog is not None:
                    if origin == win:
                        if event.type in (pg.MOUSEBUTTONDOWN, pg.KEYDOWN):
                            dialog.win.focus()
                        continue
                    result = dialog.handle(event)
                    if result is not None:
                        # Closing Properties with X commits only the live image
                        # preview. Explicit Cancel discards the whole draft.
                        if isinstance(result, Framing):
                            try:
                                save_framing(result)
                            except (OSError, ValueError):
                                dialog.message = "Unable to save image settings. Check settings folder access."
                                dialog.error = True
                                dialog.draw()
                                continue
                            o.framing = result
                        dialog.win.destroy()
                        dialog = None
                        win.focus()
                        if isinstance(result, Framing):
                            notice = "Image settings saved"
                            notice_until = now() + 1800 * MS
                            next_caption = 0
                        elif result != "cancel":
                            # A temporary UDP reader must release 12346 before
                            # enabling hybrid or opening another USB endpoint.
                            if fallback and (result.osd != o.osd or result.source != o.source
                                    or endpoint(result) != endpoint(o) or result.buffer_kib != o.buffer_kib):
                                fallback.restart(log, now())
                                last_stamp = None
                            updated = reconfigure(r, log, display, result)
                            reconnected = updated is not r
                            r = updated
                            o = r.opts
                            hud = o.details
                            bindings = bindings_for(o)
                            shortcuts = {KEY_CODES[k]: a for a, k in o.hotkeys.items()}
                            if reconnected:
                                hold.release(log, now(), "Source changed")
                                fallback = UsbFallback(r, now()) if o.source == "usb" else None
                                warning = WifiWarning() if r.wifi else None
                                last_stamp = None
                                idle = True
                                notice = f"Settings saved. Connecting to {source_name(o)}"
                            else:
                                notice = "Settings saved"
                            notice_until = now() + 1800 * MS
                            next_caption = 0
                            last_idle = last_label = None
                    continue
                if origin is not None and origin != win:
                    continue
                if event.type != pg.KEYDOWN or getattr(event, "repeat", False):
                    continue
                if getattr(event, "mod", 0) & (pg.KMOD_CTRL | pg.KMOD_ALT | pg.KMOD_GUI):
                    continue
                command = shortcuts.get(event.key)
                if event.key == pg.K_ESCAPE or command == "quit":
                    return
                if command == "properties":
                    dialog = Properties(win, o, hud)
                elif command == "raw":
                    action = ("Raw unavailable during USB fallback" if fallback and fallback.active
                              else raw_blocker(r, last_stamp))
                    if action:
                        log.event("Raw skipped - " + action)
                    else:
                        expiry = fallback.recovered_until if fallback else 0
                        hold.release(log, now(), "Entering Raw")
                        action = switch_view(r, win, display, full, last_stamp, log, warning, expiry)
                        if fallback:
                            fallback.restart(log, now(), resume=action in ("diagnostics", "properties"))
                        last_stamp = None
                        if action == "properties":
                            dialog = Properties(win, o, hud)
                        if action in ("diagnostics", "properties"):
                            last_blank = now()
                    if action == "exit":
                        return
                    notice = (
                        "" if action in ("diagnostics", "properties") else "Raw paused  /  " + action
                    )
                    notice_until = now() + 5000 * MS
                elif command == "logging":
                    log.toggle(r)
                    if log.active:
                        log.event("Fullscreen" if full else "Windowed")
                        log.event("GPU path: Direct GPU | D3D11VA and DXGI")
                        if fallback and fallback.active:
                            log.event("USB fallback already active when logging started")
                        if warning and hold.marked:
                            log.event(f"Wi-Fi already paused. Holding picture {hold.tag.idx} "
                                      f"in session {hold.tag.session} at {(now()-hold.origin)/MS:.1f} ms.")
                elif command == "recording":
                    r.recorder.toggle()
                elif command == "fullscreen":
                    full = not full
                    if warning:
                        resized = True
                    if full:
                        win.set_fullscreen(desktop=True)
                    else:
                        win.set_windowed()
                    display.hwnd = hwnd_for(win)
                    log.event("Fullscreen" if full else "Windowed")
                elif command == "details":
                    hud = not hud
                elif command == "disconnect" and not r.released.is_set():
                    if fallback:
                        fallback.restart(log, now())
                        last_stamp = None
                    r.cut.set()
                    if r.aux:
                        r.aux.cut.set()
                elif command == "reconnect" and not r.cut.is_set():
                    if fallback:
                        fallback.restart(log, now())
                        last_stamp = None
                    link = r.radio if r.wifi else None
                    if (link and r.connected.is_set()
                            and not r.released.is_set() and link.keep_connection(now())):
                        notice = "Wi-Fi active. Keeping the decoder. Disconnect first for a new session."
                        notice_until = now() + 2300 * MS
                        log.event(notice)
                    else:
                        r.reset.set()
                    if r.aux:
                        r.aux.reset.set()
                next_caption = 0
                last_idle = None

            if r.end:
                raise GPUError(r.failure or "Video worker stopped")
            if r.aux and log.active and display.pipeline:
                r.aux.gpu_updates = display.pipeline.updates
                r.aux.gpu_draws = display.pipeline.frames
                r.aux.preview_draws = getattr(display.pipeline, "preview_draws", 0)
                r.aux.flagged_draws = getattr(display.pipeline, "flagged_draws", 0)
            log.update(r)
            t = now()
            if log.notice:
                notice, log.notice = log.notice, ""
                notice_until = t + 3000 * MS
            if notice and t >= notice_until:
                notice = ""
                next_caption = 0
            if o.seconds and t - log.start >= o.seconds * 1e9:
                if r.wifi:
                    print(f"DJI Wi-Fi frames presented: {log.count}", flush=True)
                    if not log.count:
                        return "No Wi-Fi pictures presented. " + r.status
                return
            if session != r.session:
                session = r.session
                log.history.clear()
                log.high = log.med = 0
                last_stamp = None
            # For Wi-Fi, live means the surface stays on screen. It does
            # not authorize Raw, reset a timer or signal decoder progress.
            live = hold.can_keep(r) if warning else (
                last_stamp is not None
                and t - last_stamp.done < 350 * MS
                and not r.await_key
                and not r.released.is_set()
                and not r.cut.is_set()
            )
            logging = log.active
            recording = r.recorder.active
            # Windows may have held the GUI thread in a sizing loop for seconds.
            # Give a fresh waiting picture one attempt before dropping the display
            # or borrowing shared UDP. Only a successful present resets the timer.
            resume_resize = (not warning and resized
                             and not live and not idle and last_stamp is not None
                             and not r.await_key and not r.released.is_set()
                             and not r.cut.is_set() and not r.reset.is_set()
                             and not display.overlay_error and r.fresh_pending(t))
            if resume_resize:
                last_stamp = None  # No repeated deferral if presentation fails.
            # This preview is confined to Diagnostics. Neither play_raw nor
            # the recorder receives a framing argument.
            if dialog is not None and dialog.image_page:
                dialog.refresh_lut_status()
            framing = dialog.framing if dialog is not None else o.framing
            if warning and hold.surface is not None:
                stale = (hold.marked or hold.pause_due(t) or not hold.current(r)
                         or hold.retry_at or hold.redraw)
                if live and stale:
                    last_stamp = None  # A frozen surface is never a Raw candidate.
                    if resized or not hold.marked or hold.retry_at or hold.redraw:
                        try:
                            if not hold.marked and not hold.retry_at:
                                next_caption = 0
                            live = hold.show_pause(r, display, framing, log, t)
                        except GPUError as exc:
                            log.event("Wi-Fi pause display failed. " + str(exc))
                            live = False
                if not live:
                    hold.release(log, t, "Display cleared")
                    last_stamp = None
                    next_caption = last_blank = 0
            # Only USB can fall back. TCP keeps trying while the GUI borrows
            # the hybrid image or uses an on-demand shared USB reader.
            shared = False
            if fallback and t >= fallback.deadline and not resume_resize:
                was_shared = fallback.active
                key = (win.size, logging, recording, bindings)
                if key != fallback.controls:
                    fallback.controls = key
                    fallback.strip = badge("USB UDP FALLBACK  /  HIGH LATENCY  /  Native recording only",
                                           True, win.size[0], logging, recording, bindings)
                shared = fallback.poll(display, win, log, t, fallback.strip, framing)
                if shared:
                    last_stamp = None
                    idle = False
                if shared != was_shared:
                    last_idle = None
                    next_caption = last_blank = 0
            if t >= next_caption or caption_live != (live or shared):
                next_caption = t + 250 * MS
                caption_live = live or shared
                mode = "   |   Diagnostics" if caption_live else ""
                title = f"{TITLE}   |   {MODES[o.source]}{mode}   |   Logging " + (
                    "on" if logging else "off"
                )
                if warning and live and (hold.marked or hold.retry_at):
                    title += "   |   Wi-Fi paused / Stale picture"
                    if not hold.current(r):
                        title += "   |   " + r.status
                if shared:
                    title = f"{TITLE}   |   USB UDP fallback   |   HIGH LATENCY   |   Diagnostics"
                    if logging:
                        title += "   |   Logging on"
                elif r.aux:
                    title += "   |   OSD on   |   " + (display.overlay_error or r.aux.status)
                if recording:
                    title += "   |   Native REC requested" if shared else "   |   REC"
                if notice:
                    title += "   |   " + notice
                elif not live and not shared:
                    title += "   |   " + r.status
                if title != last_title:
                    win.title = title
                    last_title = title

            if not live and not resume_resize and not shared and (idle or t - last_blank > 100 * MS):
                if not idle:
                    # Drop the expired swap chain before drawing a software
                    # waiting screen. The same decoder and socket stay open.
                    display.blank()
                    display.close()
                    idle = True
                    last_idle = None
                waiting = notice or (
                    f"Disconnected. Press {o.hotkeys['reconnect']} to reconnect"
                    if r.released.is_set()
                    else r.status
                )
                if not notice and waiting.startswith("First picture decoded"):
                    waiting = f"Video paused. Check the goggles, then press {o.hotkeys['reconnect']}."
                if fallback and fallback.temporary and not notice:
                    waiting = "Waiting for native USB or shared UDP. Enable Share Liveview and Camera View Recording."
                signature = (win.size, waiting, logging, recording, bindings)
                if signature != last_idle or t - last_blank > 500 * MS:
                    last_blank = t
                    idle_screen(
                        win, badge("", False, win.size[0], logging, recording, bindings), waiting
                    )
                    last_idle = signature

            pair = r.fetch()
            if pair is None:
                time.sleep(0.001)
                continue
            tag, surface = pair
            try:
                # Capture the link before checking the frame's session. A
                # reconnect during presentation must not start its new timer.
                radio = r.radio if warning else None
                if (
                    r.session != tag.session
                    or r.cut.is_set()
                    or r.released.is_set()
                    or r.await_key
                    or (warning and (r.reset.is_set() or not r.connected.is_set()
                                     or t - tag.first >= 350 * MS))
                ):
                    log.frame(tag)
                    continue
                if fallback and (t < fallback.retry_at or (shared and
                        (t - tag.done >= 350 * MS or not r.connected.is_set()))):
                    log.frame(tag)
                    continue
                warn = tag.corrupt or not tag.clean
                label = ""
                if hud:
                    mode = "OSD" if r.aux else HUD_MODES[o.source]
                    label = f"{mode}    {log.in_fps:.0f} fps    "
                    label += f"{log.med:.1f} ms in app" if log.med else "Measuring"
                    if radio:
                        label += f"    {radio.units.lost} gaps    {radio.units.recovered} recovered"
                if warn:
                    label += (
                        "    CHECK IMAGE"
                        if tag.corrupt
                        else f"    VERIFY PICTURE / {o.hotkeys['reconnect']} TO RETRY"
                    )
                preview = None
                if r.aux:
                    if display.overlay_error:
                        label += "    OSD unavailable / Native only"
                        warn = True
                    elif r.aux.fetch() is None:
                        # Native HEVC can remain unsynchronized until the air unit
                        # restarts. It does not establish the state of USB AVC.
                        if (o.source == "usb" and not shared and not warning
                                and r.connected.is_set() and not r.cancelled()
                                and 0 <= t - tag.first <= STALE
                                and hasattr(r.aux, "fetch_preview") and r.aux.fetch_preview()):
                            preview = usb_preview_badge(warn)
                        label += "    Native only / Waiting for clean OSD"
                        warn = True
                    elif hud:
                        label += "    OSD feed live"
                if r.recording_error:
                    label = "Recording failed / Check disk space and folder access"
                    warn = True
                elif framing.active and display.framing_error:
                    label = "Image adjustments unavailable / Showing original"
                    warn = True
                elif notice and not tag.corrupt:
                    label = notice
                draw = now()
                status = (label, warn, min(640, win.size[0]), logging, recording, bindings)
                if status != last_label:
                    strip = badge(*status)
                    last_label = status
                # Keep the regular strip cached separately. Once the warning
                # expires, even an unchanged label must reappear immediately.
                overlay = warning.strip(radio, draw, strip, tag.provisional) if warning else strip
                recovering = fallback and fallback.recovering(draw) and not display.overlay_error
                if recovering:
                    overlay = recovery_badge()
                # Preparing with another decoder device can replace the swap
                # chain. Restore the held image if this handover cannot present.
                if warning and hold.surface is not None and (
                        radio is not hold.link or tag.session != hold.tag.session):
                    if not hold.redraw:
                        hold.deferred = False
                    hold.redraw = True
                try:
                    if (preview and not recovering and not r.cancelled()
                            and r.session == tag.session and r.connected.is_set()
                            and 0 <= now() - tag.first <= STALE):
                        prepared = display.prepare(surface, overlay, r, framing, preview_badge=preview)
                        if (prepared and (tag.corrupt or not tag.clean) and display.pipeline
                                and getattr(display.pipeline, "last_preview", False)):
                            display.pipeline.flagged_draws += 1
                    else:
                        prepared = (display.prepare(surface, overlay, r, framing) if framing.active
                                    else display.prepare(surface, overlay, r))
                    if not prepared:
                        log.frame(tag)
                        if shared:
                            display.close()
                        continue
                    # A hybrid failure can first surface during prepare. Never
                    # present a recovery notice on that failed attempt.
                    if (shared or recovering) and display.overlay_error:
                        fallback.hybrid_failed(t)
                        if shared:
                            display.close()
                        log.frame(tag)
                        continue
                    pre = now()
                    if warning and (pre - tag.first >= 350 * MS
                                    or r.session != tag.session or r.cancelled() or r.released.is_set()
                                    or not r.connected.is_set() or radio is not r.radio or r.await_key):
                        log.frame(tag)
                        continue
                    ok = display.present()
                    post = now()
                except GPUError as exc:
                    if warning and hold.redraw:
                        # Keep processing new pictures after a recoverable
                        # device change. Log the first failure of this hold.
                        if not hold.reported:
                            log.event("Wi-Fi display handover retry. " + str(exc))
                            hold.reported = True
                        log.frame(tag)
                        continue
                    if fallback is None:
                        raise
                    log.frame(tag)
                    log.event("USB display retry. " + str(exc))
                    display.close()
                    fallback.retry_at = t + RETRY
                    continue
                if not ok:
                    log.frame(tag)
                    if shared:
                        display.close()
                    continue
                if fallback:
                    if r.aux and display.overlay_error:
                        fallback.hybrid_failed(post)
                    else:
                        fallback.native_ok(log, post)
                    if shared:
                        next_caption = 0
                        last_idle = None
                if warning and not tag.provisional:
                    warning.presented(radio, post)
                if warning:
                    if hold.marked or hold.retry_at:
                        next_caption = 0
                    hold.remember(surface, tag, radio, log, post)
                    surface = None  # WifiHold now owns this one decoder reference.
                idle = False
                last_stamp = tag
                log.frame(tag, draw, pre, post)
            finally:
                if surface is not None:
                    surface.close()
    except (
        GPUError,
        OSError,
        ValueError,
        RuntimeError,
        AttributeError,
        pg.error,
    ) as exc:
        reason = str(exc) or type(exc).__name__
        log.event("GPU stopped - " + reason)
        return reason
    finally:
        hold.release(log, now(), "Viewer closed")
        if dialog is not None and dialog.framing != o.framing:
            try:
                save_framing(dialog.framing)
            except (OSError, ValueError) as exc:
                log.event("Could not save image settings. " + str(exc))
                print("Could not save image settings.", exc, flush=True)
        if fallback:
            fallback.close()
        r.close()
        if display:
            display.close()
        if dialog:
            dialog.win.destroy()
        if win:
            win.destroy()
        pg.quit()
        log.close(r)
