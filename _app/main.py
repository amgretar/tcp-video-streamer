"""TCP Video Streamer for Windows x64. USB, Wi-Fi and custom TCP inputs."""

import argparse
import os

# Idle UI uses a plain Windows software surface. Leave Direct3D presentation
# exclusively to the native renderer, never a second SDL swap chain.
os.environ["SDL_FRAMEBUFFER_ACCELERATION"] = "0"
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
from instance import single_viewer
from paths import NAME, TITLE, local_path
from gpu_view import run_gpu
from preferences import MODES, Preferences, set_source_flags


def options():
    p = argparse.ArgumentParser(prog=NAME, description=TITLE + " | Visor Native USB, DJI Wi-Fi and custom TCP")
    p.add_argument("--version", action="version", version=TITLE)
    p.add_argument(
        "settings_from",
        nargs="?",
        help="Project-local .mkv or .hevc clip for startup settings",
    )
    prefs = Preferences.load()
    p.set_defaults(details=prefs.details, hotkeys=prefs.hotkeys)
    source = p.add_mutually_exclusive_group()
    source.add_argument("--source", choices=(*MODES, "osd", "hybrid"), metavar="{usb,wifi,tcp}",
                        help="Select a profile for this launch. USB uses its saved OSD setting.")
    source.add_argument("--osd", "--hybrid", dest="source", action="store_const", const="hybrid",
                        help="Select Visor Native USB with hybrid OSD.")
    source.add_argument("--native", dest="source", action="store_const", const="native",
                        help="Select Visor Native USB without OSD.")
    p.set_defaults(source=prefs.source)
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p.add_argument("--buffer-kib", type=int)
    p.add_argument(
        "--logs",
        default="logs",
        help="Project-relative log folder (default: logs)",
    )
    p.add_argument(
        "--seconds", type=float, default=0, help="Optional diagnostic session duration"
    )
    p.add_argument("--direct-gpu", action="store_true", help=argparse.SUPPRESS)
    o = p.parse_args()
    o.usb_osd = prefs.osd
    o.framing = prefs.framing
    if o.source in ("native", "osd", "hybrid"):
        o.usb_osd = o.source != "native"
        o.source = "usb"
    set_source_flags(o)
    o.profiles = prefs.endpoints()
    for attr, value in zip(("host", "port", "buffer_kib"), o.profiles[o.source]):
        if getattr(o, attr) is None:
            setattr(o, attr, value)
    o.profiles[o.source] = (o.host, o.port, o.buffer_kib)
    if o.source == "wifi" and o.settings_from:
        p.error("HEVC settings clips apply only to Visor Native USB and Custom TCP inputs.")
    if not 0 < o.port <= 65535 or not 0 <= o.buffer_kib <= 65536:
        p.error("Invalid port or receive buffer size")
    try:
        o.logs = local_path(o.logs)
        if o.settings_from:
            o.settings_from = local_path(o.settings_from)
            if not o.settings_from.is_file():
                p.error("Copy the settings clip into the project folder first")
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    return o


def record_error(message):
    """Latest fatal error only. Never raise another exception or open a window."""
    from datetime import datetime
    try:
        target = local_path("logs/last-error.txt")
        target.parent.mkdir(parents=True, exist_ok=True)
        text = datetime.now().isoformat(timespec="seconds") + " | " + TITLE + "\n"
        target.write_text(text + str(message)[:4096] + "\n", encoding="utf-8")
    except Exception:
        pass
    try:
        print(message, flush=True)
    except Exception:
        pass


def start_viewer():
    # One application window, including diagnostic launches.
    with single_viewer() as allowed:
        if not allowed:
            return 0
        error = run_gpu(options())
        if error:
            record_error("The Direct GPU viewer stopped. " + str(error))
            return 3
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(start_viewer())
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        record_error(type(exc).__name__ + " - " + str(exc))
        raise SystemExit(3)
