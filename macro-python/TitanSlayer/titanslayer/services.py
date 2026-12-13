# -*- coding: utf-8 -*-
"""Actualizaciones, enlaces externos y atajos globales."""
import http.client
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

from . import __version__

LOG = logging.getLogger("TitanSlayer")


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

    def __init__(self, dispatch):
        self.dispatch = dispatch
        self.handles, self.last = [], {}

    def _fire(self, action):
        now = time.monotonic()
        if now - self.last.get(action, 0.0) >= 0.3:   # ignora la auto-repetición
            self.last[action] = now
            self.dispatch(action)

    def register(self, mapping):
        """Devuelve la lista de atajos que no se pudieron registrar."""
        self.clear()
        failed = []
        try:
            import keyboard
        except ImportError:
            return list(mapping.values())
        for action, combo in mapping.items():
            try:
                self.handles.append(keyboard.add_hotkey(
                    combo, self._fire, args=(action,), suppress=action == "window"))
            except Exception as exc:   # la librería lanza varios tipos según el sistema
                LOG.warning("No se pudo registrar %s: %s", combo, exc)
                failed.append(combo)
        return failed

    def clear(self):
        if not self.handles:
            return
        import keyboard
        for handle in self.handles:
            try:
                keyboard.remove_hotkey(handle)
            except (KeyError, ValueError):
                LOG.debug("Atajo ya quitado")
        self.handles = []
