"""A second SDL window keeps Diagnostics presenting frames during edits."""

from dataclasses import replace

import pygame as pg

from color_lut import choices, status
from diagnostic_strip import bundled_font
from paths import APP, NAME
from theme import (
    ACCENT, ACTIVE, ALERT, BG, BRIGHT, EDGE, FIELD, HOVER, KEYCAP, MUTED,
    SELECTION, TEXT, WARNING,
)
from preferences import (
    ACTIONS, FRAMING_LIMITS, KEY_NAMES, MODES, OSD_PORT, Framing, Preferences, validate_endpoint,
)

SIZE = (610, 618)
FIELDS = ("host", "port", "buffer_kib")
IMAGE_FIELDS = {"lens": "Lens correction", "edge": "Edge correction", "zoom": "Zoom",
                "left": "Left", "right": "Right", "top": "Top", "bottom": "Bottom"}
IMAGE_SWITCHES = {**{k + "_on": IMAGE_FIELDS[k] for k in ("lens", "edge", "zoom")},
                  "crop_on": "Crop edges", "lut_on": "Color LUT"}
SWITCH_FOR = {name: name + "_on" if name + "_on" in IMAGE_SWITCHES else "crop_on"
              for name in IMAGE_FIELDS}
NUMBERS = (*FIELDS, *IMAGE_FIELDS)
BUTTONS = ("defaults", "image", "cancel", "save")
ORDER = (*MODES, "osd", *FIELDS, "stats", *ACTIONS, *BUTTONS)
PLAIN_ORDER = tuple(name for name in ORDER if name != "osd")
IMAGE_ORDER = ("enabled", "lens_on", "lens", "edge_on", "edge", "zoom_on", "zoom",
               "crop_on", "left", "right", "top", "bottom", "lut_on", "lut", *BUTTONS)


def layout():
    boxes = {
        "osd": pg.Rect(24, 102, 156, 38),
        "host": pg.Rect(24, 204, 238, 38),
        "port": pg.Rect(274, 204, 116, 38),
        "buffer_kib": pg.Rect(402, 204, 184, 38),
        "stats": pg.Rect(24, 276, 190, 26),
        "enabled": pg.Rect(372, 15, 214, 38),
        "lut": pg.Rect(204, 442, 382, 36),
        "defaults": pg.Rect(24, 558, 156, 38),
        "image": pg.Rect(192, 558, 156, 38),
        "cancel": pg.Rect(366, 558, 100, 38),
        "save": pg.Rect(478, 558, 108, 38),
    }
    for i, action in enumerate(ACTIONS):
        boxes[action] = pg.Rect(24 + i % 3 * 191, 372 + i // 3 * 46, 180, 38)
    for i, source in enumerate(MODES):
        boxes[source] = pg.Rect(24 + i*191, 54, 180, 36)
    for name, y in zip(IMAGE_FIELDS, (111, 155, 199, 283, 324, 365, 406), strict=True):
        boxes[name] = pg.Rect(488, y - 17, 98, 34)
    for name, y in zip(IMAGE_SWITCHES, (111, 155, 199, 246, 460), strict=True):
        boxes[name] = pg.Rect(20, y - 20, 176, 40)
    return boxes


BOXES = layout()
SLIDERS = {name: pg.Rect(214, BOXES[name].y, 255, BOXES[name].h) for name in IMAGE_FIELDS}
NUMBER_KEYS = {getattr(pg, f"K_KP{i}"): str(i) for i in range(10)}
NUMBER_KEYS.update({ord(str(i)): str(i) for i in range(10)})
NUMBER_KEYS.update({pg.K_PERIOD: ".", pg.K_KP_PERIOD: ".", pg.K_MINUS: "-", pg.K_KP_MINUS: "-"})


class Properties:
    def __init__(self, parent, opts, hud):
        self.source = opts.source
        self.osd = opts.usb_osd
        self.profiles = opts.profiles.copy()
        self.fields = {key: str(getattr(opts, key)) for key in FIELDS}
        self.hotkeys = opts.hotkeys.copy()
        self.details = hud
        self.image_page = False
        self.luts = ()
        self.lut_status = ""
        self.initial_framing = opts.framing
        self.set_framing(opts.framing)
        self.drag = None
        self.focus = "host"
        self.selected = True
        self.cursor = len(self.fields["host"])
        self.capture = self.hover = None
        self.message = ""
        self.error = False
        self.fonts = {n: bundled_font(n) for n in (15, 16, 17, 18, 19, 26)}
        self.win = pg.Window(
            f"Properties  |  {NAME}", size=SIZE, position=pg.WINDOWPOS_CENTERED, hidden=True
        )
        try:
            self.win.set_modal_for(parent)
        except pg.error:
            # Some SDL backends do not support parented dialogs.
            pass
        try:
            self.win.set_icon(pg.image.load(str(APP / "native" / "viewer.png")))
        except (OSError, pg.error):
            pass  # A missing window icon must never interrupt video.
        self.win.show()
        self.win.focus()
        self.draw()

    def controls(self):
        if self.image_page:
            return IMAGE_ORDER
        return ORDER if self.source == "usb" else PLAIN_ORDER

    def draw(self):
        canvas = self.win.get_surface()
        canvas.fill(BG)

        def text(label, x, y, size=17, color=TEXT, center=False):
            ink = self.fonts[size].render(label, True, color)
            rect = ink.get_rect()
            if center:
                rect.center = (x, y)
            else:
                rect.midleft = (x, y)
            canvas.blit(ink, rect)

        def box(name, color=FIELD):
            rect = BOXES[name]
            fill = HOVER if self.hover == name and color == FIELD else color
            pg.draw.rect(canvas, fill, rect, border_radius=7)
            if self.focus == name:
                pg.draw.rect(canvas, ACCENT if name != "save" else TEXT, rect, 2, 7)
            elif name != "save":
                pg.draw.rect(canvas, EDGE, rect, 1, 7)
            return rect

        if self.image_page:
            self.draw_image(canvas, text, box)
            self.draw_buttons(text, box)
            return
        text("Properties", 24, 31, 26)
        hybrid = self.source == "usb" and self.osd
        udp = self.source == "wifi"
        status = {"usb": "USB   |   TCP + UDP" if hybrid else "USB   |   TCP",
                  "wifi": "Wi-Fi   |   UDP", "tcp": "TCP"}[self.source]
        text(status, 586 - self.fonts[16].size(status)[0], 31, 16, ACCENT)
        for source, label in MODES.items():
            active = source == self.source
            rect = box(source, ACCENT if active else FIELD)
            text(label, *rect.center, 17, BG if active else TEXT, True)
            if active and self.focus == source:
                pg.draw.rect(canvas, TEXT, rect, 2, 7)
        if self.source == "usb":
            rect = box("osd", ACTIVE if hybrid else FIELD)
            track = pg.Rect(rect.x + 12, rect.centery - 10, 38, 20)
            pg.draw.rect(canvas, ACCENT if hybrid else EDGE, track, border_radius=10)
            knob = (track.right - 10 if hybrid else track.left + 10, track.centery)
            pg.draw.circle(canvas, BG if hybrid else TEXT, knob, 7)
            text("OSD", rect.x + 62, rect.centery, 17)
            text("ON" if hybrid else "OFF", rect.x + 107, rect.centery, 16,
                 ACCENT if hybrid else MUTED)
            text(f"OSD uses UDP {OSD_PORT}. Both feeds travel over USB." if hybrid else
                 "Native camera video over TCP without OSD.", 196, rect.centery, 16)
            hint = ("Enable Visor Native Video Output and Share Liveview via Wi-Fi." if hybrid else
                    "Connect the goggles by USB and enable Visor Native Video Output.")
            note = "Recordings contain native video without OSD."
        elif udp:
            text("The goggles send the full shared picture, including OSD.", 24, 121, 17)
            hint = "Enable Share Liveview via Wi-Fi and join the goggles network in Windows."
            note = "Recordings include the shared picture."
        else:
            text("Connect to a TCP server that sends raw Annex B HEVC video.", 24, 121, 17)
            hint = "Enter the server address and TCP port below."
            note = "The viewer saves each connection separately."
        text(hint, 24, 157, 16, MUTED)
        port_label = "UDP port" if udp else "TCP port"
        for name, label in zip(FIELDS, ("IPv4 address", port_label, "Receive buffer (KiB)")):
            text(label, BOXES[name].x, 188, 16, MUTED)
            self.draw_number(canvas, text, box, name)
        text("Paste an IP:port pair in the address field.", 24, 257, 15, MUTED)
        text("0 uses 4096 KiB" if udp else "0 uses default buffers" if hybrid else
             "0 uses the system default", 402, 257, 15, MUTED)
        check = pg.Rect(24, 280, 18, 18)
        pg.draw.rect(canvas, ACCENT if self.details else EDGE, check, border_radius=4)
        if self.details:
            pg.draw.lines(canvas, BG, False, [(28, 289), (32, 293), (38, 285)], 2)
        text("Show live statistics", 52, 289, 17,
             ACCENT if "stats" in (self.focus, self.hover) else TEXT)
        text(note, 586 - self.fonts[15].size(note)[0], 289, 15, MUTED)
        pg.draw.line(canvas, EDGE, (24, 314), (586, 314))
        text("Keyboard shortcuts", 24, 335, 19)
        text("Select a shortcut, then press A-Z, 0-9, Space or F1-F12. Esc cancels.", 24, 355, 16, MUTED)
        for action, (label, _) in ACTIONS.items():
            active = self.capture == action
            rect = box(action)
            text(label, rect.x + 10, rect.centery, 16)
            pill = pg.Rect(rect.right-64, rect.y+7, 55, 24)
            pg.draw.rect(canvas, ACCENT if active else KEYCAP, pill, border_radius=5)
            text("Key?" if active else self.hotkeys[action], *pill.center,
                 16, BG if active else ACCENT, True)
        hint = ("Check the goggles. OSD can lag, disappear or show incorrect values." if hybrid else
                "Changing the connection restarts video and splits any active recording.")
        text(self.message or hint,
             24, 527, 16, ALERT if self.error else ACCENT if self.message else
             WARNING if hybrid else MUTED)
        self.draw_buttons(text, box)

    def draw_buttons(self, text, box):
        labels = ("Reset image", "Back") if self.image_page else ("Restore defaults", "Image settings")
        for name, label in zip(BUTTONS, (*labels, "Cancel", "Save")):
            color = (BRIGHT if name == self.hover else ACCENT) if name == "save" else FIELD
            rect = box(name, color)
            text(label, *rect.center, 17, BG if name == "save" else ACCENT if name == "image" else TEXT, True)
        self.win.flip()

    def draw_number(self, canvas, text, box, name):
        rect = box(name)
        value = self.value(name)
        x, y = rect.x + 11, rect.centery
        font = self.fonts[19]
        if self.focus == name:
            if self.selected:
                pg.draw.rect(canvas, SELECTION, (x-2, y-11, font.size(value)[0]+4, 22))
            else:
                caret = x + font.size(value[:self.cursor])[0]
                pg.draw.line(canvas, ACCENT, (caret, y-9), (caret, y+9), 2)
        text(value, x, y, 19)
        if name in IMAGE_FIELDS:
            text("%", rect.right - 23, y, 16, MUTED)

    def draw_image(self, canvas, text, box):
        text("Image settings", 24, 33, 26)
        on = self.framing.enabled
        rect = box("enabled", ACTIVE if on else FIELD)
        track = pg.Rect(rect.x+12, rect.centery-10, 38, 20)
        pg.draw.rect(canvas, ACCENT if on else EDGE, track, border_radius=10)
        pg.draw.circle(canvas, BG if on else TEXT, (track.right-10 if on else track.left+10, track.centery), 7)
        text("Adjustments", rect.x+60, rect.centery, 17)
        text("ON" if on else "OFF", rect.right-43, rect.centery, 16, ACCENT if on else MUTED)
        text("Diagnostics only. Raw video and recordings keep the original image.", 24, 69, 16, MUTED)
        for y in (86, 224, 433, 543):
            pg.draw.line(canvas, EDGE, (24, y), (586, y))
        for name, label in IMAGE_SWITCHES.items():
            rect = BOXES[name]
            y = rect.centery
            selected = getattr(self.framing, name)
            if name == self.hover:
                pg.draw.rect(canvas, HOVER, rect, border_radius=7)
            if name == self.focus:
                pg.draw.rect(canvas, ACCENT, rect, 2, 7)
            track = pg.Rect(26, y-9, 34, 18)
            color = (ACCENT if on else MUTED) if selected else EDGE
            pg.draw.rect(canvas, color, track, border_radius=9)
            x = track.right - 9 if selected else track.left + 9
            pg.draw.circle(canvas, BG if selected else TEXT, (x, y), 6)
            if name in ("crop_on", "lut_on"):
                text(label, 70, y, 18)
            else:
                low, high = FRAMING_LIMITS[name.removesuffix("_on")]
                text(label, 70, y-8)
                text(f"{low} to {high}%", 70, y+10, 15, MUTED)
        hint = "0 to 45% per edge"
        text(hint, 586 - self.fonts[16].size(hint)[0], 246, 16, MUTED)
        for name, label in IMAGE_FIELDS.items():
            track = SLIDERS[name]
            y = track.centery
            low, high = FRAMING_LIMITS[name]
            value = getattr(self.framing, name)
            if SWITCH_FOR[name] == "crop_on":
                text(label, 70, y)
            x = track.x + round((value-low)/(high-low) * (track.width-1))
            origin = track.centerx if low < 0 else track.x
            pg.draw.line(canvas, EDGE, (track.left, y), (track.right-1, y), 4)
            if low < 0:
                pg.draw.line(canvas, MUTED, (origin, y-6), (origin, y+6), 2)
            color = ACCENT if on and getattr(self.framing, SWITCH_FOR[name]) else MUTED
            pg.draw.line(canvas, color, (origin, y), (x, y), 4)
            if name in (self.hover, self.drag):
                pg.draw.circle(canvas, HOVER, (x, y), 13)
            pg.draw.circle(canvas, color, (x, y), 8)
            self.draw_number(canvas, text, box, name)
        self.draw_lut(canvas, text, box)
        hint = ("Use Left / Right to select a .cube file from the LUTs folder."
                if self.focus in ("lut", "lut_on") or self.hover in ("lut", "lut_on") else
                "Drag or type a value. Use Up / Down for 0.1% steps, or hold Shift for 1%.")
        text(hint, 24, 495, 16, MUTED)
        if self.message:
            text(self.message, 24, 522, 16, ALERT if self.error else ACCENT)
        elif self.lut_status:
            text(self.lut_status, 24, 522, 16, WARNING)
        elif on and self.framing.edge_limited:
            text("Edge correction limited to prevent folding at the corners.", 24, 522, 16, WARNING)
        else:
            text("Editing turns adjustments on. Switch off to compare with the original.", 24, 522, 16, ACCENT)

    def current_lut_status(self):
        if self.image_page and self.framing.enabled and self.framing.lut_on:
            return status(self.framing.lut)
        return ""

    def refresh_lut_status(self):
        """Redraw once when asynchronous loading finishes, even with no input."""
        if self.image_page and self.current_lut_status() != self.lut_status:
            self.draw()

    def draw_lut(self, canvas, text, box):
        self.lut_status = self.current_lut_status()
        rect = box("lut")
        y = rect.centery
        for x, direction in ((rect.left+18, -1), (rect.right-18, 1)):
            pg.draw.lines(canvas, ACCENT if self.luts else MUTED, False,
                          [(x-3*direction, y-6), (x+3*direction, y), (x-3*direction, y+6)], 2)
        name = self.framing.lut
        missing = name not in self.luts
        prefix = "Missing file - " if missing else ""
        label = prefix + name
        if self.fonts[16].size(label)[0] > rect.width - 72:
            # Preserve both the start and the distinguishing tail of long names.
            n = min(len(name)//2, 32)
            while n:
                label = prefix + name[:n] + "..." + name[-n:]
                if self.fonts[16].size(label)[0] <= rect.width - 72:
                    break
                n -= 1
        color = TEXT if self.framing.enabled and self.framing.lut_on else MUTED
        text(label, *rect.center, 16, WARNING if missing else color, True)

    def cycle_lut(self, step):
        if not self.luts:
            self.message, self.error = "Add a .cube file to LUTs and reopen Image settings.", True
            return
        if self.framing.lut in self.luts:
            index = (self.luts.index(self.framing.lut) + step) % len(self.luts)
        else:
            index = 0 if step > 0 else -1
        self.framing = replace(self.framing, enabled=True, lut_on=True, lut=self.luts[index])
        self.select("lut")

    def value(self, name):
        return self.image_fields[name] if name in IMAGE_FIELDS else self.fields[name]

    def set_framing(self, framing):
        self.framing = framing
        self.image_fields = {k: f"{round(getattr(framing, k), 1):g}" for k in IMAGE_FIELDS}

    def check_image(self, name):
        low, high = FRAMING_LIMITS[name]
        try:
            value = float(self.image_fields[name])
            if low <= value <= high:
                return value
        except ValueError:
            pass  # Allow an unfinished number while typing, keeping the last valid preview.
        self.message = f"Enter {IMAGE_FIELDS[name].lower()} from {low} to {high}%."
        self.error = True
        return None

    def preview_value(self, name, value):
        self.framing = replace(self.framing, enabled=True, **{name: value, SWITCH_FOR[name]: True})

    def adjust(self, name, value):
        low, high = FRAMING_LIMITS[name]
        value = min(high, max(low, round(value, 1)))
        self.preview_value(name, value)
        self.image_fields[name] = f"{value:g}"
        self.select(name)

    def slide(self, name, x):
        track = SLIDERS[name]
        low, high = FRAMING_LIMITS[name]
        self.adjust(name, low + (high-low) * (x-track.left) / (track.width-1))

    def select(self, name):
        self.focus = name
        self.capture = None
        self.message = ""
        self.error = False
        if name in NUMBERS:
            self.selected = True
            self.cursor = len(self.value(name))

    def assign(self, key):
        if key not in KEY_NAMES:
            self.message, self.error = "Choose A-Z, 0-9, Space or F1-F12.", True
            return
        action = self.capture
        new, old = KEY_NAMES[key], self.hotkeys[action]
        self.capture = None
        self.message, self.error = "", False
        for other, existing in self.hotkeys.items():
            if existing == new and other != action:
                self.hotkeys[other] = old
                self.message = f"Keys swapped. {ACTIONS[other][0]} now uses {old}."
                break
        self.hotkeys[action] = new

    def edit(self, key, mod, char):
        name = self.focus
        value = self.value(name)
        pos = self.cursor
        self.message, self.error = "", False
        if name in IMAGE_FIELDS and key in (pg.K_UP, pg.K_DOWN):
            step = 1 if mod & pg.KMOD_SHIFT else 0.1
            self.adjust(name, getattr(self.framing, name) + (step if key == pg.K_UP else -step))
            return
        if mod & pg.KMOD_CTRL and key == pg.K_a:
            self.selected = True
            return
        if key in (pg.K_LEFT, pg.K_RIGHT, pg.K_HOME, pg.K_END):
            if key in (pg.K_HOME, pg.K_LEFT):
                self.cursor = 0 if self.selected or key == pg.K_HOME else max(0, pos-1)
            else:
                self.cursor = len(value) if self.selected or key == pg.K_END else min(len(value), pos+1)
            self.selected = False
            return
        if self.selected:
            value, pos = "", 0
        if key in (pg.K_DELETE, pg.K_BACKSPACE):
            if key == pg.K_BACKSPACE and pos:
                pos -= 1
            elif key == pg.K_BACKSPACE and not self.selected:
                return
            value = value[:pos] + value[pos+1:]
        else:
            if mod & pg.KMOD_CTRL and key == pg.K_v:
                try:
                    char = (pg.scrap.get_text() or "").strip()
                except pg.error:
                    self.message, self.error = "Clipboard unavailable. Type the value instead.", True
                    return
                if name == "host" and ":" in char:
                    host, _, port = char.partition(":")
                    if not (port.isascii() and port.isdigit() and len(port) <= 5
                            and 0 < len(host) <= 15 and all(c in "0123456789." for c in host)):
                        self.message, self.error = "Paste an IPv4 address and port, e.g. 192.168.60.2:9100.", True
                        return
                    self.fields["port"] = port
                    value, pos, char = "", 0, host
            elif not mod & (pg.KMOD_CTRL | pg.KMOD_ALT) and (not char or key == pg.K_KP_PERIOD):
                char = NUMBER_KEYS.get(key, "")
            allowed = "0123456789." if name == "host" or name in IMAGE_FIELDS else "0123456789"
            if name in IMAGE_FIELDS and FRAMING_LIMITS[name][0] < 0:
                allowed += "-"
            if not char or any(c not in allowed for c in char):
                return
            if len(value)+len(char) > (15 if name == "host" else 6 if "-" in allowed else 5):
                self.message, self.error = "Value too long. Select the field and replace its contents.", True
                return
            value = value[:pos] + char + value[pos:]
            pos += len(char)
        if name in IMAGE_FIELDS:
            whole, _, fraction = value.removeprefix("-").partition(".")
            if "-" in whole or len(whole) > 3 or len(fraction) > 1 or (fraction and not fraction.isdigit()):
                self.message, self.error = "Use a number with at most one decimal place.", True
                return
            self.image_fields[name] = value
            number = self.check_image(name)
            if number is not None:
                self.preview_value(name, number)
        else:
            self.fields[name] = value
        self.cursor, self.selected = pos, False

    def endpoint(self):
        return (self.fields["host"], int(self.fields["port"] or -1),
                int(self.fields["buffer_kib"] or -1))

    def activate(self, name):
        if name == "cancel":
            return "cancel"
        if self.image_page and name in ("image", "save"):
            for key in IMAGE_FIELDS:
                if self.check_image(key) is None:
                    self.focus, self.selected, self.cursor = key, True, len(self.value(key))
                    return
        if name == "image":
            self.image_page = not self.image_page
            self.hover = None
            if self.image_page:
                self.luts = choices()
            self.select("lens" if self.image_page else "image")
        elif name == "enabled":
            self.framing = replace(self.framing, enabled=not self.framing.enabled)
        elif name in IMAGE_SWITCHES:
            chosen = not getattr(self.framing, name)
            self.framing = replace(self.framing, enabled=chosen or self.framing.enabled, **{name: chosen})
        elif name == "lut":
            self.cycle_lut(1)
        elif name == "defaults" and self.image_page:
            self.set_framing(Framing())
            self.message = "Original framing restored. Save to keep it."
        elif name == "defaults":
            defaults = Preferences()
            self.profiles, self.source = defaults.endpoints(), defaults.source
            self.osd = defaults.osd
            self.set_framing(defaults.framing)
            self.fields = {k: str(getattr(defaults, k)) for k in FIELDS}
            self.hotkeys, self.details = defaults.hotkeys, defaults.details
            self.message = "Defaults restored in this window. Choose Save to apply them."
        elif name in MODES and name != self.source:
            endpoint = self.endpoint()
            try:
                validate_endpoint(*endpoint)
            except ValueError:
                self.message = "Invalid entries discarded. The previous connection is unchanged."
                self.error = True
            else:
                self.profiles[self.source] = endpoint
            self.source = name
            self.fields = dict(zip(FIELDS, map(str, self.profiles[name])))
        elif name == "osd" and self.source == "usb":
            self.osd = not self.osd
        elif name == "stats":
            self.details = not self.details
        elif name in ACTIONS:
            self.capture = name
        elif name == "save":
            others = {k: v for k, v in self.profiles.items() if k != self.source}
            prefs = Preferences(*self.endpoint(), details=self.details, hotkeys=self.hotkeys.copy(),
                                source=self.source, profiles=others, osd=self.osd, framing=self.framing)
            try:
                prefs.save()
            except ValueError as exc:
                self.image_page = False
                self.select("host")
                self.message, self.error = str(exc), True
            except OSError:
                self.message, self.error = "Could not save preferences. Check folder access and disk space.", True
            else:
                return prefs
        return None

    def handle(self, event):
        result = None
        if event.type == pg.WINDOWCLOSE:
            return self.framing if self.framing != self.initial_framing else "cancel"
        if (event.type == pg.WINDOWFOCUSLOST or (event.type == pg.MOUSEBUTTONUP and event.button == 1)
                or (event.type == pg.MOUSEMOTION and self.drag and not getattr(event, "buttons", (1,))[0])):
            self.drag = None
            return
        if event.type in (pg.MOUSEMOTION, pg.MOUSEBUTTONDOWN):
            if self.image_page:
                if event.type == pg.MOUSEBUTTONDOWN and event.button == 1:
                    self.drag = next((n for n, r in SLIDERS.items()
                                      if r.inflate(16, 0).collidepoint(event.pos)), None)
                if self.drag and (event.type == pg.MOUSEMOTION or event.button == 1):
                    previous = self.framing
                    self.slide(self.drag, event.pos[0])
                    if event.type == pg.MOUSEBUTTONDOWN or previous != self.framing:
                        self.draw()
                    return
            hit = next((n for n in self.controls() if BOXES[n].collidepoint(event.pos)), None)
            if event.type == pg.MOUSEMOTION:
                if self.image_page and hit is None:
                    hit = next((n for n, r in SLIDERS.items() if r.collidepoint(event.pos)), None)
                if hit == self.hover:
                    return
                self.hover = hit
            elif event.button == 1 and hit:
                if hit == "lut" and event.pos[0] < BOXES["lut"].left+36:
                    self.select(hit)
                    self.cycle_lut(-1)
                elif hit in NUMBERS and getattr(event, "clicks", 1) >= 2:
                    self.select(hit)
                elif hit in NUMBERS and hit == self.focus and not self.selected:
                    x = event.pos[0] - BOXES[hit].x - 11
                    value = self.value(hit)
                    self.cursor = min(range(len(value)+1),
                                      key=lambda i: abs(self.fonts[19].size(value[:i])[0]-x))
                else:
                    self.select(hit)
                    result = self.activate(hit)
        elif event.type == pg.KEYDOWN:
            k, mod = event.key, getattr(event, "mod", 0)
            if k == pg.K_ESCAPE:
                if self.capture:
                    self.select(self.focus)
                else:
                    return "cancel"
            elif k == pg.K_TAB:
                offset = -1 if mod & pg.KMOD_SHIFT else 1
                controls = self.controls()
                self.select(controls[(controls.index(self.focus) + offset) % len(controls)])
            elif self.capture:
                if not getattr(event, "repeat", False):
                    self.assign(k)
            elif self.focus in ("lut", "lut_on") and k in (pg.K_LEFT, pg.K_RIGHT):
                self.cycle_lut(-1 if k == pg.K_LEFT else 1)
            elif k in (pg.K_RETURN, pg.K_KP_ENTER, pg.K_SPACE):
                if not getattr(event, "repeat", False) and (k != pg.K_SPACE or self.focus not in NUMBERS):
                    result = self.activate("save" if self.focus in NUMBERS else self.focus)
            elif self.focus in NUMBERS:
                self.edit(k, mod, getattr(event, "unicode", ""))
        elif event.type != pg.WINDOWEXPOSED:
            return
        if result is None:
            self.draw()
        return result

