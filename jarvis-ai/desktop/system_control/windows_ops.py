"""Windows API window listing & safe system inspection helpers."""
import ctypes
import sys
from typing import List


def list_visible_windows() -> List[str]:
    """Lists titles of visible top-level Windows applications without modifying them."""
    if sys.platform != "win32":
        return []
    titles: List[str] = []
    user32 = ctypes.windll.user32

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_proc(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
                if title:
                    titles.append(title)
        return True

    user32.EnumWindows(enum_proc, 0)
    return titles
