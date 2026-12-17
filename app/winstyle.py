"""Windows 11 title-bar styling so the caption bar matches the app theme (silently ignored elsewhere)."""
import sys, ctypes


def _ref(hexcolor):
    h = hexcolor.lstrip("#"); r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


def apply(widget, pal):
    if sys.platform != "win32": return
    try:
        hwnd = int(widget.winId()); dwm = ctypes.windll.dwmapi
        def put(attr, val):
            v = ctypes.c_int(val); dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), ctypes.c_uint(attr), ctypes.byref(v), ctypes.sizeof(v))
        put(20, 1 if pal["dark"] else 0)          # dark caption buttons
        put(35, _ref(pal["bg"]))                   # caption colour
        put(36, _ref(pal["fg"]))                   # caption text
        put(34, _ref(pal["line"]))                 # window border
    except Exception:
        pass
