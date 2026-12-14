# -*- coding: utf-8 -*-
"""Actualizaciones, enlaces externos y atajos globales."""
import ctypes
import http.client
import json
import logging
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

from . import __version__

LOG = logging.getLogger("TitanSlayer")

HOTKEY_VKS = {
    "caps lock": 0x14, "capslock": 0x14,
    "scroll lock": 0x91, "scrolllock": 0x91,
    "insert": 0x2D, "home": 0x24, "end": 0x23,
    "page up": 0x21, "pageup": 0x21,
    "page down": 0x22, "pagedown": 0x22,
    "alt": 0x12, "ctrl": 0x11, "control": 0x11, "shift": 0x10,
}
HOTKEY_VKS.update({f"f{i}": 0x6F + i for i in range(1, 13)})
HOTKEY_VKS.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})


def parse_hotkey_vks(combo):
    """Convierte un atajo tipo 'f6' o 'alt+caps lock' en (vks_modificadores, vk_principal)."""
    parts = [part.strip().lower() for part in str(combo or "").split("+") if part.strip()]
    if not parts:
        return None
    vks = []
    for part in parts:
        vk = HOTKEY_VKS.get(part)
        if vk is None:
            return None
        vks.append(vk)
    return tuple(vks[:-1]), vks[-1]


def version_tuple(text):
    parts = [int("".join(c for c in p if c.isdigit()) or 0) for p in str(text).split(".")]
    return tuple((parts + [0, 0, 0])[:3])


def check_updates(base_url, opener=urllib.request.urlopen):
    """Consulta GET <api>/version -> {"version": "x.y.z", "url": "https://..."}.
    Devuelve (mensaje, url_de_descarga_o_None). Nunca lanza."""
    request = urllib.request.Request(base_url + "/version", headers={"User-Agent": f"TitanSlayer/{__version__}"})
    try:
        with opener(request, timeout=8) as response:
            data = json.loads(response.read(65536).decode("utf-8"))
        latest = str(data["version"])
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.code == 404:
                return "El servidor todavía no publica información de versiones.", None
            return f"El servidor respondió con error {exc.code}.", None
    except (urllib.error.URLError, http.client.HTTPException, OSError):
        return "Sin conexión: no se pudo buscar actualizaciones.", None
    except (ValueError, KeyError, TypeError):
        return "La respuesta de actualizaciones no es válida.", None
    if version_tuple(latest) <= version_tuple(__version__):
        return f"Ya tenés la última versión ({__version__}).", None
    url = str(data.get("url") or "")
    return f"Hay una versión nueva: {latest} (tenés {__version__}).", url if url.startswith("https://") else None


def valid_discord_url(url):
    parsed = urllib.parse.urlparse(str(url).strip())
    return parsed.scheme == "https" and parsed.hostname in ("discord.gg", "discord.com", "www.discord.com")


def open_url(url):
    try:
        return bool(webbrowser.open(url, new=2))
    except webbrowser.Error:
        LOG.exception("No se pudo abrir %s", url)
        return False


class Hotkeys:
    """Atajos globales: funcionan con Roblox en primer plano."""

    def __init__(self, dispatch, poll_key_state=None, poll_interval=0.02, use_win32=None):
        self.dispatch = dispatch
        self.handles, self.last = [], {}
        self._poll_key_state = poll_key_state
        self._poll_interval = max(0.002, float(poll_interval))
        self._use_win32 = (poll_key_state is not None or sys.platform == "win32") if use_win32 is None else bool(use_win32)
        self._stop = threading.Event()
        self._thread = None

    def _fire(self, action):
        now = time.monotonic()
        if now - self.last.get(action, 0.0) >= 0.3:   # ignora la auto-repetición
            self.last[action] = now
            self.dispatch(action)

    def _win32_reader(self):
        if self._poll_key_state is not None:
            return self._poll_key_state
        get_state = ctypes.WinDLL("user32", use_last_error=True).GetAsyncKeyState
        get_state.argtypes = [ctypes.c_int]
        get_state.restype = ctypes.c_short
        return get_state

    def register(self, mapping):
        """Devuelve la lista de atajos que no se pudieron registrar."""
        self.clear()
        failed = []
        if self._use_win32:
            try:
                key_state = self._win32_reader()
            except Exception as exc:
                LOG.warning("No se pudo inicializar GetAsyncKeyState: %s", exc)
                return list(mapping.values())
            bindings = []
            for action, combo in mapping.items():
                parsed = parse_hotkey_vks(combo)
                if parsed is None:
                    LOG.warning("Atajo no reconocido %s", combo)
                    failed.append(combo)
                    continue
                mod_vks, key_vk = parsed
                bindings.append((action, mod_vks, key_vk))
            if not bindings:
                return failed
            stop = threading.Event()
            self._stop = stop
            prev = {
                action: bool(key_state(key_vk) & 0x8000) and all(bool(key_state(m) & 0x8000) for m in mod_vks)
                for action, mod_vks, key_vk in bindings
            }

            def loop():
                while not stop.wait(self._poll_interval):
                    for action, mod_vks, key_vk in bindings:
                        try:
                            active = (
                                bool(key_state(key_vk) & 0x8000)
                                and all(bool(key_state(m) & 0x8000) for m in mod_vks)
                            )
                        except Exception:
                            LOG.debug("Error leyendo estado de tecla para %s", action, exc_info=True)
                            continue
                        if active and not prev[action]:
                            self.dispatch(action)
                        prev[action] = active

            self._thread = threading.Thread(target=loop, daemon=True, name="TitanSlayer-Hotkeys")
            self._thread.start()
            return failed

        try:
            import keyboard
        except ImportError:
            return list(mapping.values())
        for action, combo in mapping.items():
            try:
                self.handles.append(keyboard.add_hotkey(
                    combo, self._fire, args=(action,), suppress=False))
            except Exception as exc:   # la librería lanza varios tipos según el sistema
                LOG.warning("No se pudo registrar %s: %s", combo, exc)
                failed.append(combo)
        return failed

    def clear(self):
        self._stop.set()
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=0.5)
        if not self.handles:
            return
        import keyboard
        for handle in self.handles:
            try:
                keyboard.remove_hotkey(handle)
            except (KeyError, ValueError):
                LOG.debug("Atajo ya quitado")
        self.handles = []
