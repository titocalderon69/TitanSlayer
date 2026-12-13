# -*- coding: utf-8 -*-
"""Rutas de recursos empaquetados (solo lectura) y de datos del usuario (escritura)."""
import os
import shutil
import sys

FROZEN = bool(getattr(sys, "frozen", False))
SOURCE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FOLDERS = ("spawns", "spawns_eliminados", "contadores", "indicadores")


def resource_path(relative=""):
    """Ruta a un recurso incluido en el .exe (sys._MEIPASS) o en la carpeta del código."""
    return os.path.join(getattr(sys, "_MEIPASS", SOURCE_ROOT), relative)


def data_dir():
    """Carpeta escribible y estable: no cambia aunque el usuario mueva el .exe."""
    override = os.environ.get("TITANSLAYER_DATA")
    if override:
        return override
    if not FROZEN:
        return SOURCE_ROOT
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(root, "TitanSlayer")


def prepare_data_dir(target=None):
    """Primera ejecución: copia config e imágenes. Prioriza las que estén junto al .exe
    (instalación anterior) sobre las que vienen empaquetadas."""
    target = target or data_dir()
    os.makedirs(target, exist_ok=True)
    sources = [resource_path()]
    if FROZEN:
        sources.insert(0, os.path.dirname(os.path.abspath(sys.executable)))
    for name in DATA_FOLDERS + ("config.json",):
        destination = os.path.join(target, name)
        if os.path.exists(destination):
            if name in ("indicadores", "contadores") and os.path.isdir(destination):
                for source_root in sources:
                    source = os.path.join(source_root, name)
                    if os.path.isdir(source):
                        for entry in os.listdir(source):
                            src_file = os.path.join(source, entry)
                            dst_file = os.path.join(destination, entry)
                            if os.path.isfile(src_file) and not os.path.exists(dst_file):
                                shutil.copy2(src_file, dst_file)
                        break
            continue
        for source_root in sources:
            source = os.path.join(source_root, name)
            if os.path.isdir(source):
                shutil.copytree(source, destination)
                break
            if os.path.isfile(source):
                shutil.copy2(source, destination)
                break
    for name in DATA_FOLDERS:
        os.makedirs(os.path.join(target, name), exist_ok=True)
    return target
