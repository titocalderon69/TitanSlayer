# -*- coding: utf-8 -*-
"""Entradas de teclado y mouse (SendInput) con registro de todo lo que queda presionado."""
import ctypes
import logging
import sys
import threading

LOG = logging.getLogger("TitanSlayer")

VK_MAP = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D,
    "shift": 0x10, "shiftleft": 0xA0, "shiftright": 0xA1,
    "ctrl": 0x11, "control": 0x11, "ctrlleft": 0xA2, "ctrlright": 0xA3,
    "alt": 0x12, "altleft": 0xA4, "altright": 0xA5, "altgr": 0xA5,
    "pause": 0x13, "capslock": 0x14, "esc": 0x1B, "escape": 0x1B,
    "space": 0x20, "pageup": 0x21, "pagedown": 0x22, "end": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "insert": 0x2D, "delete": 0x2E, "scrolllock": 0x91,
    "win": 0x5B, "winleft": 0x5B, "winright": 0x5C,
}
VK_MAP.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
VK_MAP.update({f"f{i}": 0x6F + i for i in range(1, 13)})
EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2D, 0x2E, 0x5B, 0x5C, 0xA3, 0xA5}
BUTTON_VK = {"left": 0x01, "right": 0x02, "middle": 0x04}
KEY_ALIASES = {
    "windows": "winleft", "windowsizquierda": "winleft", "windowsderecha": "winright",
    "leftwindows": "winleft", "rightwindows": "winright",
    "mayus": "capslock", "bloqmayus": "capslock", "espacio": "space",
    "supr": "delete", "suprimir": "delete", "inicio": "home", "fin": "end",
    "repag": "pageup", "avpag": "pagedown",
    "flechaizquierda": "left", "flechaarriba": "up",
    "flechaderecha": "right", "flechaabajo": "down",
    "controlizquierda": "ctrlleft", "controlderecha": "ctrlright",
    "ctrlizquierda": "ctrlleft", "ctrlderecha": "ctrlright",
    "shiftizquierda": "shiftleft", "shiftderecha": "shiftright",
    "altizquierda": "altleft", "altderecha": "altright",
    "intro": "enter",
}


def normalize_key(name):
    """'Left Shift' -> 'shiftleft', 'windows izquierda' -> 'winleft', 'caps lock' -> 'capslock'."""
    parts = str(name or "").strip().lower().split()
    if len(parts) == 2 and parts[0] in ("left", "right"):
        joined = parts[1] + parts[0]
    else:
        joined = "".join(parts)
    return KEY_ALIASES.get(joined, joined)


class WindowsBackend:
    MOVE, ABSOLUTE, VIRTUALDESK = 0x0001, 0x8000, 0x4000
    BUTTON_FLAGS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}

    def __init__(self):
        from ctypes import wintypes
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                        ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        class UNION(ctypes.Union):
            _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]

        class INPUT(ctypes.Structure):
            _anonymous_ = ("u",)
            _fields_ = [("type", wintypes.DWORD), ("u", UNION)]

        self.MOUSEINPUT, self.KEYBDINPUT, self.INPUT = MOUSEINPUT, KEYBDINPUT, INPUT
        self.POINT = wintypes.POINT

    def _send(self, item):
        self.user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(self.INPUT))

    def key(self, name, down):
        name = normalize_key(name)
        vk = VK_MAP.get(name)
        if vk is None and len(name) == 1:
            result = self.user32.VkKeyScanW(ord(name))
            vk = result & 0xFF if result != -1 else None
        if vk is None:
            return False
        scan = self.user32.MapVirtualKeyW(vk, 0)
        flags = (0x0001 if vk in EXTENDED_VKS else 0) | (0 if down else 0x0002)
        item = self.INPUT(type=1)
        if scan:
            item.ki = self.KEYBDINPUT(0, scan, flags | 0x0008, 0, 0)
        else:
            item.ki = self.KEYBDINPUT(vk, 0, flags, 0, 0)
        self._send(item)
        return True

    def _mouse(self, dx, dy, flags):
        item = self.INPUT(type=0)
        item.mi = self.MOUSEINPUT(dx, dy, 0, flags, 0, 0)
        self._send(item)

    def move_rel(self, dx, dy):
        self._mouse(int(dx), int(dy), self.MOVE)

    def move_abs(self, x, y):
        metric = self.user32.GetSystemMetrics
        left, top, width, height = metric(76), metric(77), max(2, metric(78)), max(2, metric(79))
        nx = round((min(max(int(x), left), left + width - 1) - left) * 65535 / (width - 1))
        ny = round((min(max(int(y), top), top + height - 1) - top) * 65535 / (height - 1))
        self._mouse(nx, ny, self.MOVE | self.ABSOLUTE | self.VIRTUALDESK)

    def button(self, name, down):
        flags = self.BUTTON_FLAGS.get(name)
        if not flags:
            return False
        self._mouse(0, 0, flags[0 if down else 1])
        return True

    def cursor(self):
        point = self.POINT()
        self.user32.GetCursorPos(ctypes.byref(point))
        return point.x, point.y

    def button_down(self, name):
        return bool(self.user32.GetAsyncKeyState(BUTTON_VK[name]) & 0x8000)

    def key_name(self, scan_code, fallback):
        """Nombre independiente del idioma de Windows a partir del código de la tecla."""
        name = normalize_key(fallback)
        if name in VK_MAP:
            return name
        vk = self.user32.MapVirtualKeyW(int(scan_code), 3)
        return next((n for n, v in VK_MAP.items() if v == vk), name)

    def focus_window(self, title="Roblox"):
        handle = self.user32.FindWindowW(None, title)
        return bool(handle and self.user32.SetForegroundWindow(handle))


class NullBackend:
    """Fuera de Windows no envía nada: registra las llamadas (se usa en las pruebas)."""

    def __init__(self):
        self.calls, self.position, self.pressed_buttons = [], (0, 0), set()

    def key(self, name, down):
        self.calls.append(("key", name, down))
        return name in VK_MAP

    def move_rel(self, dx, dy):
        self.position = (self.position[0] + int(dx), self.position[1] + int(dy))
        self.calls.append(("rel", int(dx), int(dy)))

    def move_abs(self, x, y):
        self.position = (int(x), int(y))
        self.calls.append(("abs", int(x), int(y)))

    def button(self, name, down):
        self.calls.append(("button", name, down))
        return True

    def cursor(self):
        return self.position

    def button_down(self, name):
        return name in self.pressed_buttons

    def key_name(self, _scan_code, fallback):
        return normalize_key(fallback)

    def focus_window(self, _title="Roblox"):
        return False


def create_backend():
    return WindowsBackend() if sys.platform == "win32" else NullBackend()


class InputController:
    """Fuente única de pulsaciones. Al pausar suelta todo y al reanudar lo vuelve a apretar."""

    def __init__(self, backend):
        self.backend = backend
        self._lock = threading.RLock()
        self._held = []          # [("key"|"button", nombre)]
        self._blocked = False

    def down(self, kind, name):
        with self._lock:
            if (kind, name) not in self._held:
                self._held.append((kind, name))
            if not self._blocked:
                (self.backend.key if kind == "key" else self.backend.button)(name, True)

    def up(self, kind, name):
        with self._lock:
            if (kind, name) in self._held:
                self._held.remove((kind, name))
                if not self._blocked:
                    (self.backend.key if kind == "key" else self.backend.button)(name, False)

    def _release_physical(self):
        for kind, name in reversed(self._held):
            try:
                (self.backend.key if kind == "key" else self.backend.button)(name, False)
            except OSError:
                LOG.exception("No se pudo soltar %s", name)

    def suspend(self):
        with self._lock:
            if not self._blocked:
                self._release_physical()
                self._blocked = True

    def resume(self):
        with self._lock:
            if self._blocked:
                self._blocked = False
                for kind, name in self._held:
                    (self.backend.key if kind == "key" else self.backend.button)(name, True)

    def release_all(self):
        with self._lock:
            if not self._blocked:
                self._release_physical()
            self._held.clear()
            self._blocked = False

    @property
    def held(self):
        with self._lock:
            return tuple(self._held)

    def move_rel(self, dx, dy):
        with self._lock:
            if not self._blocked:
                self.backend.move_rel(dx, dy)

    def move_abs(self, x, y):
        with self._lock:
            if not self._blocked:
                self.backend.move_abs(x, y)
