# -*- coding: utf-8 -*-
"""Launcher explícito para TitanSlayer Owner SIN clave (versión propietaria).
No requiere verificación online de TitanFlow.
"""
import ctypes
import logging
import os
import sys
import threading
import tkinter as tk
from logging.handlers import RotatingFileHandler
from tkinter import messagebox

from titanslayer import paths
from titanslayer.config import Config
from titanslayer.engine import Engine
from titanslayer.inputs import InputController, create_backend
from titanslayer.stats import Stats
from titanslayer.ui import theme
from titanslayer.ui.owner_app import OwnerApp, OwnerManager

LOG = logging.getLogger("TitanSlayer")


def setup_logging(folder):
    handler = RotatingFileHandler(os.path.join(folder, "titanslayer.log"), maxBytes=500_000,
                                  backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)


def single_instance():
    """Dos copias abiertas duplicarían atajos y contadores."""
    if sys.platform != "win32":
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    single_instance.handle = kernel32.CreateMutexW(None, False, "TitanSlayer.Owner.NoKey.SingleInstance")
    return ctypes.get_last_error() != 183


def build(root):
    """Arma la aplicación sin barrera de licencia (Owner)."""
    folder = paths.prepare_data_dir()
    setup_logging(folder)
    theme.init(root)
    icon = paths.resource_path(os.path.join("assets", "titanslayer.ico"))
    if sys.platform == "win32" and os.path.isfile(icon):
        root.iconbitmap(default=icon)
    config = Config(os.path.join(folder, "config.json"))
    stats = Stats(config)
    manager = OwnerManager()
    inputs = InputController(create_backend())
    # authorized siempre True: no hay barrera de clave en esta versión.
    engine = Engine(config, stats, inputs, folder, authorized=lambda: True)
    root.withdraw()
    app = OwnerApp(root, config, stats, engine, manager)
    app._license_required = False
    app.apply_hotkeys()
    root.deiconify()
    threading.Thread(target=initial_scan, args=(engine,), daemon=True).start()
    return {"app": app}


def initial_scan(engine):
    try:
        engine.detect_current()
    except Exception:
        LOG.exception("No se pudo detectar el spawn inicial")


def main():
    theme.enable_dpi_awareness()
    root = tk.Tk()
    if not single_instance():
        root.withdraw()
        messagebox.showinfo("TitanSlayer Owner", "TitanSlayer Owner ya está abierto.")
        return
    root.report_callback_exception = lambda *error: LOG.error("Error de interfaz", exc_info=error)
    try:
        build(root)
        root.mainloop()
    except Exception as exc:
        LOG.exception("Error al iniciar")
        messagebox.showerror("TitanSlayer Owner", f"Error al iniciar:\n{exc}")


if __name__ == "__main__":
    main()
