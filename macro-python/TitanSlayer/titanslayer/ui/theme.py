# -*- coding: utf-8 -*-
"""Paleta, tipografías y escalado por DPI."""
import ctypes
import ctypes.wintypes
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

BG, SIDEBAR, CARD, CARD_ALT = "#0D0A0C", "#140E11", "#241017", "#331620"
BORDER, GOLD, GOLD_LIGHT = "#4D2130", "#D4AF37", "#F0CE69"
TEXT, MUTED = "#F3EFEA", "#A8999E"
GREEN, RED, AMBER = "#44D27A", "#E05263", "#E5C158"

_scale = 1.0
_family = "Segoe UI"


def enable_dpi_awareness():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("titanslayer.macro")
    except (AttributeError, OSError):
        ctypes.windll.user32.SetProcessDPIAware()


def init(root):
    """Todo se define en píxeles lógicos y se escala igual: nada se recorta al 125 % o 150 %."""
    global _scale, _family
    _scale = max(1.0, root.winfo_fpixels("1i") / 96.0) if sys.platform == "win32" else 1.0
    families = set(tkfont.families(root))
    _family = next((f for f in ("Segoe UI", "Inter", "Open Sans", "DejaVu Sans") if f in families), "TkDefaultFont")
    root.configure(bg=BG)
    root.option_add("*TCombobox*Listbox.background", CARD)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", CARD_ALT)
    root.option_add("*TCombobox*Listbox.selectForeground", GOLD_LIGHT)
    root.option_add("*TCombobox*Listbox.font", font(12))
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TCombobox", fieldbackground=CARD_ALT, background=CARD_ALT, foreground=TEXT,
                    arrowcolor=GOLD, bordercolor=BORDER, lightcolor=CARD_ALT, darkcolor=CARD_ALT,
                    padding=px(3), arrowsize=px(12))
    style.map("TCombobox", fieldbackground=[("readonly", CARD_ALT)], foreground=[("readonly", TEXT)],
              selectbackground=[("readonly", CARD_ALT)], selectforeground=[("readonly", TEXT)],
              bordercolor=[("hover", GOLD)])


def px(value):
    return int(round(value * _scale))


def font(size, weight="normal"):
    return (_family, -px(size), weight)


def mono(size):
    return ("Consolas" if sys.platform == "win32" else "DejaVu Sans Mono", -px(size))


def dark_title_bar(window):
    if sys.platform != "win32":
        return
    try:
        window.update_idletasks()
        handle = ctypes.windll.user32.GetParent(window.winfo_id())
        for attribute, value in ((20, 1), (35, 0x000C0A0D), (36, 0x0037AFD4)):
            number = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, attribute, ctypes.byref(number), 4)
    except (AttributeError, OSError, tk.TclError):
        return


_HWND_TOPMOST = ctypes.wintypes.HWND(-1)
_GA_ROOT = 2
_GWL_EXSTYLE = -20
_GWLP_HWNDPARENT = -8
_WS_EX_TOPMOST = 0x00000008
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_LAYERED = 0x00080000
_WS_EX_NOACTIVATE = 0x08000000
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010
_SWP_FRAMECHANGED = 0x0020
_SWP_SHOWWINDOW = 0x0040
_SW_SHOWNOACTIVATE = 4


def _bind_win32(fn, argtypes, restype):
    try:
        fn.argtypes = argtypes
        fn.restype = restype
    except AttributeError:
        pass
    return fn


def _user32():
    user32 = ctypes.windll.user32
    hwnd_t = ctypes.wintypes.HWND
    if hasattr(user32, "GetAncestor"):
        _bind_win32(user32.GetAncestor, [hwnd_t, ctypes.wintypes.UINT], hwnd_t)
    if hasattr(user32, "GetWindowLongPtrW"):
        _bind_win32(user32.GetWindowLongPtrW, [hwnd_t, ctypes.c_int], ctypes.c_ssize_t)
    if hasattr(user32, "SetWindowLongPtrW"):
        _bind_win32(user32.SetWindowLongPtrW, [hwnd_t, ctypes.c_int, ctypes.c_ssize_t], ctypes.c_ssize_t)
    if hasattr(user32, "GetWindowLongW"):
        _bind_win32(user32.GetWindowLongW, [hwnd_t, ctypes.c_int], ctypes.c_long)
    if hasattr(user32, "SetWindowLongW"):
        _bind_win32(user32.SetWindowLongW, [hwnd_t, ctypes.c_int, ctypes.c_long], ctypes.c_long)
    if hasattr(user32, "SetWindowPos"):
        _bind_win32(
            user32.SetWindowPos,
            [hwnd_t, hwnd_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.wintypes.UINT],
            ctypes.wintypes.BOOL,
        )
    if hasattr(user32, "ShowWindow"):
        _bind_win32(user32.ShowWindow, [hwnd_t, ctypes.c_int], ctypes.wintypes.BOOL)
    if hasattr(user32, "SetWindowDisplayAffinity"):
        _bind_win32(user32.SetWindowDisplayAffinity, [hwnd_t, ctypes.wintypes.DWORD], ctypes.wintypes.BOOL)
    return user32


def _top_hwnd(window, user32=None):
    user32 = user32 or _user32()
    raw_id = window.winfo_id()
    return user32.GetAncestor(raw_id, _GA_ROOT) or raw_id


def _get_window_long(user32, hwnd, index):
    getter = getattr(user32, "GetWindowLongPtrW", None) or user32.GetWindowLongW
    return getter(hwnd, index)


def _set_window_long(user32, hwnd, index, value):
    setter = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
    return setter(hwnd, index, value)


def no_activate(window):
    """La ventana flotante nunca le quita el foco al juego."""
    if sys.platform != "win32":
        return
    try:
        window.update_idletasks()
        user32 = _user32()
        hwnd = _top_hwnd(window, user32)
        style = _get_window_long(user32, hwnd, _GWL_EXSTYLE)
        _set_window_long(
            user32, hwnd, _GWL_EXSTYLE,
            style | _WS_EX_NOACTIVATE | _WS_EX_TOOLWINDOW | _WS_EX_TOPMOST,
        )
        user32.SetWindowPos(
            hwnd, _HWND_TOPMOST, 0, 0, 0, 0,
            _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE | _SWP_FRAMECHANGED,
        )
    except (AttributeError, OSError, tk.TclError):
        return


def prepare_overlay(window):
    """Prepara el overlay superior: sin dueño, sin foco, clic pasante y siempre encima."""
    if sys.platform != "win32":
        return
    try:
        window.update_idletasks()
        user32 = _user32()
        hwnd = _top_hwnd(window, user32)
        # Desvincula el owner para que minimizar TitanSlayer no oculte el banner.
        _set_window_long(user32, hwnd, _GWLP_HWNDPARENT, 0)
        style = _get_window_long(user32, hwnd, _GWL_EXSTYLE)
        _set_window_long(
            user32, hwnd, _GWL_EXSTYLE,
            style | _WS_EX_NOACTIVATE | _WS_EX_TOOLWINDOW | _WS_EX_TRANSPARENT
            | _WS_EX_LAYERED | _WS_EX_TOPMOST,
        )
        user32.SetWindowPos(
            hwnd, _HWND_TOPMOST, 0, 0, 0, 0,
            _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE | _SWP_FRAMECHANGED,
        )
    except (AttributeError, OSError, tk.TclError):
        return


def show_overlay(window, x, y):
    """Muestra y reposiciona el overlay sin activar ni robar foco."""
    if sys.platform != "win32":
        return
    try:
        user32 = _user32()
        hwnd = _top_hwnd(window, user32)
        user32.ShowWindow(hwnd, _SW_SHOWNOACTIVATE)
        user32.SetWindowPos(
            hwnd, _HWND_TOPMOST, int(x), int(y), 0, 0,
            _SWP_NOSIZE | _SWP_NOACTIVATE | _SWP_SHOWWINDOW,
        )
    except (AttributeError, OSError, tk.TclError):
        return


def keep_overlay_topmost(window):
    """Reafirma Z-order TOPMOST sin robar foco cuando el juego está en primer plano."""
    if sys.platform != "win32":
        return
    try:
        user32 = _user32()
        hwnd = _top_hwnd(window, user32)
        user32.SetWindowPos(
            hwnd, _HWND_TOPMOST, 0, 0, 0, 0,
            _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE,
        )
    except (AttributeError, OSError, tk.TclError):
        return


def exclude_from_capture(window):
    """Windows 10 2004+: la ventana se ve en pantalla pero no aparece en las capturas."""
    if sys.platform != "win32":
        return False
    try:
        user32 = _user32()
        return bool(user32.SetWindowDisplayAffinity(_top_hwnd(window, user32), 0x11))
    except (AttributeError, OSError, tk.TclError):
        return False


def draw_shield_logo(canvas, cx, cy, size):
    """Dibuja el escudo con Y cruzada (blanco y negro) sobre un canvas tkinter."""
    s = size / 26.0
    shield = (
        cx - 6 * s, cy - 10 * s,
        cx - 6 * s, cy - 2 * s,
        cx - 10 * s, cy + 2 * s,
        cx - 10 * s, cy + 8 * s,
        cx, cy + 12 * s,
        cx + 10 * s, cy + 8 * s,
        cx + 10 * s, cy + 2 * s,
        cx + 6 * s, cy - 2 * s,
        cx + 6 * s, cy - 10 * s,
        cx, cy - 6 * s,
    )
    canvas.create_polygon(shield, outline=TEXT, width=2, fill="")
    canvas.create_line(cx - 5 * s, cy - 4 * s, cx, cy + 4 * s, fill=TEXT, width=2, capstyle=tk.ROUND, joinstyle=tk.ROUND)
    canvas.create_line(cx + 5 * s, cy - 4 * s, cx, cy + 4 * s, fill=TEXT, width=2, capstyle=tk.ROUND, joinstyle=tk.ROUND)
    canvas.create_line(cx, cy + 4 * s, cx, cy + 10 * s, fill=TEXT, width=2, capstyle=tk.ROUND)
