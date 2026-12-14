# -*- coding: utf-8 -*-
"""Máquina de estados del macro.

Cada arranque crea una `Session` con sus propios eventos: un hilo viejo que todavía
esté terminando nunca puede cambiar el estado ni apretar teclas de la sesión nueva.
"""
import logging
import os
import queue
import shutil
import threading
import time

import cv2

from . import recording, script, vision
from .capture import ScreenCapture
from .inputs import normalize_key

LOG = logging.getLogger("TitanSlayer")

IDLE, PREP, RECORDING, SEARCHING, RUNNING, RETRY = "idle", "prep", "rec", "scan", "run", "retry"
ACTIVE = (SEARCHING, RUNNING, RETRY)


class Session:
    def __init__(self, kind):
        self.kind = kind
        self.stop = threading.Event()
        self.pause = threading.Event()
        self.loading = threading.Event()
        self.threads = []
        self.started = time.monotonic()


class LoadingDetector:
    """Exige 2 lecturas positivas para encender y 3 negativas para apagar."""

    def __init__(self, template):
        self.template, self.hits, self.misses, self.active = template, 0, 0, False

    def update(self, frame):
        found, _ = vision.detectar_carga_mapa(frame, self.template)
        self.hits, self.misses = (self.hits + 1, 0) if found else (0, self.misses + 1)
        if self.hits >= 2:
            self.active = True
        elif self.misses >= 3:
            self.active = False
        return self.active


class Engine:
    def __init__(self, config, stats, inputs, data_dir, capture_factory=None, authorized=lambda: True):
        self.config, self.stats, self.inputs, self.data_dir = config, stats, inputs, data_dir
        self.authorized = authorized
        self.exclusions = ()
        self.capture_factory = capture_factory or (lambda: ScreenCapture(lambda: self.exclusions))
        self.events = queue.Queue()
        self.lock = threading.RLock()
        self.state, self.session = IDLE, None
        self.spawn_name, self.match, self.countdown = "", 0.0, 0
        self.spawn_found = False
        self.spawn_ambiguous = False
        self._notice = ("", 0.0)         # acción en curso (Retry, resultado…) para el banner
        self._result_notice = ("", 0.0)  # VICTORIA / DERROTA detectada
        self.tracker = vision.MissionResultTracker(config.data["mission_result"]["confirm_frames"])

    # ---------- utilidades ----------
    def folder(self, name):
        return os.path.join(self.data_dir, name)

    def emit(self, kind, payload=None):
        self.events.put((kind, payload))

    def log(self, message):
        LOG.info(message)
        self.emit("log", message)

    def notify(self, text, seconds=3.0):
        self._notice = (text, time.monotonic() + seconds)

    def notify_result(self, text, seconds=12.0):
        self._result_notice = (text, time.monotonic() + seconds)

    def clear_notices(self):
        self._notice = self._result_notice = ("", 0.0)

    def notices(self):
        """(resultado, acción) vigentes; cadenas vacías si vencieron."""
        now = time.monotonic()
        return (self._result_notice[0] if self._result_notice[1] > now else "",
                self._notice[0] if self._notice[1] > now else "")

    @property
    def paused(self):
        return bool(self.session and self.session.pause.is_set())

    @property
    def busy(self):
        return self.state != IDLE

    def _set(self, session, state, name=None, match=None):
        with self.lock:
            if session is not self.session or session.stop.is_set():
                return False
            self.state = state
            if name is not None:
                self.spawn_name = name
            if match is not None:
                self.match = match
            return True

    def wait(self, session, seconds):
        """Espera respetando la pausa (no descuenta tiempo pausado). True = detener."""
        remaining = float(seconds)
        while not session.stop.is_set():
            if session.pause.is_set():
                session.stop.wait(0.05)
                continue
            if remaining <= 0:
                return False
            before = time.monotonic()
            session.stop.wait(min(0.05, remaining))
            remaining -= time.monotonic() - before
        return True

    # ---------- control ----------
    def _open(self, kind, state):
        if self.state != IDLE:
            return None
        if not self.authorized():
            self.emit("license_required")
            return None
        previous = self.session
        if previous and any(t.is_alive() for t in previous.threads):
            self.log("El proceso anterior todavía está terminando; probá de nuevo en un segundo.")
            return None
        self.inputs.release_all()
        self.session = Session(kind)
        self.state, self.spawn_name, self.match = state, "", 0.0
        self.spawn_found = self.spawn_ambiguous = False
        self.clear_notices()
        return self.session

    def _launch(self, session, target, *args):
        def guarded():
            try:
                target(session, *args)
            except Exception as exc:  # un hilo nunca debe morir en silencio
                LOG.exception("Error en %s", target.__name__)
                self.log(f"Error: {exc}")
                # Un fallo en contadores o resultados no detiene el macro.
                if target.__name__ not in ("_result_loop", "_counter_loop"):
                    self._finish(session)
        thread = threading.Thread(target=guarded, daemon=True, name=target.__name__)
        session.threads.append(thread)
        thread.start()

    def _finish(self, session):
        with self.lock:
            if session is not self.session:
                return
            session.stop.set()
            session.pause.clear()
            self.inputs.release_all()
            self.stats.session.pause()
            self.stats.abandon_run()
            self.state, self.match, self.spawn_found = IDLE, 0.0, False
        self.emit("state")

    def stop(self):
        with self.lock:
            session, state = self.session, self.state
            if state == IDLE:
                return False
            if state == RECORDING:
                session.stop.set()   # el hilo de grabación guarda la ruta y cierra
                return True
            self._finish(session)
        self.log("Macro detenido." if state != PREP else "Grabación cancelada.")
        return True

    def toggle_pause(self):
        with self.lock:
            if self.state not in ACTIVE:
                self.log("La pausa solo está disponible mientras corre el macro.")
                return False
            session = self.session
            if session.pause.is_set():
                if not self.authorized():
                    self.emit("license_required")
                    return False
                self.inputs.resume()
                session.pause.clear()
                self.stats.session.start()
                if self.stats.run_open and not self.stats.run_recorded:
                    self.stats.run.start()
                message = "Macro reanudado."
            else:
                session.pause.set()
                self.inputs.suspend()
                self.stats.session.pause()
                self.stats.run.pause()
                message = "Macro en pausa."
        self.log(message)
        return True

    def reserved_keys(self):
        with self.config.lock:
            keys = self.config.data["hotkeys"].values()
            return {normalize_key(part) for key in keys for part in key.split("+") if part != "alt"}

    def selected_macro(self):
        cfg = self.config.snapshot()
        return next((m for m in cfg["macros"] if m["name"] == cfg["selected"]), None)

    def start(self):
        with self.lock:
            if self.paused:
                return self.toggle_pause()
            if self.state != IDLE:
                return False
            cfg = self.config.snapshot()
            reserved = self.reserved_keys()
            if cfg["modo_multi"]:
                if not any(self.image_path(m) for m in cfg["macros"]):
                    self.log("No hay imágenes de spawn. Agregalas en 'Spawns y Macro'.")
                    return False
                if not any(script.parse(m["actions"], reserved)[0] for m in cfg["macros"]):
                    self.log("Ningún spawn tiene ruta todavía. Grabá una con el botón Grabar.")
                    return False
            else:
                macro = self.selected_macro()
                if not macro or not script.parse(macro["actions"], reserved)[0]:
                    self.log("El spawn seleccionado no tiene una ruta válida. Grabala primero.")
                    return False
            session = self._open("macro", SEARCHING if cfg["modo_multi"] else RUNNING)
            if not session:
                return False
            self.tracker = vision.MissionResultTracker(cfg["mission_result"]["confirm_frames"])
            self.stats.session.start()
            self._launch(session, self._macro_loop, cfg)
            self._launch(session, self._result_loop, cfg)
            if cfg["auto_contadores"]:
                self._launch(session, self._counter_loop, cfg["umbral_contador"] / 100.0)
        self.log("Macro iniciado.")
        return True

    def test_route(self):
        macro = self.selected_macro()
        if not macro:
            self.log("Seleccioná un spawn para probar su ruta.")
            return False
        commands, errors = script.parse(macro["actions"], self.reserved_keys())
        for error in errors:
            self.log(error)
        if not commands:
            self.log(f"'{macro['name']}' no tiene acciones para probar.")
            return False
        with self.lock:
            session = self._open("test", RUNNING)
            if not session:
                return False
            self.spawn_name, self.match = macro["name"], 100.0
            self._launch(session, self._test_loop, commands)
        return True

    def test_controls(self):
        with self.lock:
            session = self._open("diag", PREP)
            if not session:
                return False
            self.spawn_name = "Test Controles"
            self.countdown = 3
            self._launch(session, self._test_controls_loop)
        return True

    def record(self):
        with self.lock:
            macro = self.selected_macro()
            if not macro:
                self.log("Seleccioná o creá un spawn antes de grabar.")
                return False
            session = self._open("record", PREP)
            if not session:
                return False
            self.spawn_name = macro["name"]
            self.countdown = 3
            self._launch(session, self._record_loop, self.config.snapshot())
        return True

    def shutdown(self):
        session = self.session
        self.stop()
        if session:
            session.stop.set()
            for thread in session.threads:
                thread.join(timeout=2.0)
        self.inputs.release_all()

    # ---------- recursos ----------
    def image_path(self, macro):
        folder = self.folder("spawns")
        candidates = [macro["image"]] if macro["image"] else []
        candidates += [macro["name"] + ext for ext in vision.IMG_EXTS]
        for name in candidates:
            path = name if os.path.isabs(name) else os.path.join(folder, name)
            if os.path.isfile(path):
                return path
        return ""

    def sync_spawns(self):
        """Crea un punto por cada imagen nueva en spawns/."""
        folder = self.folder("spawns")
        added = 0
        with self.config.lock:
            macros = self.config.data["macros"]
            linked = {os.path.basename(self.image_path(m)).lower() for m in macros}
            names = {m["name"].lower() for m in macros}
            for filename in sorted(os.listdir(folder)):
                base, ext = os.path.splitext(filename)
                if (ext.lower() not in vision.IMG_EXTS or "retry" in base.lower()
                        or filename.lower() in linked or base.lower() in names):
                    continue
                macros.append({"name": base, "image": filename, "actions": ""})
                names.add(base.lower())
                added += 1
            if macros and self.config.data["selected"].lower() not in names:
                self.config.data["selected"] = macros[0]["name"]
        self.config.save()
        return added

    def import_image(self, source, folder="spawns"):
        destination = os.path.join(self.folder(folder), os.path.basename(source))
        if os.path.abspath(source) != os.path.abspath(destination):
            shutil.copy2(source, destination)
        return os.path.basename(destination)

    def save_image(self, image, folder, filename):
        ok, buffer = cv2.imencode(".png", image)
        if not ok:
            raise OSError("No se pudo codificar la imagen.")
        path = os.path.join(self.folder(folder), filename)
        with open(path, "wb") as handle:   # admite rutas con acentos
            handle.write(buffer.tobytes())
        return path

    def spawn_refs(self, macros):
        refs, by_file = [], {}
        for macro in macros:
            path = self.image_path(macro)
            image = vision.leer_imagen_color(path) if path else None
            if image is None:
                continue
            zones = vision.preparar_referencia_spawn(image)
            ref = {"name": macro["name"], "actions": macro["actions"], "zones": zones,
                   "align": [vision.preparar_alineacion(image)]}
            refs.append(ref)
            by_file[os.path.splitext(os.path.basename(path))[0].lower()] = ref
        for alias, target in vision.SPAWN_ALIAS.items():
            path = os.path.join(self.folder("spawns_eliminados"), alias + ".png")
            if target in by_file and os.path.isfile(path):
                image = vision.leer_imagen_color(path)
                if image is not None:
                    for zone, variants in vision.preparar_referencia_spawn(image).items():
                        by_file[target]["zones"][zone].extend(variants)
                    by_file[target]["align"].append(vision.preparar_alineacion(image))
        return refs

    def retry_template(self):
        for name in ("spawns", "indicadores"):
            folder = self.folder(name)
            if not os.path.isdir(folder):
                continue
            for filename in sorted(os.listdir(folder)):
                base, ext = os.path.splitext(filename)
                if "retry" in base.lower() and ext.lower() in vision.IMG_EXTS:
                    return vision._leer_gris(os.path.join(folder, filename))
        return None

    def loading_template(self):
        return vision._leer_gris(os.path.join(self.folder("indicadores"), "loading_outskirts.png"))

    @staticmethod
    def rank(frame, refs):
        live = vision.preparar_busqueda_live(frame)
        scores = [vision.comparar_spawns(live, ref["zones"]) for ref in refs]
        if max(scores) < vision.SPAWN_ALINEAR_DESDE:
            # La imagen puede estar más chica o desplazada dentro del cuadro: se alinea y se vuelve a puntuar.
            for i, aligned in vision.puntuar_spawns_alineados(frame, refs, range(len(refs))).items():
                scores[i] = max(scores[i], aligned)
        ranking = sorted(zip(scores, refs), key=lambda item: item[0], reverse=True)
        score, best = ranking[0]
        margin = score - (ranking[1][0] if len(ranking) > 1 else 0.0)
        return score, margin, best

    def detect_current(self):
        """Selecciona el spawn visible en pantalla (se llama en un hilo aparte)."""
        cfg = self.config.snapshot()
        refs = self.spawn_refs(cfg["macros"])
        if not refs:
            return None
        with self.capture_factory() as screen:
            score, margin, best = self.rank(screen.grab(), refs)
        accepted = cfg["sensibilidad"] <= 0 or (
            score * 100 >= cfg["sensibilidad"] and margin >= vision.SPAWN_MARGEN_AMBIGUO
        )
        if accepted and not self.busy:
            self.emit("select", best["name"])
            return best["name"]
        return None

    # ---------- hilos ----------
    def _test_controls_loop(self, session):
        wait = lambda seconds: self.wait(session, seconds)
        self.log("Test Controles / Cámara: enfocá Roblox (inicia en 3 s)…")
        try:
            for number in (3, 2, 1):
                self.countdown = number
                if session.stop.wait(1.0):
                    return
            if not self._set(session, RUNNING, "Test Controles", 100.0):
                return
            backend = getattr(self.inputs, "backend", None)
            if backend is not None and hasattr(backend, "focus_window"):
                backend.focus_window("Roblox")
            for label, dx, dy, steps in (
                ("Cámara → derecha", 120, 0, 6),
                ("Cámara ← izquierda", -120, 0, 6),
                ("Cámara ↑ arriba", 0, -70, 5),
                ("Cámara ↓ abajo", 0, 70, 5),
            ):
                if wait(0):
                    return
                self.log(f"Test Controles · {label} ({dx:+d}, {dy:+d})")
                script.move_relative(dx, dy, self.inputs, wait, steps=steps)
                if wait(0.15):
                    return
            for key, duration in (("w", 0.25), ("a", 0.25), ("s", 0.25), ("d", 0.25), ("space", 0.12)):
                if wait(0):
                    return
                self.log(f"Test Controles · Tecla {key.upper()} ({duration:.2f}s)")
                self.inputs.down("key", key)
                try:
                    if wait(duration):
                        return
                finally:
                    self.inputs.up("key", key)
                if wait(0.10):
                    return
            for button, label in (("left", "Clic izquierdo"), ("right", "Clic derecho")):
                if wait(0):
                    return
                self.log(f"Test Controles · {label}")
                script.click(None, None, button, self.inputs, wait)
                if wait(0.15):
                    return
            if not session.stop.is_set():
                self.log("Test Controles / Cámara finalizado.")
        finally:
            self.inputs.release_all()
            self._finish(session)

    def _test_loop(self, session, commands):
        if not self.wait(session, 1.0):
            script.run(commands, self.inputs, session.stop, lambda s: self.wait(session, s))
            if not session.stop.is_set():
                self.log("Prueba de ruta terminada.")
        self._finish(session)

    def _macro_loop(self, session, cfg):
        sensitivity = cfg["sensibilidad"] / 100.0
        multi = cfg["modo_multi"]
        reserved = self.reserved_keys()
        routes = {}
        for macro in cfg["macros"]:
            commands, errors = script.parse(macro["actions"], reserved)
            routes[macro["name"]] = commands
            for error in errors:
                self.log(f"{macro['name']} · {error}")
        refs = self.spawn_refs(cfg["macros"]) if multi else []
        retry_tpl = self.retry_template()
        if retry_tpl is None:
            self.log("Sin imagen retry.png (F9 → 'Botón Retry'): se busca Retry por color y forma.")
        loading = LoadingDetector(self.loading_template())
        wait = lambda seconds: self.wait(session, seconds)
        chosen = None if multi else cfg["selected"]
        streak_name, streak = "", 0
        need_new_run = True

        with self.capture_factory() as screen:
            while not wait(0):
                frame = screen.grab()
                if loading.update(frame):
                    if not session.loading.is_set():
                        session.loading.set()
                        self.tracker.rearm()
                        self.stats.abandon_run()
                        with self.stats.lock:
                            self.stats.run_recorded = False
                        self.clear_notices()
                        self.log("Cargando mapa…")
                    need_new_run = True
                    if multi:
                        self.spawn_found = False
                        self._set(session, SEARCHING, "", 0.0)
                    else:
                        self._set(session, RUNNING, cfg["selected"], 100.0)
                    wait(0.3)
                    continue
                session.loading.clear()

                button = vision.detectar_boton_retry(frame, retry_tpl)
                if button is not None:
                    if self._retry(session, screen, retry_tpl, button, cfg["espera_carga"]):
                        need_new_run = True
                        streak = 0
                    continue

                # Resultado confirmado: buscar la opción Retry hasta localizarla o entrar a carga.
                if self.stats.run_recorded:
                    self._set(session, RETRY, "Reintento", 100.0)
                    self.notify("DETECTANDO RETRY", 0.8)
                    wait(0.2)
                    continue

                if multi:
                    if refs:
                        score, margin, best = self.rank(frame, refs)
                    else:
                        score, margin, best = 0.0, 0.0, {"name": cfg["selected"]}
                    if sensitivity <= 0.0:
                        chosen = best["name"] if routes.get(best["name"]) else (
                            cfg["selected"] if routes.get(cfg["selected"]) else next(
                                (name for name, cmds in routes.items() if cmds), best["name"]
                            )
                        )
                        streak = 0
                        self.spawn_found, self.spawn_ambiguous = True, False
                        self._set(session, RUNNING, chosen, score * 100)
                        self.emit("select", chosen)
                        self.log(f"Spawn aceptado (0% · cualquier spawn): {chosen} ({score * 100:.1f}%).")
                    else:
                        ambiguous = margin < vision.SPAWN_MARGEN_AMBIGUO
                        self.spawn_found, self.spawn_ambiguous = False, ambiguous
                        self._set(session, SEARCHING, f"¿{best['name']}?" if ambiguous else best["name"], score * 100)
                        if score < sensitivity or ambiguous:
                            streak = 0
                            wait(0.2)
                            continue
                        streak = streak + 1 if best["name"] == streak_name else 1
                        streak_name = best["name"]
                        if streak < (1 if score >= sensitivity + 0.08 and margin >= 0.06 else 2):
                            wait(0.2)
                            continue
                        chosen = streak_name
                        streak = 0
                        self.spawn_found = True
                        self.emit("select", chosen)
                        self.log(f"Spawn detectado: {chosen} ({score * 100:.1f}%).")

                commands = routes.get(chosen)
                if not commands:
                    self.log(f"'{chosen}' no tiene ruta grabada; espero la próxima ronda.")
                    self._wait_round_end(session, screen, retry_tpl, loading)
                    continue
                self._set(session, RUNNING, chosen, self.match if multi else 100.0)
                if need_new_run:
                    self.tracker.rearm()
                    self.stats.begin_run()
                    need_new_run = False
                script.run(commands, self.inputs, session.stop, wait)
                if multi:
                    self._wait_round_end(session, screen, retry_tpl, loading)
                else:
                    wait(0.5)   # modo spawn fijo: la ruta se repite hasta que aparezca Retry
        self._finish(session)

    def _wait_round_end(self, session, screen, retry_tpl, loading):
        while not self.wait(session, 0.35):
            frame = screen.grab()
            if loading.update(frame):
                return
            if vision.detectar_boton_retry(frame, retry_tpl) is not None:
                return
            if self.stats.run_recorded:
                self._set(session, RETRY, "Reintento", 100.0)
                self.notify("DETECTANDO RETRY", 0.8)

    def _retry(self, session, screen, template, button, load_wait):
        wait = lambda seconds: self.wait(session, seconds)
        self.spawn_found = False
        self._set(session, RETRY, "Reintento", 100.0)
        self.notify("RETRY LOCALIZADO", 3.0)
        # Da tiempo a que se confirme MISSION COMPLETED / FAILED antes de cerrar la pantalla.
        deadline = time.monotonic() + 2.5
        while self.stats.run_open and not self.stats.run_recorded and time.monotonic() < deadline:
            if wait(0.1):
                return False
        had_banner = self.stats.run_recorded
        absent = 0
        clicked = False
        click_attempts = 0
        offsets = ((0, 0), (4, 0), (-4, 0), (0, 3), (0, -3))
        x, y = button[0], button[1]
        for attempt in range(30):
            if wait(0):
                return False
            frame = screen.grab()
            found = vision.detectar_boton_retry(frame, template)
            if found is not None:
                x, y, absent = found[0], found[1], 0
            else:
                absent += 1
            accepted = vision.detectar_starting_verde(frame, (x, y))
            if accepted or (clicked and absent >= 2):
                self.notify("Retry aceptado · iniciando partida", 8.0)
                templates = vision.cargar_plantillas_resultado(self.config.data["mission_result"], self.data_dir)
                if not had_banner and "loss" not in templates:
                    self.stats.record_result("loss")   # respaldo solo si no hay plantilla de derrota
                self.stats.abandon_run()
                self.log("Retry aceptado; esperando la nueva partida.")
                wait(max(4.0 if accepted else 2.5, load_wait))
                return True
            if not clicked and absent >= 3:
                return False
            if found is not None:
                self.notify("RETRY LOCALIZADO", 1.0)
                if wait(0.25):
                    return False
                backend = getattr(self.inputs, "backend", None)
                if backend is not None and hasattr(backend, "focus_window") and (click_attempts == 0 or attempt % 3 == 0):
                    backend.focus_window("Roblox")
                ox, oy = offsets[click_attempts % len(offsets)]
                target = screen.left + x + ox, screen.top + y + oy
                self.inputs.move_abs(*target)
                wait(0.05)
                self.inputs.move_rel(2, 0)   # Roblox necesita movimiento para registrar el hover
                wait(0.03)
                self.inputs.move_abs(*target)
                script.click(None, None, "left", self.inputs, wait)
                click_attempts += 1
                clicked = True
                self.notify("Clic en Retry · esperando inicio")
            else:
                self.notify("DETECTANDO RETRY", 0.8)
            wait(0.3)
        self.log("Retry sin confirmar tras 30 intentos; vuelvo a comprobar.")
        wait(1.0)
        return False

    def _result_loop(self, session, cfg):
        settings = cfg["mission_result"]
        templates = vision.cargar_plantillas_resultado(settings, self.data_dir)
        if not templates:
            self.log("Faltan las plantillas de resultado: no se contarán victorias ni derrotas.")
            return
        with self.capture_factory() as screen:
            while not self.wait(session, settings["interval"]):
                if session.loading.is_set():
                    self.tracker.update(None, 0.0, loading=True)
                    continue
                outcome, confidence = vision.detectar_resultado_mision(screen.grab(), templates, settings)
                confirmed = self.tracker.update(outcome, confidence)
                if outcome is not None and not confirmed and not self.tracker.locked:
                    self.notify("Detectando resultado", 1.5)
                if confirmed and not session.stop.is_set():
                    self._set(session, RETRY, "Reintento", 100.0)
                    self.notify("DETECTANDO RETRY", 1.5)
                    self.notify_result("VICTORIA DETECTADA" if confirmed[0] == "win" else "DERROTA DETECTADA")
                    duration = self.stats.record_result(confirmed[0])
                    if duration is not None:
                        label = "Victoria" if confirmed[0] == "win" else "Derrota"
                        self.log(f"{label} detectada ({confirmed[1]:.2f}) · {int(duration)} s.")

    def _counter_loop(self, session, threshold):
        templates = vision.cargar_plantillas_contadores(self.folder("contadores"))
        if not templates:
            self.log("No hay plantillas en 'contadores'; capturalas desde 'Spawns y Macro'.")
            return
        detector = CounterDetector(templates, threshold)
        with self.capture_factory() as screen:
            while not self.wait(session, 0.4):
                for key, score in detector.update(screen.grab(), time.monotonic()):
                    if not session.stop.is_set():
                        self.stats.add(key)
                        self.log(f"+1 {vision.CONT_NOMBRES[key]} ({score * 100:.0f} %).")

    def _record_loop(self, session, cfg):
        # F6 evalúa la coincidencia actual como F7 y graba limpio en el spawn seleccionado.
        target = {"name": cfg["selected"]}
        try:
            refs = self.spawn_refs(cfg["macros"])
            if refs:
                with self.capture_factory() as screen:
                    frame = screen.grab()
                score, _margin, best = self.rank(frame, refs)
                self.match = score * 100.0
                self.log(f"F6 · Mejor coincidencia: {best['name']} ({self.match:.1f}%) · grabando en '{target['name']}'.")
        except Exception:
            LOG.debug("No se pudo calcular coincidencia inicial en F6", exc_info=True)
        self._launch(session, self._record_watch)
        for number in (3, 2, 1):
            self.countdown = number
            if session.stop.wait(1.0):
                return
        events, pressed, buttons = [], set(), set()
        lock = threading.Lock()
        reserved = self.reserved_keys()
        backend = self.inputs.backend

        def on_key(event):
            name = backend.key_name(event.scan_code, event.name)
            if not name or name in reserved:
                return
            with lock:
                if event.event_type == "down" and name not in pressed:
                    pressed.add(name)
                    events.append((time.time(), "kd", name))
                elif event.event_type == "up" and name in pressed:
                    pressed.discard(name)
                    events.append((time.time(), "ku", name))

        unhook = self.hook_keyboard(on_key)
        try:
            if not self._set(session, RECORDING, target["name"], self.match):
                return
            self.log(f"Grabando '{target['name']}'. Presioná {cfg['hotkeys']['stop'].upper()} para terminar.")
            start = last = backend.cursor()
            last_time = 0.0
            while not session.stop.wait(0.008):
                now, position = time.time(), backend.cursor()
                own = any(x0 <= position[0] < x1 and y0 <= position[1] < y1 for x0, y0, x1, y1 in self.exclusions)
                with lock:
                    if now - last_time >= 0.016 and max(abs(position[0] - last[0]), abs(position[1] - last[1])) >= 2:
                        events.append((now, "move", position))
                        last, last_time = position, now
                    for button in ("left", "right", "middle"):
                        down = backend.button_down(button)
                        if down and button not in buttons and not own:
                            buttons.add(button)
                            events.append((now, "bd", (button, *position)))
                        elif not down and button in buttons:
                            buttons.discard(button)
                            events.append((now, "bu", button))
        finally:
            try:
                unhook()
            except Exception as exc:
                LOG.debug("Error al soltar hook de teclado: %s", exc)
        with lock:
            now = time.time()
            events += [(now, "ku", key) for key in pressed] + [(now, "bu", button) for button in buttons]
            route = recording.construir_script(events, start)
        if events and route:
            with self.config.lock:
                for macro in self.config.data["macros"]:
                    if macro["name"] == target["name"]:
                        macro["actions"] = route
            self.config.save()
            self.log(f"Ruta guardada en '{target['name']}' ({len(route.splitlines())} acciones).")
            self.emit("route_saved", target["name"])
        else:
            self.log("Grabación vacía; se conserva la ruta anterior.")
        self._finish(session)

    def _record_watch(self, session):
        """Durante F6 vigila únicamente LOADING; errores aquí no detienen la grabación."""
        try:
            loading = LoadingDetector(self.loading_template())
            if loading.template is None:
                return
            with self.capture_factory() as screen:
                while not session.stop.wait(0.4):
                    if loading.update(screen.grab()):
                        if not session.loading.is_set():
                            session.loading.set()
                            self.log("Cargando mapa…")
                    else:
                        session.loading.clear()
        except Exception:
            LOG.exception("Monitor LOADING de F6 detenido; la grabación continúa")

    def hook_keyboard(self, callback):
        import keyboard
        handle = keyboard.hook(callback)
        return lambda: keyboard.unhook(handle)


class CounterDetector:
    """Suma una vez por aparición: se rearma después de 3 lecturas sin el icono."""

    def __init__(self, templates, threshold):
        self.templates, self.threshold = templates, threshold
        self.state = {k: {"armed": True, "absent": 0, "hits": 0, "last": -10.0} for k in templates}

    def update(self, frame, now):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        found = []
        for key, templates in self.templates.items():
            colored = key == "fragments" or key.endswith("_fragments")
            best = 0.0
            for item in templates:
                gray_tpl, color_tpl = item if colored else (item, None)
                if gray_tpl.shape[0] > gray.shape[0] or gray_tpl.shape[1] > gray.shape[1]:
                    continue
                score = float(cv2.minMaxLoc(cv2.matchTemplate(gray, gray_tpl, cv2.TM_CCOEFF_NORMED))[1])
                if colored:
                    color = float(cv2.minMaxLoc(cv2.matchTemplate(frame, color_tpl, cv2.TM_CCOEFF_NORMED))[1])
                    score = 0.3 * score + 0.7 * color
                best = max(best, score)
            if colored:
                needed = max(self.threshold, 0.88)
            elif key == "scrolls":
                needed = min(max(self.threshold, 0.76), 0.82)
            else:
                needed = self.threshold
            state = self.state[key]
            if best >= needed:
                state["absent"] = 0
                state["hits"] += 1
                if state["armed"] and state["hits"] >= (2 if colored else 1) and now - state["last"] >= 1.5:
                    state["armed"], state["last"] = False, now
                    found.append((key, best))
            else:
                state["hits"] = 0
                state["absent"] += 1
                if state["absent"] >= 3:
                    state["armed"] = True
        return found
