"""Only one live viewer per Windows session, even across portable copies."""

import ctypes as C
from ctypes import wintypes
from contextlib import contextmanager


@contextmanager
def single_viewer():
    # The lifetime of the kernel object is the lock. No lock file is synced.
    kernel = C.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = [C.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    C.set_last_error(0)
    handle = create(None, False, r"Local\TCP Video Streamer.LiveViewer")
    if not handle:
        raise C.WinError(C.get_last_error())
    try:
        yield C.get_last_error() != 183  # ERROR_ALREADY_EXISTS
    finally:
        close(handle)
