"""Read the text displayed by a native Proteus Virtual Terminal."""
import ctypes
from ctypes import wintypes


def read_edit_text(handle, limit=32768):
    send = ctypes.WinDLL("user32", use_last_error=True).SendMessageTimeoutW
    send.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p,
                     wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    send.restype = ctypes.c_ssize_t
    buffer = ctypes.create_unicode_buffer(limit + 1)
    copied = ctypes.c_size_t(0)
    if not send(handle, 0x000D, len(buffer), ctypes.cast(buffer, ctypes.c_void_p),
                0x0002, 800, ctypes.byref(copied)):
        raise RuntimeError("The Proteus terminal did not respond to the text read.")
    return buffer.value
