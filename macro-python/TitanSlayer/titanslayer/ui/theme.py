# -*- coding: utf-8 -*-
"""Paleta, tipografías y escalado por DPI."""
import ctypes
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


def no_activate(window):
    """La ventana flotante nunca le quita el foco al juego."""
    if sys.platform != "win32":
        return
    window.update_idletasks()
    user32 = ctypes.windll.user32
    handle = user32.GetParent(window.winfo_id()) or window.winfo_id()
    style = user32.GetWindowLongW(handle, -20)
    user32.SetWindowLongW(handle, -20, style | 0x08000000 | 0x00000080)


def exclude_from_capture(window):
    """Windows 10 2004+: la ventana se ve en pantalla pero no aparece en las capturas."""
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    handle = user32.GetAncestor(window.winfo_id(), 2)
    return bool(user32.SetWindowDisplayAffinity(handle, 0x11))
