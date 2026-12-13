# -*- coding: utf-8 -*-
"""Licencias de TitanSlayer: verificación online por HWID contra TitanFlow.

    POST /api/license/verify
    cuerpo: {"key": "...", "hwid": "<64 hex>", "app_name": "TitanSlayer",
             "app_version": "5.15.0"}
    solo {"status": "valid"} concede acceso.
"""
import ctypes
import hashlib
import http.client
import json
import logging
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from titanslayer import __version__

LOG = logging.getLogger("TitanSlayer")

GET_KEY_URL = "https://titanflow-license.titanflow-license-260.workers.dev/get-key"
API_BASE_URL = "https://titanflow-license.titanflow-license-260.workers.dev"
VERIFY_PATH = "/api/license/verify"
MAX_SESSION = 24 * 3600
USER_AGENT = "TitanSlayer/5.15"   # Cloudflare suele bloquear el agente por defecto de Python
APP_NAME = "TitanSlayer"
APP_VERSION = __version__


def smbios_uuid(table):
    """UUID del equipo (estructura tipo 1) dentro de la tabla SMBIOS cruda, o ''."""
    offset = 8   # cabecera RawSMBIOSData
    while offset + 4 <= len(table):
        kind, length = table[offset], table[offset + 1]
        if length < 4:
            break
        if kind == 1 and length >= 24:
            return table[offset + 8:offset + 24].hex()
        offset += length
        while offset + 1 < len(table) and table[offset:offset + 2] != b"\0\0":
            offset += 1
        offset += 2
    return ""


def _windows_identifiers():
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                        winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as handle:
        machine_guid = str(winreg.QueryValueEx(handle, "MachineGuid")[0])
    kernel32 = ctypes.windll.kernel32
    provider = 0x52534D42   # 'RSMB'
    size = kernel32.GetSystemFirmwareTable(provider, 0, None, 0)
    table = ctypes.create_string_buffer(size or 1)
    kernel32.GetSystemFirmwareTable(provider, 0, table, size)
    return [smbios_uuid(table.raw[:size]), machine_guid]


_hwid_cache = ""
_hwid_lock = threading.Lock()


def get_hwid():
    global _hwid_cache
    with _hwid_lock:
        if not _hwid_cache:
            if sys.platform == "win32":
                values = _windows_identifiers()
            else:
                values = [str(uuid.getnode())]
            _hwid_cache = hashlib.sha256("|".join(v.strip().upper() for v in values).encode()).hexdigest()
        return _hwid_cache


def parse_time(value):
    """ISO 8601 o epoch (segundos o milisegundos) -> epoch en segundos, o None."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value / 1000.0 if value > 1e11 else float(value)
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        moment = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp()


def default_session_path():
    root = os.environ.get("TITANSLAYER_DATA") or os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "TitanSlayer")
    return os.path.join(root, "session.dat")


class LicenseManager:
    """Estados de `validate`/`refresh`: 'valid', 'invalid', 'offline', 'error'."""

    def __init__(self, path=None, opener=urllib.request.urlopen, clock=time.time, hwid=None):
        self.path = path or default_session_path()
        self.opener, self.clock = opener, clock
        self._hwid = hwid
        self.lock = threading.RLock()
        self.session = None
        self._session_id = 0

    @property
    def hwid(self):
        with self.lock:
            if not self._hwid:
                self._hwid = get_hwid()
            return self._hwid

    def _request(self, key):
        body = json.dumps({"key": key, "hwid": self.hwid, "app_name": APP_NAME,
                           "app_version": APP_VERSION}).encode()
        request = urllib.request.Request(
            API_BASE_URL + VERIFY_PATH, data=body, method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": USER_AGENT})
        try:
            with self.opener(request, timeout=10) as response:
                return response.status, response.read(65536)
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, exc.read(65536)

    def _verify_online(self, key):
        key = str(key or "").strip()
        if not 4 <= len(key) <= 256:
            return "invalid", "Ingresá una key válida.", None
        try:
            status, body = self._request(key)
        except (urllib.error.URLError, http.client.HTTPException, OSError):
            return "offline", "No se pudo conectar con el servidor de licencias. Revisá tu conexión.", None
        try:
            data = json.loads(body.decode("utf-8"))
            data = data if isinstance(data, dict) else {}
        except (ValueError, UnicodeDecodeError):
            data = {}
        message = str(data.get("message") or data.get("error") or "")[:200]
        api_status = data.get("status")
        if api_status in ("invalid", "expired", "hwid_invalid"):
            return api_status, message or {
                "invalid": "La key es inválida.",
                "expired": "La key está vencida. Obtené una nueva.",
                "hwid_invalid": "La key pertenece a otro equipo.",
            }[api_status], None
        if status >= 500 or status == 429:
            return "offline", f"El servidor no está disponible (HTTP {status}). Probá más tarde.", None
        if status >= 400:
            return "invalid", message or f"El servidor rechazó la key (HTTP {status}).", None
        if api_status != "valid":
            return "error", "La respuesta del servidor no tiene el formato esperado.", None
        if "hwid" in data and str(data["hwid"] or "").lower() != self.hwid.lower():
            return "hwid_invalid", message or "La key pertenece a otro equipo.", None
        now = self.clock()
        expires = parse_time(data.get("expires_at"))
        if data.get("expires_at") is not None and expires is None:
            return "error", "La fecha de vencimiento del servidor no se entiende.", None
        expires = min(expires if expires is not None else now + MAX_SESSION, now + MAX_SESSION)
        if expires <= now:
            return "expired", "La key está vencida. Obtené una nueva.", None
        session = {"key": key, "hwid": self.hwid, "expires": expires, "seen": now}
        return "valid", message or "Licencia activada.", session

    def validate(self, key):
        status, message, session = self._verify_online(key)
        if status == "valid" and session is not None:
            with self.lock:
                self._session_id += 1
                self.session = session
            return status, message
        self.clear()
        return status, message

    def _save(self):
        """Las sesiones no se persisten: cada inicio requiere una verificación online."""
        return None

    def load(self):
        """No acepta credenciales locales: el acceso se concede solo tras validate()."""
        with self.lock:
            self.session = None
        return False

    def remaining(self):
        with self.lock:
            if not self.session:
                return 0.0
            now = self.clock()
            if now < self.session["seen"] - 300:
                return 0.0
            return max(0.0, self.session["expires"] - now)

    def is_active(self):
        return self.remaining() > 0

    def touch(self):
        with self.lock:
            if self.session and self.clock() > self.session["seen"]:
                self.session["seen"] = self.clock()

    def refresh(self):
        """Revalida online y revoca la sesión ante cualquier resultado distinto de valid."""
        with self.lock:
            key = self.session["key"] if self.session else ""
            session_id = self._session_id
        if not key:
            self.clear()
            return "invalid", "No hay una sesión activa."
        status, message, session = self._verify_online(key)
        with self.lock:
            if self._session_id != session_id:
                return "valid", "Sesión actualizada."
            if status == "valid" and session is not None:
                self.session = session
            else:
                self._session_id += 1
                self.session = None
        return status, message

    def stored_key(self):
        with self.lock:
            return self.session["key"] if self.session else ""

    def clear(self):
        with self.lock:
            self.session = None
            try:
                os.remove(self.path)
            except FileNotFoundError:
                return
            except OSError:
                LOG.exception("No se pudo borrar la sesión")


def format_remaining(seconds):
    minutes = int(seconds // 60)
    return f"{minutes // 60} h {minutes % 60:02d} min" if minutes >= 60 else f"{minutes} min"
