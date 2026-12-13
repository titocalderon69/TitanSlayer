# -*- coding: utf-8 -*-
"""Banner superior de estado: una línea centrada arriba del monitor mientras el macro trabaja.

    ● GRABANDO RUTA  ·  00:04  ·  F8 = Guardar

No roba el foco, deja pasar los clics al juego y (Windows 10 2004+) no aparece en las capturas.
"""
import ctypes
import sys
import tkinter as tk

from . import theme as t
from .widgets import mmss
from ..engine import IDLE, PREP, RECORDING, RETRY, RUNNING, SEARCHING

BG, EDGE, INK = "#120205", "#A17640", "#E2C8A5"


def _join(*parts, sep=" · "):
    return sep.join(p for p in parts if p)


def banner_text(view):
    """Texto del banner para el estado actual, o None si no hay nada que mostrar.

    Prioridad: pausa > pantalla de carga > resultado/acción de Retry > estado normal.
    Ejemplos:
        ● GRABANDO RUTA  ·  00:04  ·  F8 = Finalizar
        ● BUSCANDO SPAWN [Ambiguo: spawn_23] · 17.6%  ·  00:04  ·  F8 = Detener
        ● SPAWN DETECTADO (spawn_23) · 82.4%  ·  00:04  ·  F8 = Detener
        ● CARGANDO MAPA  ·  00:04  ·  F8 = Detener
        ● DERROTA DETECTADA · MOVIENDO AL RETRY  ·  00:25  ·  F8 = Detener
    """
    state, stop = view["state"], view["stop_key"].upper()
    if state == IDLE:
        return None
    if view["paused"]:
        clock = mmss(view["elapsed"])
        return f"● EN PAUSA  ·  {clock}  ·  {view['pause_key'].upper()} = Reanudar  ·  {stop} = Detener"
    if view["loading"] and state == PREP:
        return f"● CARGANDO MAPA · GRABANDO RUTA  ·  {stop} = Cancelar"
    if state == PREP:
        return f"● {_join('PREPARANDO', view['countdown_text'].upper())}  ·  {stop} = Cancelar"
    clock = mmss(view["elapsed"])
    result, action = view.get("result", ""), view.get("action", "")
    end = "Finalizar" if state == RECORDING else "Detener"
    if view["loading"]:
        head = _join("CARGANDO MAPA", "GRABANDO RUTA" if state == RECORDING else "")
    elif state == RETRY:
        head = _join(result, (action or "Detectando Retry").upper())
    else:
        if state == RECORDING:
            base = "GRABANDO RUTA"
        elif state == SEARCHING:
            name = (view["spawn"] or "").strip("¿?")
            if view["found"] and name:
                base = f"SPAWN DETECTADO ({name}) · {view['match']:.1f}%"
            elif view["ambiguous"] and name:
                base = f"BUSCANDO SPAWN [Ambiguo: {name}] · {view['match']:.1f}%"
            elif name:
                base = f"BUSCANDO RUTA [{name}] · {view['match']:.1f}%"
            else:
                base = "BUSCANDO SPAWN..."
        elif state == RUNNING:
            name = (view["spawn"] or "").strip("¿?")
            base = f"SPAWN DETECTADO ({name}) · {view['match']:.1f}%" if name else "EJECUTANDO"
        else:
            return None
        head = _join(result, action.upper() if not result else "", base)
    return f"● {head}  ·  {clock}  ·  {stop} = {end}"


class Banner(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.attributes("-alpha", 0.96)
        self.configure(bg=EDGE)
        self.hidden_from_capture = False
        self._ready = False
        self._text = None
        inner = tk.Frame(self, bg=BG)
        inner.pack(padx=1, pady=1)
        self.label = tk.Label(inner, text="", bg=BG, fg=INK, font=t.mono(11), padx=t.px(18), pady=t.px(7))
        self.label.pack()

    def _prepare(self):
        """Una sola vez, ya visible: sin foco, clics pasan de largo y fuera de las capturas."""
        self.update_idletasks()
        self.hidden_from_capture = t.exclude_from_capture(self)
        t.no_activate(self)
        if sys.platform == "win32":
            user32 = ctypes.windll.user32
            handle = user32.GetParent(self.winfo_id()) or self.winfo_id()
            user32.SetWindowLongW(handle, -20, user32.GetWindowLongW(handle, -20) | 0x20)  # WS_EX_TRANSPARENT
        self._ready = True

    def refresh(self, text, foreground=None):
        if text is None:
            if self._text is not None:
                self.withdraw()
                self._text = None
            return
        foreground = foreground or INK
        if text == self._text and foreground == self._foreground:
            return
        self.label.config(text=text, fg=foreground)
        self.update_idletasks()
        if self._text is None:
            self.deiconify()
            if not self._ready:
                self._prepare()
        self._text = text
        self._foreground = foreground
        width = self.winfo_reqwidth()
        self.geometry(f"+{max(0, (self.winfo_screenwidth() - width) // 2)}+{t.px(10)}")
        self.lift()
