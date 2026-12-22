"""Diagnostic shortcuts and optional status for the native 640 x 52 overlay."""

from functools import lru_cache

import pygame as pg
from preferences import ACTIONS
from theme import (
    ACCENT, ALERT, BG, CAUTION, DANGER, DETAIL, KEYCAP, RECOVERY, STATUS, TEXT, WARNING,
)


def bundled_font(size, bold=False):
    # pygame-ce packages FreeSans Bold. No system font discovery is needed.
    face = pg.font.Font(None, round(size * 1.3))
    face.set_bold(bold)
    return face


def _ink(font, text, color):
    image = font.render(text, True, color)
    return image.subsurface(image.get_bounding_rect())


@lru_cache(maxsize=4)
def wifi_badge(provisional=False, paused=False):
    """Recovery needs the warning for every frame, even with details hidden."""
    font = bundled_font(21 if provisional else 23, bold=True)
    if paused:
        heading = ("Wi-Fi paused / Stale / Unverified" if provisional
                   else "Wi-Fi paused / Stale picture")
    else:
        heading = "Wi-Fi recovery preview / Unverified" if provisional else "Wifi streaming has high latency."
    return _flight_warning(font, heading)


@lru_cache(maxsize=2)
def usb_preview_badge(check_image=False):
    heading = "Check image / USB OSD unverified" if check_image else "USB OSD / Unverified"
    return _flight_warning(bundled_font(21, bold=True), heading)


def _flight_warning(font, heading):
    first = _ink(font, heading, TEXT)
    second = _ink(font, "Do not use for FPV flying.", WARNING)
    width = max(first.get_width(), second.get_width()) + 36
    bar = pg.Surface((width, 52), 0, 32)
    bar.fill(DANGER)
    bar.fill(WARNING, (0, 0, 6, 52))
    for ink, y in ((first, 14), (second, 38)):
        bar.blit(ink, ink.get_rect(midleft=(18, y)))
    return pg.image.tobytes(bar, "BGRA"), width, 52


@lru_cache(maxsize=1)
def recovery_badge():
    """One-line USB recovery notice, also used during a quick switch to Raw."""
    ink = _ink(bundled_font(23, bold=True), "Native/Hybrid mode recovered.", TEXT)
    width = ink.get_width() + 36
    bar = pg.Surface((width, 52), 0, 32)
    bar.fill(RECOVERY)
    bar.fill(ACCENT, (0, 0, 6, 52))
    bar.blit(ink, ink.get_rect(midleft=(18, 26)))
    return pg.image.tobytes(bar, "BGRA"), width, 52


@lru_cache(maxsize=12)
def _keys(width, logging, recording, bindings):
    keys = dict(zip(ACTIONS, bindings))
    cols = (
        ((keys["raw"], "Raw"), (keys["properties"], "Properties")),
        ((keys["logging"], "Logging on" if logging else "Logging off"), (keys["details"], "Details")),
        ((keys["recording"], "Recording on" if recording else "Recording off"),
         (keys["disconnect"], "Disconnect")),
        ((keys["fullscreen"], "Fullscreen"), (keys["reconnect"], "Reconnect")),
        ((keys["quit"] + "/Esc", "Quit"),),
    )
    for size in range(14, 9, -1):
        face = bundled_font(size)
        bold = bundled_font(size - 1, bold=True)
        widths = [max(18, *(bold.size(k)[0] + 8 for k, _ in col)) for col in cols]
        spans = [
            w
            + 6
            + max(
                face.size(s.removesuffix(" on") + " off" if s.endswith(" on") else s)[0]
                for _, s in col
            )
            for col, w in zip(cols, widths)
        ]
        if sum(spans) + 40 <= width:
            break
    bar = pg.Surface((width, 36), 0, 32)
    bar.fill(BG)
    gap = (width - 20 - sum(spans)) / (len(cols) - 1)
    x = 10
    for col, w, span in zip(cols, widths, spans):
        for y, (key, label) in zip((9, 27) if len(col) == 2 else (18,), col):
            rect = pg.Rect(round(x), y - 8, w, 16)
            pg.draw.rect(bar, KEYCAP, rect, border_radius=3)
            ink = _ink(bold, key, ACCENT)
            bar.blit(ink, ink.get_rect(center=rect.center))
            color = (
                ALERT
                if key == keys["recording"] and recording
                else ACCENT
                if key == keys["logging"] and logging
                else TEXT
            )
            ink = _ink(face, label, color)
            bar.blit(ink, ink.get_rect(midleft=(rect.right + 6, y)))
        x += span + gap
    return bar


def badge(label, warning, available, logging, recording, bindings):
    """Regular Diagnostics strip, including when details are hidden."""
    width = max(1, min(640, int(available)))
    layout = max(width, 560)
    keys = _keys(layout, logging, recording, bindings)
    if label and label.strip():
        bar = pg.Surface((layout, 52), 0, 32)
        bar.fill(CAUTION if warning else STATUS)
        bar.blit(keys, (0, 0))
        color = WARNING if warning else DETAIL
        label = label.strip()[:180]
        for size in (13, 12, 11, 10):
            font = bundled_font(size, bold=True)
            if font.size(label)[0] <= layout - 20:
                break
        while len(label) > 3 and font.size(label)[0] > layout - 20:
            label = label[:-4].rstrip() + "..."
        ink = _ink(font, label, color)
        bar.blit(ink, ink.get_rect(midleft=(10, 44)))
    else:
        bar = keys
    if width < layout:
        bar = pg.transform.smoothscale(bar, (width, bar.get_height()))
    return pg.image.tobytes(bar, "BGRA"), width, bar.get_height()
