# -*- coding: utf-8 -*-
"""Ventana principal."""
import logging
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
import key_validator

from . import theme as t
from .license_window import LicenseWindow
from .banner import Banner, banner_text
from .widgets import (Button, RunChart, Slider, Tooltip, card, checkbox, hhmmss, label, median, mmss)
from .. import __version__, script, services, vision
from ..config import HOTKEY_CHOICES
from ..engine import ACTIVE, IDLE, PREP, RECORDING

LOG = logging.getLogger("TitanSlayer")

MODE_MULTI, MODE_SINGLE = "Multi-spawn automático", "Spawn único"
STATES = {"idle": ("En espera", t.MUTED), "prep": ("Preparando", t.AMBER), "rec": ("Grabando", t.RED),
          "scan": ("Buscando spawn", t.GOLD), "run": ("Ejecutando", t.GREEN), "retry": ("Reintentando", t.RED)}
REWARDS = (("fragments", "Fragmentos divinos"), ("scrolls", "Pergaminos"), ("serums", "Sueros"),
           ("games", "Partidas iniciadas"), ("yellow_fragments", "Fragm. amarillos"),
           ("red_fragments", "Fragm. rojos"), ("green_fragments", "Fragm. verdes"),
           ("blue_fragments", "Fragm. azules"))
HOTKEY_LABELS = (("record", "Grabar"), ("start", "Iniciar / reanudar"), ("pause", "Pausar"),
                 ("stop", "Detener"), ("capture", "Capturar zona"), ("window", "Mostrar / ocultar"))
IMAGE_TYPES = [("Imágenes", "*.png *.jpg *.jpeg *.bmp *.webp")]


def photo(master, image, width, height):
    """Imagen BGR -> PhotoImage que entra en width×height."""
    h, w = image.shape[:2]
    scale = min(width / w, height / h)
    resized = cv2.resize(image, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    ok, buffer = cv2.imencode(".png", resized)
    return tk.PhotoImage(master=master, data=buffer.tobytes(), format="png") if ok else None


class App:
    def __init__(self, root, config, stats, engine, manager, hotkeys_factory=services.Hotkeys):
        self.root, self.config, self.stats, self.engine, self.manager = root, config, stats, engine, manager
        self.ui_queue = queue.Queue()
        self.hotkeys = hotkeys_factory(lambda action: self.ui_queue.put(("hotkey", action)))
        self.license_window = None
        self.capturing = False
        self.revalidating = False
        self._license_gen = 0
        self._last_revalidation = 0.0
        self._editor_name = ""
        self._reset_job = None
        self._jobs = {}
        self._preview = None
        self._ticks = 0

        root.title("TitanSlayer · AoT Revolution")
        root.geometry(f"{t.px(820)}x{t.px(520)}")
        root.minsize(t.px(780), t.px(490))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self.banner = Banner(root)
        engine.sync_spawns()
        self.refresh_spawns()
        if manager.is_active():
            self.apply_hotkeys()
        t.dark_title_bar(root)
        self.show_page("dashboard")
        self.status(f"TitanSlayer iniciado. {len(self.config.data['macros'])} spawns cargados.")
        if config.warning:
            self.status(config.warning, t.AMBER)
        self._schedule("events", 50, self._poll)
        self._schedule("tick", 200, self._tick)

    def _schedule(self, name, delay, work):
        self._jobs[name] = self.root.after(delay, work)

    # ================= construcción =================
    def _build(self):
        bar = tk.Frame(self.root, bg=t.SIDEBAR)
        bar.pack(side="bottom", fill="x")
        self.status_label = label(bar, "Listo.", 11, fg=t.MUTED, anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True, padx=t.px(10), pady=t.px(2))
        label(bar, f"v{__version__}", 10, fg=t.MUTED).pack(side="right", padx=t.px(10))
        self._build_sidebar()
        host = tk.Frame(self.root, bg=t.BG)
        host.pack(side="left", fill="both", expand=True, padx=t.px(8), pady=t.px(8))
        self.pages = {name: tk.Frame(host, bg=t.BG) for name in ("dashboard", "macro", "settings")}
        self._build_dashboard(self.pages["dashboard"])
        self._build_macro(self.pages["macro"])
        self._build_settings(self.pages["settings"])

    def _build_sidebar(self):
        side = tk.Frame(self.root, bg=t.SIDEBAR, width=t.px(176))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        # El logotipo se ajusta al ancho medido: nunca se corta.
        logo = tk.Canvas(side, width=t.px(176), height=t.px(52), bg=t.SIDEBAR, highlightthickness=0)
        logo.pack()
        size = 22
        while True:
            item = logo.create_text(t.px(88), t.px(22), text="TITANSLAYER", fill=t.GOLD, font=t.font(size, "bold"))
            x0, _, x1, _ = logo.bbox(item)
            if x1 - x0 <= t.px(156) or size <= 10:
                break
            logo.delete(item)
            size -= 1
        logo.create_text(t.px(88), t.px(42), text="AOT REVOLUTION", fill=t.MUTED, font=t.font(10, "bold"))
        self.nav = {}
        for name, text in (("dashboard", "Panel Principal"), ("macro", "Spawns y Macro"),
                           ("settings", "Configuración")):
            button = Button(side, text, lambda n=name: self.show_page(n), "ghost", 12, pady=6, anchor="w")
            button.pack(fill="x", padx=t.px(8), pady=t.px(2))
            self.nav[name] = button
        bottom = tk.Frame(side, bg=t.SIDEBAR)
        bottom.pack(side="bottom", fill="x", padx=t.px(8), pady=t.px(8))
        badge = card(bottom)
        badge.pack(fill="x", pady=(0, t.px(6)))
        self.license_title = label(badge, "● Licencia", 11, "bold", t.MUTED)
        self.license_title.pack(anchor="w", padx=t.px(8), pady=(t.px(4), 0))
        self.license_detail = label(badge, "", 10, fg=t.MUTED)
        self.license_detail.pack(anchor="w", padx=t.px(8), pady=(0, t.px(4)))
        self.update_button = Button(bottom, "Buscar actualizaciones", self.check_updates, size=11)
        self.update_button.pack(fill="x", pady=t.px(2))
        Button(bottom, "Comunidad Discord", self.open_discord, size=11).pack(fill="x", pady=t.px(2))
        keys = card(side)
        keys.pack(side="bottom", fill="x", padx=t.px(8))
        label(keys, "ATAJOS", 10, "bold", t.GOLD).pack(anchor="w", padx=t.px(8), pady=(t.px(3), 0))
        self.hint = label(keys, "", 10, justify="left")
        self.hint.pack(anchor="w", padx=t.px(8), pady=(0, t.px(4)))

    def _title(self, parent, text):
        head = tk.Frame(parent, bg=t.BG)
        head.pack(fill="x", pady=(0, t.px(6)))
        label(head, text, 19, "bold", t.GOLD).pack(side="left")
        return head

    def _build_dashboard(self, page):
        head = self._title(page, "Panel Principal")
        self.spawn_box = ttk.Combobox(head, state="readonly", width=11, font=t.font(12))
        self.spawn_box.pack(side="right", padx=t.px(6))
        self.spawn_box.bind("<<ComboboxSelected>>", lambda _e: self.select_spawn(self.spawn_box.get()))
        self.mode_box = ttk.Combobox(head, state="readonly", width=21, font=t.font(12),
                                     values=(MODE_MULTI, MODE_SINGLE))
        self.mode_box.current(0 if self.config.data["modo_multi"] else 1)
        self.mode_box.pack(side="right")
        self.mode_box.bind("<<ComboboxSelected>>", lambda _e: self.set_mode(self.mode_box.get()))

        control = card(page)
        control.pack(fill="x")
        top = tk.Frame(control, bg=t.CARD)
        top.pack(fill="x", padx=t.px(8), pady=(t.px(5), t.px(2)))
        self.state_label = label(top, "● En espera", 13, "bold", t.MUTED)
        self.state_label.pack(side="left")
        self.detail_label = label(top, "", 11, fg=t.MUTED)
        self.detail_label.pack(side="left", padx=t.px(8))
        row = tk.Frame(control, bg=t.CARD)
        row.pack(fill="x", padx=t.px(6), pady=(0, t.px(6)))
        self.controls = {}
        for column, (action, style) in enumerate(
                (("record", "normal"), ("start", "green"), ("pause", "amber"), ("stop", "red"))):
            row.grid_columnconfigure(column, weight=1, uniform="control")
            button = Button(row, "", lambda a=action: self.action(a, from_ui=True), style, 12, pady=5)
            button.grid(row=0, column=column, sticky="ew", padx=t.px(2))
            self.controls[action] = button
        self.progress = tk.Canvas(control, height=t.px(3), bg=t.BORDER, highlightthickness=0)
        self.progress.pack(fill="x")

        metrics = tk.Frame(page, bg=t.BG)
        metrics.pack(fill="x", pady=t.px(6))
        boxes = []
        for column, title in enumerate(("TASA DE VICTORIA", "PARTIDAS", "TIEMPO DE SESIÓN")):
            metrics.grid_columnconfigure(column, weight=1, uniform="metric")
            box = card(metrics)
            box.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else t.px(6), 0))
            label(box, title, 10, "bold", t.MUTED).pack(anchor="w", padx=t.px(10), pady=(t.px(4), 0))
            value = label(box, "—", 23, "bold", t.GOLD if column < 2 else t.TEXT)
            value.pack(anchor="w", padx=t.px(10))
            detail = label(box, "", 10, fg=t.MUTED)
            detail.pack(anchor="w", padx=t.px(10), pady=(0, t.px(5)))
            boxes.append((value, detail))
        (self.rate_value, self.rate_detail), (self.games_value, self.games_detail), \
            (self.time_value, self.time_detail) = boxes

        rewards = card(page)
        rewards.pack(fill="x")
        head = tk.Frame(rewards, bg=t.CARD)
        head.pack(fill="x", padx=t.px(8), pady=(t.px(3), 0))
        label(head, "Contadores de Recompensas", 12, "bold", t.GOLD).pack(side="left")
        self.reset_button = Button(head, "Reiniciar", self.reset_stats, size=10, pady=1)
        self.reset_button.pack(side="right")
        grid = tk.Frame(rewards, bg=t.CARD)
        grid.pack(fill="x", padx=t.px(5), pady=t.px(4))
        self.reward_values = {}
        for index, (key, title) in enumerate(REWARDS):
            grid.grid_columnconfigure(index % 4, weight=1, uniform="reward")
            tile = card(grid, t.CARD_ALT)
            tile.grid(row=index // 4, column=index % 4, sticky="ew", padx=t.px(2), pady=t.px(2))
            label(tile, title, 10, fg=t.MUTED).pack(side="left", padx=(t.px(6), 0), pady=t.px(2))
            value = label(tile, "0", 14, "bold")
            value.pack(side="right", padx=t.px(6))
            self.reward_values[key] = value

        chart = card(page)
        lower = tk.Frame(page, bg=t.BG)
        lower.pack(fill="both", expand=True, pady=(t.px(6), 0))
        chart.pack(in_=lower, side="left", fill="both", expand=True)
        head = tk.Frame(chart, bg=t.CARD)
        head.pack(fill="x", padx=t.px(8), pady=(t.px(3), 0))
        label(head, "Run times", 12, "bold", t.GOLD).pack(side="left")
        self.median_label = label(head, "Median: —", 11, fg=t.MUTED)
        self.median_label.pack(side="right")
        self.chart = RunChart(chart)
        self.chart.pack(fill="both", expand=True, padx=t.px(4), pady=(0, t.px(4)))

        activity = card(lower)
        activity.pack(side="right", fill="both", padx=(t.px(6), 0))
        activity.configure(width=t.px(255))
        activity.pack_propagate(False)
        label(activity, "Activity", 13, "bold", t.GOLD).pack(anchor="w", padx=t.px(10), pady=(t.px(7), t.px(3)))
        activity_body = tk.Frame(activity, bg=t.CARD)
        activity_body.pack(fill="both", expand=True, padx=t.px(7), pady=(0, t.px(7)))
        self.activity_box = tk.Listbox(
            activity_body, height=8, bg=t.BG, fg=t.TEXT, selectbackground=t.BORDER,
            selectforeground=t.GOLD_LIGHT, font=t.font(10), relief="flat", bd=0,
            highlightthickness=0, activestyle="none")
        self.activity_box.pack(fill="both", expand=True)

    def _build_macro(self, page):
        self._title(page, "Spawns y Macro")
        body = tk.Frame(page, bg=t.BG)
        body.pack(fill="both", expand=True)

        left = card(body)
        left.pack(side="left", fill="y", padx=(0, t.px(6)))
        for text, command in (("Quitar punto", self.delete_spawn), ("Agregar imágenes…", self.add_images),
                              ("+ Nuevo punto", self.new_spawn)):
            Button(left, text, command, size=11).pack(side="bottom", fill="x", padx=t.px(6), pady=t.px(2))
        self.spawn_list = tk.Listbox(left, width=17, height=4, exportselection=False, activestyle="none",
                                     font=t.font(12), bg=t.BG, fg=t.TEXT, selectbackground=t.GOLD,
                                     selectforeground="#000000", relief="flat", highlightthickness=0)
        self.spawn_list.pack(side="top", fill="both", expand=True, padx=t.px(6), pady=t.px(6))
        self.spawn_list.bind("<<ListboxSelect>>", self._list_selected)

        right = card(body)
        right.pack(side="left", fill="both", expand=True)
        top = tk.Frame(right, bg=t.CARD)
        top.pack(fill="x", padx=t.px(8), pady=t.px(6))
        frame = tk.Frame(top, width=t.px(190), height=t.px(108), bg=t.BG)
        frame.pack(side="left")
        frame.pack_propagate(False)
        self.preview_label = label(frame, "Sin imagen", 11, fg=t.MUTED)
        self.preview_label.pack(expand=True)
        fields = tk.Frame(top, bg=t.CARD)
        fields.pack(side="left", fill="both", expand=True, padx=(t.px(8), 0))
        label(fields, "Nombre del punto", 10, "bold", t.MUTED).pack(anchor="w")
        self.name_var = tk.StringVar()
        self.name_entry = tk.Entry(fields, textvariable=self.name_var, font=t.font(13, "bold"), bg=t.BG,
                                   fg=t.TEXT, insertbackground=t.GOLD, relief="flat", highlightthickness=1,
                                   highlightbackground=t.BORDER, highlightcolor=t.GOLD)
        self.name_entry.pack(fill="x", ipady=t.px(3))
        self.image_label = label(fields, "", 10, fg=t.MUTED, anchor="w")
        self.image_label.pack(fill="x", pady=t.px(2))
        row = tk.Frame(fields, bg=t.CARD)
        row.pack(fill="x")
        Button(row, "Elegir imagen…", self.choose_image, size=11, padx=6).pack(side="left", padx=(0, t.px(4)))
        Button(row, "Capturar spawn", lambda: self.capture("spawn"), size=11, padx=6).pack(side="left")

        head = tk.Frame(right, bg=t.CARD)
        head.pack(fill="x", padx=t.px(8))
        label(head, "Ruta (acciones)", 11, "bold", t.GOLD).pack(side="left")
        help_mark = label(head, " ⓘ ", 12, fg=t.MUTED, cursor="question_arrow")
        help_mark.pack(side="left")
        Tooltip(help_mark, "Comandos: " + script.HELP)
        self.lines_label = label(head, "", 10, fg=t.MUTED)
        self.lines_label.pack(side="right")

        footer = tk.Frame(right, bg=t.CARD)
        footer.pack(side="bottom", fill="x", padx=t.px(8), pady=t.px(6))
        self.edit_buttons = []
        for text, command, style in (("Guardar", self.save_editor, "gold"), ("Probar ruta", self.test_route, "normal"),
                                     ("Vaciar", self.clear_route, "red"),
                                     ("Capturar zona", lambda: self.capture("zone"), "normal"),
                                     ("Abrir carpeta", self.open_folder, "normal")):
            button = Button(footer, text, command, style, 11, padx=6)
            button.pack(side="left", padx=(0, t.px(4)))
            self.edit_buttons.append(button)
        self.actions_text = tk.Text(right, height=3, font=t.mono(11), bg=t.BG, fg=t.TEXT, undo=True,
                                    insertbackground=t.GOLD, relief="flat", highlightthickness=1,
                                    highlightbackground=t.BORDER, highlightcolor=t.GOLD, padx=t.px(6))
        self.actions_text.pack(fill="both", expand=True, padx=t.px(8))
        self.actions_text.bind("<KeyRelease>", lambda _e: self._count_lines())

    def _build_settings(self, page):
        self._title(page, "Configuración")
        body = tk.Frame(page, bg=t.BG)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=1, uniform="settings")
        body.grid_columnconfigure(1, weight=1, uniform="settings")
        body.grid_rowconfigure(0, weight=1)
        left, right = card(body), card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, t.px(6)))
        right.grid(row=0, column=1, sticky="nsew")
        cfg = self.config.data

        def section(parent, text):
            label(parent, text, 11, "bold", t.GOLD).pack(anchor="w", padx=t.px(10), pady=(t.px(8), t.px(3)))

        section(left, "DETECCIÓN")
        label(left, "Sensibilidad de spawn", 11).pack(anchor="w", padx=t.px(10))
        Slider(
            left, 0, 95, cfg["sensibilidad"], " %",
            lambda v: self.set_option("sensibilidad", v),
            step=1, width=145, text_width=24,
            formatter=lambda v: "0 % (Cualquier spawn)" if v <= 0 else f"{v:g} %",
        ).pack(anchor="w", padx=t.px(8))
        for text, key, low, high, step, suffix in (
                ("Precisión de contadores", "umbral_contador", 70, 98, 1, " %"),
                ("Espera tras Retry", "espera_carga", 0, 30, 0.5, " s")):
            label(left, text, 11).pack(anchor="w", padx=t.px(10))
            Slider(left, low, high, cfg[key], suffix, lambda v, k=key: self.set_option(k, v),
                   step=step, width=180).pack(anchor="w", padx=t.px(8))
        label(left, "Umbral de victoria / derrota", 11).pack(anchor="w", padx=t.px(10))
        Slider(left, 50, 99, round(cfg["mission_result"]["threshold"] * 100), " %", self.set_result_threshold,
               width=180).pack(anchor="w", padx=t.px(8))
        section(left, "COMPORTAMIENTO")
        self.option_vars = {}
        for text, key in (("Contar recompensas mientras corre", "auto_contadores"),
                          ("Minimizar al iniciar desde un botón", "minimize_on_start")):
            variable = tk.BooleanVar(value=cfg[key])
            self.option_vars[key] = variable
            checkbox(left, text, variable, lambda k=key: self.set_option(k, self.option_vars[k].get())).pack(
                fill="x", padx=t.px(8))
        section(left, "DIAGNÓSTICO")
        self.test_controls_button = Button(left, "Test Controles / Cámara", self.test_controls, size=11)
        self.test_controls_button.pack(anchor="w", padx=t.px(10), pady=(0, t.px(6)))

        section(right, "ATAJOS GLOBALES")
        grid = tk.Frame(right, bg=t.CARD)
        grid.pack(fill="x", padx=t.px(10))
        grid.grid_columnconfigure(0, weight=1)
        self.hotkey_boxes = {}
        for row, (action, text) in enumerate(HOTKEY_LABELS):
            label(grid, text, 11).grid(row=row, column=0, sticky="w")
            box = ttk.Combobox(grid, state="readonly", values=HOTKEY_CHOICES, width=12, font=t.font(11))
            box.set(cfg["hotkeys"][action])
            box.grid(row=row, column=1, pady=t.px(1))
            box.bind("<<ComboboxSelected>>", lambda _e, a=action: self.set_hotkey(a, self.hotkey_boxes[a].get()))
            self.hotkey_boxes[action] = box
        section(right, "COMUNIDAD")
        label(right, "Enlace de invitación de Discord", 11).pack(anchor="w", padx=t.px(10))
        row = tk.Frame(right, bg=t.CARD)
        row.pack(fill="x", padx=t.px(10))
        self.discord_var = tk.StringVar(value=cfg["discord_url"])
        self.discord_entry = tk.Entry(row, textvariable=self.discord_var, font=t.font(11), bg=t.BG, fg=t.TEXT,
                                      insertbackground=t.GOLD, relief="flat", highlightthickness=1,
                                      highlightbackground=t.BORDER, highlightcolor=t.GOLD)
        self.discord_entry.pack(side="left", fill="x", expand=True, ipady=t.px(2))
        Button(row, "Guardar", self.save_discord, size=10, pady=2).pack(side="left", padx=(t.px(4), 0))
        section(right, "LICENCIA")
        row = tk.Frame(right, bg=t.CARD)
        row.pack(fill="x", padx=t.px(10))
        Button(row, "Cambiar key", self.change_key, size=11).pack(side="left", padx=(0, t.px(4)))
        Button(row, "Copiar HWID", self.copy_hwid, size=11).pack(side="left")

    # ================= navegación y ajustes =================
    def status(self, text, color=t.MUTED):
        self.status_label.config(text=text, fg=color)
        self._activity_append(text)

    def _activity_append(self, text):
        box = getattr(self, "activity_box", None)
        if box is None:
            return
        entry = f"{time.strftime('%H:%M:%S')} {str(text)}"[:220]
        box.insert("end", entry)
        while box.size() > 100:
            box.delete(0)
        box.see("end")

    def show_page(self, name):
        for page in self.pages.values():
            page.pack_forget()
        self.pages[name].pack(fill="both", expand=True)
        self.page = name
        for key, button in self.nav.items():
            button.background = t.CARD_ALT if key == name else t.SIDEBAR
            button.config(bg=button.background, fg=t.GOLD_LIGHT if key == name else t.TEXT)

    def set_option(self, key, value):
        with self.config.lock:
            self.config.data[key] = int(value) if key in ("sensibilidad", "umbral_contador") else value
        self.config.save()
        self.status("Ajuste guardado." + (" Se aplica en el próximo inicio del macro." if self.engine.busy else ""))

    def set_result_threshold(self, value):
        with self.config.lock:
            self.config.data["mission_result"]["threshold"] = value / 100.0
        self.config.save()
        self.status("Umbral de resultado guardado.")

    def set_mode(self, value):
        if self.engine.busy:
            self.mode_box.current(0 if self.config.data["modo_multi"] else 1)
            self.status("Detené el macro antes de cambiar de modo.", t.AMBER)
            return
        self.mode_box.set(value)
        self.set_option("modo_multi", value == MODE_MULTI)

    def set_hotkey(self, action, combo):
        current = self.config.data["hotkeys"]
        if self.engine.busy or combo in (v for a, v in current.items() if a != action):
            self.hotkey_boxes[action].set(current[action])
            self.status("Detené el macro antes de cambiar atajos." if self.engine.busy
                        else f"'{combo}' ya está asignado a otra acción.", t.AMBER)
            return
        with self.config.lock:
            current[action] = combo
        self.config.save()
        self.hotkey_boxes[action].set(combo)
        self.apply_hotkeys()

    def apply_hotkeys(self):
        keys = self.config.data["hotkeys"]
        show = {a: k.upper() for a, k in keys.items()}
        failed = self.hotkeys.register(dict(keys))
        self.hint.config(text=f"{show['record']} Grabar · {show['start']} Iniciar\n"
                              f"{show['pause']} Pausar · {show['stop']} Detener\n"
                              f"{show['window']}: ocultar")
        if failed:
            self.status(f"No se pudieron registrar: {', '.join(failed)}. Probá abrir como administrador.", t.RED)
        return failed

    # ================= acciones =================
    def action(self, name, from_ui=False):
        if name == "window":
            self.toggle_window()
            return
        if self.license_window:
            return
        if name == "stop":
            self.engine.stop()
        elif name == "pause":
            self.engine.toggle_pause()
        elif name == "capture":
            self.capture("zone")
        elif name in ("start", "record"):
            if self.capturing:
                return
            if not self.engine.busy:
                self.commit_editor()
            started = self.engine.start() if name == "start" else self.engine.record()
            if started:
                if from_ui:
                    self._give_focus_to_game()
        self.render()

    def _give_focus_to_game(self):
        """Un botón deja TitanSlayer en primer plano; el macro tiene que escribir en Roblox."""
        if self.config.data["minimize_on_start"] and self.root.state() == "normal":
            self.root.iconify()
        self.engine.inputs.backend.focus_window("Roblox")

    def test_route(self):
        self.commit_editor()
        if self.engine.test_route():
            self._give_focus_to_game()
        self.render()

    def test_controls(self):
        if self.engine.test_controls():
            self._give_focus_to_game()
        self.render()

    def toggle_window(self):
        if self.license_window:
            return
        if self.root.state() in ("withdrawn", "iconic"):
            self.root.deiconify()
            self.root.lift()
        else:
            self.root.withdraw()

    def reset_stats(self):
        if self._reset_job is None:
            self.reset_button.config(text="¿Confirmar?")
            self._reset_job = self.root.after(3000, self._cancel_reset)
            return
        self._cancel_reset()
        self.stats.reset()
        self.status("Estadísticas y gráfico reiniciados.", t.GREEN)
        self.render()

    def _cancel_reset(self):
        if self._reset_job is not None:
            self.root.after_cancel(self._reset_job)
            self._reset_job = None
        self.reset_button.config(text="Reiniciar")

    def check_updates(self):
        self.update_button.enable(False)
        self.status("Buscando actualizaciones…")
        threading.Thread(target=lambda: self.ui_queue.put(
            ("update", services.check_updates(key_validator.API_BASE_URL))), daemon=True).start()

    def open_discord(self):
        url = self.config.data["discord_url"]
        if services.valid_discord_url(url):
            services.open_url(url)
            self.status("Abriendo Discord en el navegador…")
        else:
            self.show_page("settings")
            self.discord_entry.focus_set()
            self.status("Todavía no hay un enlace de Discord: pegalo en Configuración y guardalo.", t.AMBER)

    def save_discord(self):
        url = self.discord_var.get().strip()
        if url and not services.valid_discord_url(url):
            self.status("El enlace debe ser https://discord.gg/… o https://discord.com/…", t.RED)
            return
        self.set_option("discord_url", url)

    def copy_hwid(self):
        self.status("Leyendo HWID…")

        def work():
            try:
                self.ui_queue.put(("hwid", self.manager.hwid))
            except Exception as exc:
                LOG.exception("Error leyendo HWID")
                self.ui_queue.put(("hwid_error", str(exc)))

        threading.Thread(target=work, daemon=True).start()

    # ================= spawns =================
    def refresh_spawns(self):
        cfg = self.config.snapshot()
        names = [m["name"] for m in cfg["macros"]]
        self.spawn_box.config(values=names)
        self.spawn_list.delete(0, "end")
        for macro in cfg["macros"]:
            self.spawn_list.insert("end", f"{'●' if macro['actions'].strip() else '○'} {macro['name']}")
        selected = cfg["selected"] if cfg["selected"] in names else (names[0] if names else "")
        with self.config.lock:
            self.config.data["selected"] = selected
        self.spawn_box.set(selected or "Sin spawns")
        if selected:
            index = names.index(selected)
            self.spawn_list.selection_set(index)
            self.spawn_list.see(index)
        self.load_editor()

    def load_editor(self):
        macro = self.engine.selected_macro()
        self._editor_name = macro["name"] if macro else ""
        self.name_var.set(self._editor_name)
        self.actions_text.config(state="normal")
        self.actions_text.delete("1.0", "end")
        self._preview = None
        path = ""
        if macro:
            self.actions_text.insert("1.0", macro["actions"])
            path = self.engine.image_path(macro)
        image = vision.leer_imagen_color(path) if path else None
        if image is not None:
            self._preview = photo(self.root, image, t.px(190), t.px(108))
        self.preview_label.config(image=self._preview or "", text="" if self._preview else "Sin imagen")
        self.image_label.config(text=os.path.basename(path) if path else "Elegí o capturá una imagen de referencia")
        self.actions_text.edit_reset()
        self._count_lines()
        if self.engine.busy:
            self.actions_text.config(state="disabled")

    def _count_lines(self):
        commands, errors = script.parse(self.actions_text.get("1.0", "end"), self.engine.reserved_keys())
        self.lines_label.config(text=errors[0] if errors else f"{len(commands)} acciones",
                                fg=t.RED if errors else t.MUTED)

    def commit_editor(self):
        """Pasa el editor a la configuración (no se pierde nada al cambiar de punto o cerrar)."""
        old = self._editor_name
        if not old or self.engine.busy:
            return
        new = self.name_var.get().strip() or old
        with self.config.lock:
            macros = self.config.data["macros"]
            if new.lower() != old.lower() and any(m["name"].lower() == new.lower() for m in macros):
                self.status(f"Ya existe un punto llamado '{new}'.", t.AMBER)
                new = old
            for macro in macros:
                if macro["name"] == old:
                    path = self.engine.image_path(macro)
                    if path and not macro["image"]:
                        macro["image"] = os.path.basename(path)
                    macro["name"] = new
                    macro["actions"] = self.actions_text.get("1.0", "end").strip()
                    if self.config.data["selected"] == old:
                        self.config.data["selected"] = new
        self._editor_name = new
        self.name_var.set(new)
        self.config.save()

    def select_spawn(self, name):
        if self.engine.busy:
            self.spawn_box.set(self.config.data["selected"])
            return
        self.commit_editor()
        with self.config.lock:
            self.config.data["selected"] = name
        self.config.save()
        self.refresh_spawns()

    def _list_selected(self, _event=None):
        selection = self.spawn_list.curselection()
        if not selection:
            return
        with self.config.lock:
            name = self.config.data["macros"][selection[0]]["name"]
        if name != self._editor_name:
            self.select_spawn(name)

    def _editable(self):
        if self.engine.busy:
            self.status("Detené el macro antes de editar los puntos.", t.AMBER)
            return False
        return True

    def new_spawn(self):
        if not self._editable():
            return
        self.commit_editor()
        with self.config.lock:
            names = {m["name"].lower() for m in self.config.data["macros"]}
            number = 1
            while f"punto_{number:02d}" in names:
                number += 1
            name = f"punto_{number:02d}"
            self.config.data["macros"].append({"name": name, "image": "", "actions": ""})
            self.config.data["selected"] = name
        self.config.save()
        self.refresh_spawns()

    def delete_spawn(self):
        macro = self.engine.selected_macro()
        if not macro or not self._editable():
            return
        if not messagebox.askyesno("Quitar punto", f"¿Quitar '{macro['name']}' y su ruta?\n"
                                   "La imagen se borra de la carpeta spawns.", parent=self.root):
            return
        path = self.engine.image_path(macro)
        with self.config.lock:
            self.config.data["macros"] = [m for m in self.config.data["macros"] if m["name"] != macro["name"]]
            self.config.data["selected"] = ""
        self._editor_name = ""
        # Si la imagen quedara en la carpeta, el punto volvería a aparecer en el próximo arranque.
        in_folder = path and os.path.dirname(os.path.abspath(path)) == os.path.abspath(self.engine.folder("spawns"))
        if in_folder and not any(self.engine.image_path(m) == path for m in self.config.data["macros"]):
            try:
                os.remove(path)
            except OSError as exc:
                self.status(f"No se pudo borrar la imagen: {exc}", t.RED)
        self.config.save()
        self.refresh_spawns()

    def add_images(self):
        if not self._editable():
            return
        paths = filedialog.askopenfilenames(title="Imágenes de spawn", filetypes=IMAGE_TYPES, parent=self.root)
        self.commit_editor()
        added = 0
        for path in paths:
            try:
                self.engine.import_image(path)
                added += 1
            except OSError as exc:
                self.status(f"No se pudo copiar {os.path.basename(path)}: {exc}", t.RED)
        if added:
            self.engine.sync_spawns()
            self.refresh_spawns()
            self.status(f"{added} imagen(es) agregada(s).", t.GREEN)

    def _assign_image(self, filename):
        with self.config.lock:
            for macro in self.config.data["macros"]:
                if macro["name"] == self._editor_name:
                    macro["image"] = filename
        self.config.save()
        self.load_editor()

    def choose_image(self):
        if not self._editor_name or not self._editable():
            return
        path = filedialog.askopenfilename(title="Imagen de referencia", filetypes=IMAGE_TYPES, parent=self.root)
        if path:
            self.commit_editor()
            try:
                self._assign_image(self.engine.import_image(path))
            except OSError as exc:
                self.status(f"No se pudo copiar la imagen: {exc}", t.RED)

    def save_editor(self):
        if self._editor_name and self._editable():
            self.commit_editor()
            self.refresh_spawns()
            self.status("Punto guardado.", t.GREEN)

    def clear_route(self):
        if self._editor_name and self._editable():
            self.actions_text.delete("1.0", "end")
            self.commit_editor()
            self.refresh_spawns()
            self.status("Ruta vaciada.")

    def open_folder(self):
        folder = self.engine.folder("")
        if sys.platform == "win32":
            os.startfile(folder)
        else:
            self.status(f"Carpeta de datos: {folder}")

    # ---------- captura de plantillas ----------
    def capture(self, purpose):
        if self.capturing or not self._editable():
            return
        if purpose == "spawn" and not self._editor_name:
            self.status("Primero creá o elegí un punto.", t.AMBER)
            return
        self.commit_editor()
        self.capturing = True
        self.root.withdraw()
        self.root.after(350, lambda: self._grab(purpose))

    def _grab(self, purpose):
        try:
            with self.engine.capture_factory() as screen:
                self.engine.exclusions = ()
                image, origin = screen.grab(), (screen.left, screen.top)
        except Exception as exc:   # mss lanza distintos errores según la plataforma
            LOG.exception("Captura")
            self._end_capture(f"No se pudo capturar la pantalla: {exc}")
            return
        if purpose == "spawn":
            filename = f"{''.join(c if c.isalnum() or c in ' _-' else '_' for c in self._editor_name)}.png"
            try:
                self.engine.save_image(image, "spawns", filename)
            except OSError as exc:
                self._end_capture(f"No se pudo guardar: {exc}")
                return
            self._assign_image(filename)
            self._end_capture(f"Imagen de spawn capturada: {filename}")
        else:
            self._select_area(image, origin)

    def _end_capture(self, message):
        self.capturing = False
        self.root.deiconify()
        self.status(message)

    def _select_area(self, image, origin):
        height, width = image.shape[:2]
        window = tk.Toplevel(self.root)
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        window.geometry(f"{width}x{height}+{origin[0]}+{origin[1]}")
        canvas = tk.Canvas(window, width=width, height=height, highlightthickness=0, cursor="crosshair")
        canvas.pack()
        canvas.image = photo(window, image, width, height)
        canvas.create_image(0, 0, image=canvas.image, anchor="nw")
        canvas.create_rectangle(0, 0, width, t.px(34), fill="#000000", outline="")
        canvas.create_text(width // 2, t.px(17), fill=t.TEXT, font=t.font(13, "bold"),
                           text="Arrastrá para marcar el aviso o botón  ·  Esc = cancelar")
        start = [0, 0, None]

        def press(event):
            start[0], start[1] = event.x, event.y
            if start[2]:
                canvas.delete(start[2])
            start[2] = canvas.create_rectangle(event.x, event.y, event.x, event.y, outline=t.GOLD, width=2)

        def drag(event):
            if start[2]:
                canvas.coords(start[2], start[0], start[1], event.x, event.y)

        def release(event):
            x0, x1 = sorted((start[0], event.x))
            y0, y1 = sorted((start[1], event.y))
            crop = image[max(0, y0):min(height, y1), max(0, x0):min(width, x1)]
            if min(crop.shape[:2]) >= 8:
                window.destroy()
                self._choose_category(crop.copy())

        def cancel(_event=None):
            window.destroy()
            self._end_capture("Captura cancelada.")

        canvas.bind("<ButtonPress-1>", press)
        canvas.bind("<B1-Motion>", drag)
        canvas.bind("<ButtonRelease-1>", release)
        window.bind("<Escape>", cancel)
        window.focus_force()

    def _choose_category(self, crop):
        self.root.deiconify()
        dialog = tk.Toplevel(self.root)
        dialog.title("Guardar plantilla")
        dialog.configure(bg=t.CARD)
        dialog.resizable(False, False)
        label(dialog, "¿Qué es este recorte?", 13, "bold", t.GOLD).pack(padx=t.px(16), pady=t.px(8))
        picture = photo(dialog, crop, min(t.px(280), crop.shape[1] * 3), min(t.px(90), crop.shape[0] * 3))
        preview = tk.Label(dialog, image=picture, bg=t.BG)
        preview.image = picture
        preview.pack(pady=(0, t.px(8)))

        def done(message):
            dialog.destroy()
            self._end_capture(message)

        def save(key):
            folder, prefix = ("spawns", "retry") if key == "retry" else ("contadores", vision.CONT_PREFIJOS[key])
            number = 1
            while os.path.exists(os.path.join(self.engine.folder(folder), f"{prefix}_{number:02d}.png")):
                number += 1
            filename = "retry.png" if key == "retry" else f"{prefix}_{number:02d}.png"
            try:
                self.engine.save_image(crop, folder, filename)
                done(f"Plantilla guardada: {folder}/{filename}")
            except OSError as exc:
                done(f"No se pudo guardar: {exc}")

        choices = [(key, name) for key, name in vision.CONT_NOMBRES.items() if key != "games"]
        for key, name in choices + [("retry", "Botón Retry")]:
            Button(dialog, name, lambda k=key: save(k), size=11, pady=2).pack(fill="x", padx=t.px(16), pady=1)
        Button(dialog, "Cancelar", lambda: done("Captura cancelada."), "ghost", 11).pack(pady=t.px(8))
        dialog.protocol("WM_DELETE_WINDOW", lambda: done("Captura cancelada."))
        dialog.grab_set()

    # ================= licencia =================
    def require_license(self, message="Tu licencia venció. Ingresá una key para continuar."):
        if self.license_window:
            return
        self._license_gen += 1
        self.revalidating = False
        self.hotkeys.clear()
        self.engine.stop()
        self.commit_editor()
        for child in self.root.winfo_children():
            if isinstance(child, tk.Toplevel) and child is not self.banner:
                child.destroy()
        self.capturing = False
        self.root.withdraw()
        self.license_window = LicenseWindow(self.root, self.manager, self._unlock, self.close, message)

    def _unlock(self):
        self._license_gen += 1
        self.revalidating = False
        self._last_revalidation = 0
        self.license_window = None
        failed = self.apply_hotkeys()
        self.root.deiconify()
        if not failed:
            self.status("Licencia verificada.", t.GREEN)
        self.render()

    def change_key(self):
        if self._editable():
            self.require_license("Ingresá la nueva key.")

    def _check_license(self):
        if self.license_window:
            return
        remaining = self.manager.remaining()
        if remaining <= 0:
            self.manager.clear()
            self.require_license()
            return
        self.license_title.config(text="● Licencia Activa", fg=t.GREEN if remaining > 3600 else t.AMBER)
        self.license_detail.config(text=f"Vence en {key_validator.format_remaining(remaining)}")
        # Cada 10 minutos: detecta keys anuladas en el servidor y registra la hora vista.
        self._last_revalidation += 1
        if self._last_revalidation >= 600 and not self.revalidating:
            self._last_revalidation = 0
            self.revalidate()

    def revalidate(self):
        self.revalidating = True
        gen = self._license_gen

        def work():
            try:
                self.manager.touch()
                self.ui_queue.put(("license", (gen, self.manager.refresh())))
            except Exception:
                LOG.exception("Revalidación")
                self.ui_queue.put(("license", (gen, ("error", "No se pudo revalidar."))))
        threading.Thread(target=work, daemon=True).start()

    # ================= bucles =================
    def _poll(self):
        try:
            self._drain()
        finally:
            self._schedule("events", 50, self._poll)

    def _drain(self):
        while True:
            try:
                kind, data = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "hotkey":
                self.action(data)
            elif kind == "update":
                self.update_button.enable(True)
                message, url = data
                self.status(message, t.GOLD)
                if url and messagebox.askyesno("Actualización", f"{message}\n¿Abrir la descarga?", parent=self.root):
                    services.open_url(url)
            elif kind == "hwid":
                self.root.clipboard_clear()
                self.root.clipboard_append(data)
                self.status("HWID copiado al portapapeles.", t.GREEN)
            elif kind == "hwid_error":
                self.status(f"No se pudo leer el HWID: {data}", t.RED)
            elif kind == "license":
                gen, result = data
                if gen != self._license_gen or self.license_window is not None:
                    continue
                self.revalidating = False
                if result[0] != "valid":
                    self.require_license(result[1])
        while True:
            try:
                kind, data = self.engine.events.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self.status(data)
            elif kind == "license_required":
                self.require_license()
            elif kind == "select" and data != self._editor_name:
                self.commit_editor()   # no hace nada mientras se graba
                with self.config.lock:
                    self.config.data["selected"] = data
                self.refresh_spawns()
            elif kind == "route_saved":
                self.refresh_spawns()

    def _tick(self):
        try:
            self._ticks += 1
            if self._ticks % 5 == 1:
                self._check_license()
            self._update_exclusions()
            self.render()
        finally:
            self._schedule("tick", 200, self._tick)

    def _update_exclusions(self):
        rectangles = []
        for window in (self.root, self.banner):
            if window is not self.root and window.hidden_from_capture:
                continue
            if window.winfo_viewable():
                x, y = window.winfo_rootx(), window.winfo_rooty()
                rectangles.append((x, y, x + window.winfo_width(), y + window.winfo_height()))
        self.engine.exclusions = tuple(rectangles)

    def render(self):
        snapshot = self.stats.snapshot()
        state, paused = self.engine.state, self.engine.paused
        text, color = ("En pausa", t.AMBER) if paused else STATES[state]
        session = self.engine.session
        is_diag = bool(session and session.kind == "diag")
        if state == PREP:
            text = f"{'Test' if is_diag else 'Grabación'} en {self.engine.countdown}…"
        if session and session.loading.is_set() and state in ACTIVE + (PREP, RECORDING) and not paused:
            text, color = "Cargando mapa", t.GOLD
        keys = self.config.data["hotkeys"]
        detail = self.engine.spawn_name.strip("¿?") if state != IDLE else ""
        if state in (PREP, RECORDING) and detail and not is_diag and self.engine.match > 0:
            detail = f"{detail} · {self.engine.match:.1f}%"
        if state == "scan" and not paused:
            score = self.engine.match
            if self.engine.spawn_ambiguous and detail:
                detail = f"[Ambiguo: {detail}] · {score:.1f}%"
                text, color = "Spawn ambiguo", t.AMBER
            elif self.engine.spawn_found and detail:
                detail = f"[Spawn detectado: {detail}] · {score:.1f}%"
                text, color = "Spawn detectado", t.GREEN
            elif detail:
                detail = f"[Buscando ruta: {detail}] · {score:.1f}%"
                text, color = "Buscando ruta...", t.GOLD
            else:
                detail = "Buscando spawn..."
                text, color = "Buscando spawn...", t.GOLD
        self.state_label.config(text=f"● {text}", fg=color)
        self.detail_label.config(text=detail or f"{keys['start'].upper()} inicia el macro")
        self.controls["record"].config(text=f"Grabar ({keys['record'].upper()})")
        self.controls["start"].config(text=f"{'Reanudar' if paused else 'Iniciar'} ({keys['start'].upper()})")
        self.controls["pause"].config(text=f"{'Reanudar' if paused else 'Pausar'} ({keys['pause'].upper()})")
        self.controls["stop"].config(text=f"Detener ({keys['stop'].upper()})")
        self.controls["record"].enable(state == IDLE)
        self.controls["start"].enable(state == IDLE or paused)
        self.controls["pause"].enable(state in ACTIVE)
        self.controls["stop"].enable(state != IDLE)
        for button in self.edit_buttons[:4]:
            button.enable(state == IDLE)
        if hasattr(self, "test_controls_button"):
            self.test_controls_button.enable(state == IDLE)
        editor_state = "normal" if state == IDLE else "disabled"
        if str(self.name_entry["state"]) != editor_state:
            self.name_entry.config(state=editor_state)
        if str(self.actions_text["state"]) != editor_state:
            self.actions_text.config(state=editor_state)
        self.progress.delete("all")
        if state != IDLE:
            fraction = self.engine.match / 100 if state == "scan" else 1.0
            self.progress.create_rectangle(0, 0, self.progress.winfo_width() * fraction, t.px(3),
                                           fill=color, outline="")
        rate = snapshot["win_rate"]
        self.rate_value.config(text="—" if rate is None else f"{rate:.0f} %")
        self.rate_detail.config(text=f"G {snapshot['wins']} / P {snapshot['losses']}")
        per_hour = snapshot["games_per_hour"]
        self.games_value.config(text=str(snapshot["counters"].get("games", 0)))
        self.games_detail.config(text=f"{'—' if per_hour is None else f'{per_hour:.1f}'} por hora · "
                                      f"{snapshot['session_games']} en la sesión")
        self.time_value.config(text=hhmmss(snapshot["session_seconds"]))
        self.time_detail.config(text=f"Partida actual: {mmss(snapshot['run_seconds'])}")
        for key, widget in self.reward_values.items():
            widget.config(text=str(snapshot["counters"].get(key, 0)))
        middle = median(snapshot["runs"])
        self.median_label.config(text="Median: —" if middle is None else f"Median: {mmss(middle)}")
        self.chart.set_data(snapshot["runs"])
        result_notice, action_notice = self.engine.notices()
        retry_color = ("#45D483" if "RETRY LOCALIZADO" in action_notice.upper()
                       else "#FF526D" if "DETECTANDO RETRY" in action_notice.upper() else None)
        self.banner.refresh(banner_text({
            "state": state, "paused": paused, "spawn": self.engine.spawn_name, "match": self.engine.match,
            "found": self.engine.spawn_found, "ambiguous": self.engine.spawn_ambiguous,
            "loading": bool(session and session.loading.is_set() and state in ACTIVE + (PREP, RECORDING)),
            "result": result_notice, "action": action_notice,
            "elapsed": time.monotonic() - session.started if session else 0,
            "countdown_text": f"{'test' if is_diag else 'grabación'} en {self.engine.countdown}…",
            "stop_key": keys["stop"], "pause_key": keys["pause"]}), retry_color)

    def close(self):
        for job in self._jobs.values():
            self.root.after_cancel(job)
        try:
            self.commit_editor()
            self.hotkeys.clear()
            self.engine.shutdown()
            self.config.save()
        finally:
            self.root.destroy()
