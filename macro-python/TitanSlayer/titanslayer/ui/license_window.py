# -*- coding: utf-8 -*-
"""Pantalla 'Verificación de Licencia'. La red se usa en un hilo aparte."""
import queue
import threading
import tkinter as tk

import key_validator

from . import theme as t
from .widgets import Button, card, label
from ..services import open_url


class LicenseWindow(tk.Toplevel):
    def __init__(self, master, manager, on_success, on_exit, message=""):
        super().__init__(master)
        self.manager, self.on_success, self.on_exit = manager, on_success, on_exit
        self.results = queue.Queue()
        self.title("Verificación de Licencia · TitanSlayer")
        self.configure(bg=t.BG)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", on_exit)
        box = card(self)
        box.pack(padx=t.px(16), pady=t.px(16), fill="both", expand=True)
        logo = tk.Canvas(box, width=t.px(64), height=t.px(48), bg=t.CARD, highlightthickness=0)
        logo.pack(pady=(t.px(10), 0))
        t.draw_shield_logo(logo, t.px(32), t.px(24), t.px(30))
        label(box, "TITANSLAYER", 14, "bold", t.TEXT).pack()
        label(box, "Verificación de Licencia", 13, fg=t.MUTED).pack(pady=(0, t.px(14)))
        label(box, "Pegá tu key", 11, "bold").pack(anchor="w", padx=t.px(24))
        self.key = tk.StringVar()
        entry = tk.Entry(box, textvariable=self.key, font=t.mono(13), width=40, bg=t.BG, fg=t.TEXT,
                         insertbackground=t.GOLD, relief="flat", highlightthickness=1,
                         highlightbackground=t.BORDER, highlightcolor=t.GOLD)
        entry.pack(padx=t.px(24), pady=t.px(6), ipady=t.px(6), fill="x")
        entry.bind("<Return>", lambda _e: self.submit())
        self.status = label(box, message, 11, fg=t.AMBER if message else t.MUTED, wraplength=t.px(360),
                            justify="center", height=3)
        self.status.pack(padx=t.px(24), fill="x")
        row = tk.Frame(box, bg=t.CARD)
        row.pack(padx=t.px(24), fill="x")
        self.verify_button = Button(row, "Verificar", self.submit, "gold", 13, pady=7)
        self.verify_button.pack(side="left", expand=True, fill="x", padx=(0, t.px(4)))
        Button(row, "Obtener Key", self.get_key, size=13, pady=7).pack(
            side="left", expand=True, fill="x", padx=(t.px(4), 0))
        Button(box, "Copiar mi HWID", self.copy_hwid, "ghost", 11).pack(pady=t.px(12))
        t.dark_title_bar(self)
        self.update_idletasks()
        self.geometry(f"+{(self.winfo_screenwidth() - self.winfo_reqwidth()) // 2}"
                      f"+{(self.winfo_screenheight() - self.winfo_reqheight()) // 3}")
        entry.focus_force()
        self.after(100, self._poll)

    def say(self, text, color=t.MUTED):
        self.status.config(text=text, fg=color)

    def get_key(self):
        if open_url(key_validator.GET_KEY_URL):
            self.say("Se abrió el navegador para obtener tu key.")
        else:
            self.master.clipboard_clear()
            self.master.clipboard_append(key_validator.GET_KEY_URL)
            self.say("No se pudo abrir el navegador: copié el enlace al portapapeles.", t.AMBER)

    def _background(self, kind, work):
        def run():
            try:
                self.results.put((kind, work()))
            except Exception as exc:   # la ventana no puede quedar en "Verificando…"
                key_validator.LOG.exception("Fallo de verificación")
                self.results.put(("error", str(exc)))
        threading.Thread(target=run, daemon=True).start()

    def submit(self):
        if str(self.verify_button["state"]) == "disabled":
            return
        key = self.key.get()
        self.verify_button.enable(False)
        self.say("Verificando…", t.GOLD)
        self._background("result", lambda: self.manager.validate(key))

    def copy_hwid(self):
        self.say("Leyendo el identificador del equipo…")
        self._background("hwid", lambda: self.manager.hwid)

    def _poll(self):
        try:
            kind, value = self.results.get_nowait()
        except queue.Empty:
            self.after(100, self._poll)
            return
        if kind == "hwid":
            self.master.clipboard_clear()
            self.master.clipboard_append(value)
            self.say("HWID copiado al portapapeles.", t.GREEN)
        elif kind == "error":
            self.say(f"Error inesperado: {value}", t.RED)
            self.verify_button.enable(True)
        elif value[0] == "valid":
            self.destroy()
            self.on_success()
            return
        else:
            self.say(value[1], t.RED if value[0] == "invalid" else t.AMBER)
            self.verify_button.enable(True)
        self.after(100, self._poll)
