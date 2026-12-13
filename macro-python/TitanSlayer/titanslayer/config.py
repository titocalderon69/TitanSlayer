# -*- coding: utf-8 -*-
"""Lectura, saneamiento y guardado atómico de config.json."""
import copy
import json
import logging
import os
import threading

from .vision import CONT_PREFIJOS, normalizar_config_resultado

LOG = logging.getLogger("TitanSlayer")

HOTKEY_ACTIONS = ("record", "start", "pause", "stop", "capture", "window")
DEFAULT_HOTKEYS = {"record": "f6", "start": "f7", "pause": "f5", "stop": "f8",
                   "capture": "f9", "window": "caps lock"}
HOTKEY_CHOICES = tuple(f"f{i}" for i in range(1, 13)) + (
    "caps lock", "scroll lock", "insert", "home", "end", "page up", "page down", "alt+caps lock")


def _number(value, default, low, high, kind=float):
    try:
        return kind(min(high, max(low, float(value))))
    except (TypeError, ValueError, OverflowError):
        return default


def sanitize(raw):
    """Acepta configuraciones viejas o dañadas y devuelve siempre una estructura válida."""
    raw = raw if isinstance(raw, dict) else {}
    old = raw.get("dashboard_stats") if isinstance(raw.get("dashboard_stats"), dict) else {}
    macros, names = [], set()
    raw_macros = raw.get("macros")
    for item in raw_macros if isinstance(raw_macros, (list, tuple)) else ():
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name or name.lower() in names:
            continue
        names.add(name.lower())
        macros.append({"name": name, "image": str(item.get("image") or ""),
                       "actions": str(item.get("actions") or "")})
    hotkeys = dict(DEFAULT_HOTKEYS)
    if old.get("window_hotkey") in HOTKEY_CHOICES:
        hotkeys["window"] = old["window_hotkey"]
    if isinstance(raw.get("hotkeys"), dict):
        for action in HOTKEY_ACTIONS:
            if raw["hotkeys"].get(action) in HOTKEY_CHOICES:
                hotkeys[action] = raw["hotkeys"][action]
    if len(set(hotkeys.values())) != len(hotkeys):
        hotkeys = dict(DEFAULT_HOTKEYS)
    stats = raw.get("stats") if isinstance(raw.get("stats"), dict) else {}
    runs = []
    for item in (old.get("run_times") or [])[-60:]:
        item = item if isinstance(item, dict) else {"seconds": item}
        outcome = item.get("outcome")
        runs.append({"seconds": _number(item.get("seconds"), 0.0, 0.0, 86400.0),
                     "outcome": outcome if outcome in ("win", "loss") else None})
    return {
        "macros": macros,
        "selected": str(raw.get("selected") or ""),
        "modo_multi": bool(raw.get("modo_multi", True)),
        "espera_carga": _number(raw.get("espera_carga"), 5.0, 0.0, 30.0),
        "sensibilidad": _number(raw.get("sensibilidad"), 55, 50, 95, int),
        "auto_contadores": bool(raw.get("auto_contadores", True)),
        "umbral_contador": _number(raw.get("umbral_contador"), 85, 70, 98, int),
        "mission_result": normalizar_config_resultado(raw.get("mission_result")),
        "hotkeys": hotkeys,
        "discord_url": str(raw.get("discord_url") or "").strip(),
        "minimize_on_start": bool(raw.get("minimize_on_start", True)),
        "stats": {k: _number(stats.get(k), 0, 0, 10**9, int) for k in CONT_PREFIJOS},
        "wins": _number(raw.get("wins", old.get("wins")), 0, 0, 10**9, int),
        "losses": _number(raw.get("losses", old.get("losses")), 0, 0, 10**9, int),
        "run_times": _runs(raw.get("run_times")) if "run_times" in raw else runs,
    }


def _runs(items):
    if not isinstance(items, (list, tuple)):
        return []
    result = []
    for item in items[-60:]:
        if isinstance(item, dict):
            result.append({"seconds": _number(item.get("seconds"), 0.0, 0.0, 86400.0),
                           "outcome": item.get("outcome") if item.get("outcome") in ("win", "loss") else None})
    return result


class Config:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.warning = ""
        raw = {}
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8-sig") as handle:
                    raw = json.load(handle)
            except (OSError, ValueError) as exc:
                self.warning = f"config.json dañado; se guardó una copia en config.json.bak ({exc})."
                try:
                    os.replace(path, path + ".bak")
                except OSError:
                    LOG.exception("No se pudo respaldar config.json")
        self.data = sanitize(raw)

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self.data)

    def save(self):
        with self.lock:
            try:
                temporary = self.path + ".tmp"
                with open(temporary, "w", encoding="utf-8") as handle:
                    json.dump(self.data, handle, indent=2, ensure_ascii=False)
                os.replace(temporary, self.path)
                return True
            except OSError:
                LOG.exception("No se pudo guardar config.json")
                return False
