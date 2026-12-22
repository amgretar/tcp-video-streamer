"""One portable project root, independent of the caller's working directory."""

from pathlib import Path

NAME = "TCP Video Streamer"
VERSION = "3.0.3"
BUILD = "3.0.3"
TITLE = f"{NAME} {VERSION}"
FILE_PREFIX = NAME + " "
APP = Path(__file__).resolve().parent
HOME = APP.parent


def local_path(value):
    """Resolve relative inputs at the project root, including Explorer drops."""
    path = Path(value)
    if path.anchor and not path.is_relative_to(HOME):
        raise ValueError("Choose a path inside the project folder")
    path = (HOME / path).resolve()
    if not path.is_relative_to(HOME):
        raise ValueError("Choose a path inside the project folder")
    return path
