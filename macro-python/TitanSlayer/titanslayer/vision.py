# -*- coding: utf-8 -*-
"""Visión por computadora de TitanSlayer (OpenCV). Sin dependencias de interfaz ni de Windows."""
import logging
import os
import threading

import cv2
import numpy as np

LOG = logging.getLogger("TitanSlayer")
IMG_EXTS = (".png", ".jpg", ".jpeg", ".bmp", ".webp")


# ---------------- Detección de resultado de misión (MISSION COMPLETED / MISSION FAILED)
MISSION_REF_H = 767  # altura de referencia (mismo marco 1359x767 que usa detectar_carga_mapa)
MISSION_RESULT_DEFAULTS = {
    "win_path": "indicadores/mission_completed.png",
    "loss_path": "indicadores/mission_failed.png",
    "threshold": 0.80,                    # puntaje mínimo (TM_CCOEFF_NORMED sobre máscara dorada)
    "margin": 0.05,                       # ventaja mínima si ambos superan el umbral
    "scales": [0.82, 0.85, 0.88, 0.91, 0.94, 0.97, 1.0, 1.03, 1.06, 1.09, 1.12, 1.15, 1.18],  # barrido grueso; se refina ±0.03
    "roi": [0.15, 0.02, 0.85, 0.60],      # x0, y0, x1, y1 como fracción del frame
    "confirm_frames": 2,                  # lecturas consecutivas necesarias
    "interval": 0.40,                     # segundos entre lecturas
}


def leer_imagen_color(ruta):
    """Lee una imagen BGR soportando rutas con acentos/caracteres especiales en Windows."""
    try:
        data = np.fromfile(ruta, np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception as exc:
        LOG.debug("No se pudo leer %s: %s", ruta, exc)
        return None


def normalizar_config_resultado(raw=None):
    """Mezcla la sección 'mission_result' de config.json con valores seguros por defecto.
    Un config.json antiguo (sin la clave) o con valores inválidos nunca rompe el detector."""
    cfg = dict(MISSION_RESULT_DEFAULTS)
    cfg["scales"] = list(MISSION_RESULT_DEFAULTS["scales"])
    cfg["roi"] = list(MISSION_RESULT_DEFAULTS["roi"])
    if not isinstance(raw, dict):
        return cfg
    for key in ("win_path", "loss_path"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            cfg[key] = val.strip()
    for key, lo, hi in (("threshold", 0.50, 0.99), ("margin", 0.0, 0.50), ("interval", 0.10, 5.0)):
        try:
            cfg[key] = min(hi, max(lo, float(raw.get(key, cfg[key]))))
        except (TypeError, ValueError):
            pass
    try:
        cfg["confirm_frames"] = min(10, max(1, int(raw.get("confirm_frames", cfg["confirm_frames"]))))
    except (TypeError, ValueError):
        pass
    try:
        scales = [float(s) for s in raw.get("scales", cfg["scales"])]
        scales = [s for s in scales if 0.3 <= s <= 3.0]
        if scales:
            cfg["scales"] = scales
    except (TypeError, ValueError):
        pass
    try:
        x0, y0, x1, y1 = [float(v) for v in raw.get("roi", cfg["roi"])]
        if 0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0:
            cfg["roi"] = [x0, y0, x1, y1]
    except (TypeError, ValueError):
        pass
    return cfg


def _mascara_dorada(bgr):
    """Máscara del texto/líneas dorados (#E5C16C y tonos cálidos); descarta el fondo oscuro del banner."""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (12, 60, 130), (34, 255, 255))
    return cv2.GaussianBlur(mask, (5, 5), 0)


def _redimensionar(img, factor):
    if abs(factor - 1.0) < 0.005:
        return img
    return cv2.resize(img, None, fx=factor, fy=factor,
                      interpolation=cv2.INTER_AREA if factor < 1.0 else cv2.INTER_CUBIC)


def _mascara_plantilla(data, scale, work):
    """Máscara dorada de la plantilla a (escala * work), con caché (solo la usa el hilo del detector)."""
    key = (round(scale, 3), work)
    mask = data["cache"].get(key)
    if mask is None:
        mask = _mascara_dorada(_redimensionar(data["image"], scale * work))
        if len(data["cache"]) > 160:
            data["cache"].clear()
        data["cache"][key] = mask
    return mask


def cargar_plantillas_resultado(cfg=None, base=""):
    """Carga las plantillas (np.fromfile+imdecode). Las que falten se omiten sin lanzar errores."""
    cfg = normalizar_config_resultado(cfg)
    templates = {}
    for outcome, key in (("win", "win_path"), ("loss", "loss_path")):
        path = cfg[key] if os.path.isabs(cfg[key]) else os.path.join(base, cfg[key])
        image = leer_imagen_color(path)
        if image is None or image.size == 0:
            LOG.warning("Plantilla de resultado no disponible: %s", path)
            continue
        gold_px = int(np.count_nonzero(_mascara_dorada(image)))
        if gold_px <= 0:
            LOG.warning("La plantilla %s no contiene texto dorado.", path)
            continue
        templates[outcome] = {"image": image, "gold_px": gold_px, "cache": {}}
    return templates


def _mejor_coincidencia(mask, tpl):
    if tpl.shape[0] >= mask.shape[0] or tpl.shape[1] >= mask.shape[1]:
        return 0.0, (0, 0)
    res = np.nan_to_num(cv2.matchTemplate(mask, tpl, cv2.TM_CCOEFF_NORMED), nan=0.0, posinf=0.0, neginf=0.0)
    _, val, _, loc = cv2.minMaxLoc(res)
    return min(1.0, float(val)), loc


def puntuar_resultado_mision(frame_bgr, templates, cfg=None):
    """Devuelve {'win': score, 'loss': score} (0..1). Template matching sobre máscara dorada, ROI superior/media,
    en dos fases: barrido de escalas a media resolución y refinado fino (±0.03) a resolución completa."""
    cfg = normalizar_config_resultado(cfg)
    if frame_bgr is None or not templates or frame_bgr.ndim != 3:
        return {}
    h, w = frame_bgr.shape[:2]
    if h < 180 or w < 240:
        return {}
    x0, y0, x1, y1 = cfg["roi"]
    roi = frame_bgr[int(h * y0):int(h * y1), int(w * x0):int(w * x1)]
    if roi.size == 0:
        return {}
    k = MISSION_REF_H / float(h)  # normaliza 1080p/1440p/ventana al marco de referencia
    roi_full = _redimensionar(roi, k)
    mask_full = _mascara_dorada(roi_full)
    gold = int(np.count_nonzero(mask_full))
    scores = {outcome: 0.0 for outcome in templates}
    if gold < min(d["gold_px"] for d in templates.values()) * 0.25:
        return scores  # sin suficiente dorado en la ROI: no hace falta el matching
    mask_half = cv2.resize(mask_full, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    for outcome, data in templates.items():
        best_val, best_scale, best_loc = 0.0, 1.0, (0, 0)
        for scale in cfg["scales"]:
            val, loc = _mejor_coincidencia(mask_half, _mascara_plantilla(data, scale, 0.5))
            if val > best_val:
                best_val, best_scale, best_loc = val, scale, loc
        if best_val >= 0.40:
            th, tw = _mascara_plantilla(data, best_scale, 1.0).shape[:2]
            px, py = best_loc[0] * 2, best_loc[1] * 2
            pad = 16
            cx0, cy0 = max(0, px - pad), max(0, py - pad)
            crop = mask_full[cy0:py + th + pad, cx0:px + tw + pad]
            for step in (-0.03, -0.02, -0.01, 0.0, 0.01, 0.02, 0.03):
                val, _ = _mejor_coincidencia(crop, _mascara_plantilla(data, best_scale + step, 1.0))
                best_val = max(best_val, val)
        scores[outcome] = best_val
    return scores


def decidir_resultado_mision(scores, cfg=None):
    """Aplica umbral + desempate entre 'win' y 'loss'. Devuelve (outcome|None, confianza)."""
    cfg = normalizar_config_resultado(cfg)
    if not scores:
        return None, 0.0
    ranking = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_outcome, best = ranking[0]
    other = ranking[1][1] if len(ranking) > 1 else 0.0
    if best < cfg["threshold"]:
        return None, best
    if other >= cfg["threshold"] and best - other < cfg["margin"]:
        return None, best  # ambiguo: ambos superan el umbral sin ventaja suficiente
    return best_outcome, best


def detectar_resultado_mision(frame_bgr, templates, cfg=None):
    """Return (win/loss/None, confidence). 'win' = MISSION COMPLETED, 'loss' = MISSION FAILED."""
    return decidir_resultado_mision(puntuar_resultado_mision(frame_bgr, templates, cfg), cfg)


class MissionResultTracker:
    """Máquina de estados anti-duplicados por partida (thread-safe).

    - Rachas por estado: confirma tras `confirm_frames` lecturas consecutivas del mismo resultado.
    - `locked` (resultado_registrado_en_run): tras confirmar, ignora el banner hasta `rearm()`.
    - Tras `rearm()` exige ver al menos `clear_needed` frames sin banner antes de aceptar uno nuevo,
      para que el banner de la partida anterior (aún visible) no cuente otra vez.
    - Con la pantalla LOADING activa se pausa la evaluación y se reinician las rachas.
    """

    def __init__(self, confirm_frames=2, clear_needed=2):
        self._lock = threading.Lock()
        self.confirm_frames = max(1, int(confirm_frames))
        self.clear_needed = max(1, int(clear_needed))
        self.locked = False                # resultado_registrado_en_run / mission_result_locked
        self._streak_completed = 0
        self._streak_failed = 0
        self._clear_frames = 0
        self._armed = False

    def rearm(self):
        """Nueva partida: libera el bloqueo y reinicia rachas. Devuelve True si había un resultado registrado."""
        with self._lock:
            was_locked = self.locked
            self.locked = False
            self._streak_completed = 0
            self._streak_failed = 0
            self._clear_frames = 0
            self._armed = False
            return was_locked

    def update(self, outcome, confidence, loading=False):
        """Procesa una lectura. Devuelve (outcome, confidence) SOLO en la lectura que confirma un resultado."""
        with self._lock:
            if loading:
                self._streak_completed = self._streak_failed = 0
                self._clear_frames = 0
                return None
            if outcome is None:
                self._streak_completed = self._streak_failed = 0
                self._clear_frames += 1
                if self._clear_frames >= self.clear_needed:
                    self._armed = True
                return None
            self._clear_frames = 0
            if self.locked or not self._armed:
                self._streak_completed = self._streak_failed = 0
                return None
            if outcome == "win":
                self._streak_completed += 1
                self._streak_failed = 0
                streak = self._streak_completed
            else:
                self._streak_failed += 1
                self._streak_completed = 0
                streak = self._streak_failed
            if streak >= self.confirm_frames:
                self.locked = True
                self._streak_completed = self._streak_failed = 0
                return outcome, confidence
            return None


CONT_PREFIJOS = {
    "scrolls": "scroll", "fragments": "fragmento_divino", "serums": "suero", "games": "partida",
    "yellow_fragments": "estrella_01_dorada", "red_fragments": "estrella_02_roja",
    "green_fragments": "estrella_03_verde", "blue_fragments": "estrella_04_azul",
}
CONT_NOMBRES = {
    "scrolls": "Pergaminos", "fragments": "Fragmentos divinos", "serums": "Sueros", "games": "Partidas iniciadas",
    "yellow_fragments": "Fragmentos amarillos", "red_fragments": "Fragmentos rojos",
    "green_fragments": "Fragmentos verdes", "blue_fragments": "Fragmentos azules",
}

SPAWN_ZONAS_REFERENCIA = {
    "izq_obj": (8, 55, 195, 245), "der_obj": (435, 115, 628, 245),
    "horizonte": (130, 45, 510, 145), "suelo_izq": (15, 225, 210, 272),
    "suelo_der": (430, 225, 625, 272),
}
SPAWN_ZONAS_BUSQUEDA = {
    "izq_obj": (0, 25, 250, 280), "der_obj": (390, 85, 640, 285),
    "horizonte": (70, 10, 570, 190), "suelo_izq": (0, 180, 260, 340),
    "suelo_der": (380, 180, 640, 340),
}
SPAWN_ESCALAS = (0.85, 1.0, 1.15)
SPAWN_MARGEN_AMBIGUO = 0.03  # 3 puntos porcentuales entre los dos mejores escenarios
# spawn_03 y spawn_04 quedan respaldados sin alias hasta confirmar su equivalente.
SPAWN_ALIAS = {
    "spawn_08": "spawn_05",
    "spawn_09": "spawn_10",
    "spawn_11": "spawn_05",
    "spawn_16": "spawn_05",
    "spawn_18": "spawn_15",
    "spawn_21": "spawn_15",
    "spawn_24": "spawn_19",
    # Captura Drive 164708: mismo punto que spawn_23 con un encuadre levemente distinto.
    "spawn_23_164708": "spawn_23",
    # Captura Drive 220354: segunda vista del mismo punto que spawn_01 (Outskirts).
    "spawn_01_vista_outskirts": "spawn_01",
}


# ---------------- Visión Multi-Spawn y Detector de Retry
def _preprocesar_frame(bgr):
    img = cv2.resize(bgr, (640, 360), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
    norm = clahe.apply(gray)
    blur = cv2.GaussianBlur(norm, (5, 5), 0)
    gx = cv2.Sobel(blur, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(blur, cv2.CV_32F, 0, 1, ksize=3)
    mag = cv2.magnitude(gx, gy)
    mag = cv2.normalize(mag, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    return img, norm, mag


def preparar_referencia_spawn(bgr):
    img, norm, mag = _preprocesar_frame(bgr)
    refs = {}
    for k, (x0, y0, x1, y1) in SPAWN_ZONAS_REFERENCIA.items():
        rn, rm, rc = norm[y0:y1, x0:x1], mag[y0:y1, x0:x1], img[y0:y1, x0:x1]
        variantes = []
        for escala in SPAWN_ESCALAS:
            nw = max(8, int(round(rn.shape[1] * escala)))
            nh = max(8, int(round(rn.shape[0] * escala)))
            interp = cv2.INTER_AREA if escala < 1.0 else cv2.INTER_CUBIC
            variantes.append((cv2.resize(rn, (nw, nh), interpolation=interp),
                              cv2.resize(rm, (nw, nh), interpolation=interp), rc))
        refs[k] = variantes
    return refs


def preparar_busqueda_live(bgr):
    img, norm, mag = _preprocesar_frame(bgr)
    return {
        k: (norm[y0:y1, x0:x1], mag[y0:y1, x0:x1], img[y0:y1, x0:x1])
        for k, (x0, y0, x1, y1) in SPAWN_ZONAS_BUSQUEDA.items()
    }


def comparar_spawns(live_v, ref_z):
    pesos = {"izq_obj": 0.28, "der_obj": 0.28, "horizonte": 0.18, "suelo_izq": 0.13, "suelo_der": 0.13}
    total = 0.0
    offsets_espaciales = []
    for k, w in pesos.items():
        ln, lm, lc = live_v[k]
        mejor_zona = 0.0
        mejor_offset = None
        x0, y0, x1, y1 = SPAWN_ZONAS_REFERENCIA[k]
        sx0, sy0, _, _ = SPAWN_ZONAS_BUSQUEDA[k]
        for rn, rm, rc in ref_z[k]:
            if rn.shape[0] > ln.shape[0] or rn.shape[1] > ln.shape[1]:
                continue
            try:
                _, mx_n, _, loc_n = cv2.minMaxLoc(cv2.matchTemplate(ln, rn, cv2.TM_CCOEFF_NORMED))
                _, mx_m, _, _ = cv2.minMaxLoc(cv2.matchTemplate(lm, rm, cv2.TM_CCOEFF_NORMED))
            except cv2.error:
                continue
            mx_n = max(0.0, float(mx_n))
            mx_m = max(0.0, float(mx_m))
            x, y = loc_n
            live_crop = lc[y:y + rn.shape[0], x:x + rn.shape[1]]
            if live_crop.size == 0:
                res_h = 0.0
            else:
                h1 = cv2.calcHist([cv2.cvtColor(live_crop, cv2.COLOR_BGR2HSV)], [0, 1], None, [12, 12], [0, 180, 0, 256])
                h2 = cv2.calcHist([cv2.cvtColor(rc, cv2.COLOR_BGR2HSV)], [0, 1], None, [12, 12], [0, 180, 0, 256])
                cv2.normalize(h1, h1)
                cv2.normalize(h2, h2)
                res_h = max(0.0, float(cv2.compareHist(h1, h2, cv2.HISTCMP_CORREL)))
            score_zona = 0.48 * mx_n + 0.34 * mx_m + 0.18 * res_h
            if score_zona > mejor_zona:
                mejor_zona = score_zona
                escala = rn.shape[1] / float(max(1, x1 - x0))
                centro_ref_x = (x0 + x1) / 2.0
                centro_ref_y = (y0 + y1) / 2.0
                centro_esperado_x = 320.0 + escala * (centro_ref_x - 320.0)
                centro_esperado_y = 180.0 + escala * (centro_ref_y - 180.0)
                centro_live_x = sx0 + x + rn.shape[1] / 2.0
                centro_live_y = sy0 + y + rn.shape[0] / 2.0
                mejor_offset = (centro_live_x - centro_esperado_x, centro_live_y - centro_esperado_y)
        total += w * mejor_zona
        if mejor_offset is not None and mejor_zona >= 0.40:
            offsets_espaciales.append(mejor_offset)

    # Las zonas deben coincidir bajo un desplazamiento global parecido. Se penalizan
    # offsets locales discordantes y traslaciones grandes, no los pequeños movimientos.
    if len(offsets_espaciales) >= 3:
        puntos = np.asarray(offsets_espaciales, dtype=np.float32)
        centro = np.median(puntos, axis=0)
        dispersion = float(np.median(np.linalg.norm(puntos - centro, axis=1)))
        desplazamiento = float(np.linalg.norm(centro))
        penalizacion = min(0.12, 0.0015 * dispersion + 0.0012 * max(0.0, desplazamiento - 12.0))
    else:
        penalizacion = 0.06
    return max(0.0, total - penalizacion)


# ---------------- Alineación automática (escala + posición) para spawns
# El método por zonas fijas supone que el juego ocupa TODO el cuadro. Si la imagen aparece más chica
# o desplazada (ventana más chica, visor de imágenes, bordes), el puntaje caía a 20-40 % aunque fuera
# exactamente la misma imagen. Esto busca dónde está la imagen dentro del cuadro y la recorta antes de puntuar.
SPAWN_ALINEAR_DESDE = 0.93   # si el método normal ya llega a esto, no hace falta alinear
SPAWN_ALINEAR_MIN = 0.45     # correlación gruesa mínima para aceptar una alineación


def preparar_alineacion(bgr):
    """Versiones pequeñas en gris de la referencia completa (para localizarla dentro del cuadro)."""
    gray = cv2.cvtColor(cv2.resize(bgr, (640, 360), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    return {"s": cv2.resize(gray, (96, 54), interpolation=cv2.INTER_AREA),
            "m": cv2.resize(gray, (192, 108), interpolation=cv2.INTER_AREA)}


def preparar_piramide_live(bgr):
    """Pirámide del cuadro en vivo: una vez por cuadro, la comparten todas las referencias."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
    h, w = gray.shape[:2]
    w_max = min(float(w), h * 16.0 / 9.0)
    w_min = max(240.0, w * 0.15)
    niveles = []
    ancho = w_max
    while ancho >= w_min:
        f = 96.0 / ancho
        niveles.append((ancho, f, cv2.resize(gray, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)))
        ancho *= 0.90
    return {"gray": gray, "niveles": niveles, "w": w, "h": h}


def _mejor_ajuste(piramide, ali):
    """(corr, ancho, x, y) de la imagen de referencia dentro del cuadro, o None."""
    mejor = None
    tpl = ali["s"]
    for ancho, f, small in piramide["niveles"]:
        if small.shape[0] < tpl.shape[0] or small.shape[1] < tpl.shape[1]:
            continue
        res = np.nan_to_num(cv2.matchTemplate(small, tpl, cv2.TM_CCOEFF_NORMED), nan=0.0, posinf=0.0, neginf=0.0)
        _, mx, _, loc = cv2.minMaxLoc(res)
        if mejor is None or mx > mejor[0]:
            mejor = (float(mx), ancho, loc[0] / f, loc[1] / f)
    if mejor is None or mejor[0] < SPAWN_ALINEAR_MIN:
        return None
    # Refinado fino de escala/posición con la versión de 192x108.
    gray, W, H = piramide["gray"], piramide["w"], piramide["h"]
    _, w0, x0, y0 = mejor
    tpl = ali["m"]
    fino = None
    for k in (0.95, 0.975, 1.0, 1.025, 1.05):
        ancho = w0 * k
        f = 192.0 / ancho
        mg = int(0.08 * ancho) + 4
        cx0, cy0 = max(0, int(x0) - mg), max(0, int(y0) - mg)
        cx1, cy1 = min(W, int(x0 + ancho) + mg), min(H, int(y0 + ancho * 9 / 16.0) + mg)
        sub = gray[cy0:cy1, cx0:cx1]
        if sub.size == 0:
            continue
        small = cv2.resize(sub, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
        if small.shape[0] < tpl.shape[0] or small.shape[1] < tpl.shape[1]:
            continue
        res = np.nan_to_num(cv2.matchTemplate(small, tpl, cv2.TM_CCOEFF_NORMED), nan=0.0, posinf=0.0, neginf=0.0)
        _, mx, _, loc = cv2.minMaxLoc(res)
        if fino is None or mx > fino[0]:
            fino = (float(mx), ancho, cx0 + loc[0] / f, cy0 + loc[1] / f)
    return fino if fino and fino[0] >= SPAWN_ALINEAR_MIN else None


def _recorte_alineado(frame, ajuste):
    _, ancho, x, y = ajuste
    H, W = frame.shape[:2]
    ww, hh = int(round(ancho)), int(round(ancho * 9 / 16.0))
    x0, y0 = max(0, int(round(x))), max(0, int(round(y)))
    x1, y1 = min(W, int(round(x)) + ww), min(H, int(round(y)) + hh)
    if (x1 - x0) * (y1 - y0) < 0.85 * ww * hh or x1 - x0 < 200:
        return None  # la imagen queda cortada por el borde: no es confiable
    return frame[y0:y1, x0:x1]


def puntuar_spawns_alineados(frame, refs, indices):
    """{indice: puntaje} de las referencias `indices` tras localizar la imagen dentro del cuadro.
    Primero se localizan todas (barato) y solo se puntúan a fondo las que realmente se parecen."""
    piramide = preparar_piramide_live(frame)
    candidatas = []
    for i in indices:
        for ali in refs[i].get("align", ()):
            ajuste = _mejor_ajuste(piramide, ali)
            if ajuste is not None:
                candidatas.append((ajuste[0], i, ajuste))
    if not candidatas:
        return {}
    candidatas.sort(key=lambda c: c[0], reverse=True)
    corte = candidatas[0][0] - 0.15
    out, hechas = {}, 0
    for corr, i, ajuste in candidatas:
        if corr < corte or hechas >= 3:
            break
        crop = _recorte_alineado(frame, ajuste)
        if crop is None:
            continue
        hechas += 1
        out[i] = max(out.get(i, 0.0), comparar_spawns(preparar_busqueda_live(crop), refs[i]["zones"]))
    return out


def detectar_carga_mapa(bgr, loading_tpl):
    """Busca la etiqueta LOADING en la franja inferior central de la pantalla."""
    if bgr is None or loading_tpl is None or loading_tpl.size == 0:
        return False, 0.0
    try:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
        if gray.shape[1] != 1359 or gray.shape[0] != 767:
            gray = cv2.resize(gray, (1359, 767), interpolation=cv2.INTER_AREA)
        # LOADING aparece abajo y centrado en todos los mapas; una ROI más ancha absorbe
        # cambios de resolución, escala de UI y pequeños desplazamientos.
        roi = gray[int(767 * 0.62):int(767 * 0.995), int(1359 * 0.18):int(1359 * 0.82)]
        th, tw = loading_tpl.shape[:2]
        mejor = 0.0
        for escala in (0.50, 0.60, 0.70, 0.80, 0.90, 1.0, 1.10, 1.25, 1.40, 1.60):
            nw, nh = int(round(tw * escala)), int(round(th * escala))
            if nw < 12 or nh < 8 or nh > roi.shape[0] or nw > roi.shape[1]:
                continue
            tpl = loading_tpl if escala == 1.0 else cv2.resize(
                loading_tpl, (nw, nh),
                interpolation=cv2.INTER_AREA if escala < 1.0 else cv2.INTER_CUBIC
            )
            res = cv2.matchTemplate(roi, tpl, cv2.TM_CCOEFF_NORMED)
            mejor = max(mejor, float(cv2.minMaxLoc(res)[1]))
        # Segunda pasada por bordes: mantiene la forma de las letras cuando cambia el fondo.
        tpl_edges = cv2.Canny(loading_tpl, 45, 130)
        roi_edges = cv2.Canny(roi, 45, 130)
        for escala in (0.60, 0.75, 0.90, 1.0, 1.15, 1.35, 1.55):
            nw, nh = int(round(tw * escala)), int(round(th * escala))
            if nw < 12 or nh < 8 or nh > roi_edges.shape[0] or nw > roi_edges.shape[1]:
                continue
            tpl = tpl_edges if escala == 1.0 else cv2.resize(
                tpl_edges, (nw, nh), interpolation=cv2.INTER_AREA if escala < 1.0 else cv2.INTER_CUBIC)
            res = cv2.matchTemplate(roi_edges, tpl, cv2.TM_CCOEFF_NORMED)
            mejor = max(mejor, float(cv2.minMaxLoc(res)[1]))
        return mejor >= 0.66, mejor
    except cv2.error as exc:
        LOG.debug("Detector LOADING: %s", exc)
        return False, 0.0


def _buscar_plantilla_retry(roi, tpl, x1, y1, scales, threshold):
    th, tw = tpl.shape[:2]
    mejor_mx = -1.0
    mejor_box = None
    for escala in scales:
        nw = int(round(tw * escala))
        nh = int(round(th * escala))
        if nw < 12 or nh < 8 or nh > roi.shape[0] or nw > roi.shape[1]:
            continue
        tpl_s = tpl if escala == 1.0 else cv2.resize(
            tpl, (nw, nh),
            interpolation=cv2.INTER_AREA if escala < 1.0 else cv2.INTER_LINEAR,
        )
        res = np.nan_to_num(cv2.matchTemplate(roi, tpl_s, cv2.TM_CCOEFF_NORMED), nan=0.0, posinf=0.0, neginf=0.0)
        _, mx, _, loc = cv2.minMaxLoc(res)
        if mx > mejor_mx:
            mejor_mx = float(mx)
            mejor_box = (loc[0], loc[1], nw, nh)
    if mejor_box is not None and mejor_mx >= threshold:
        bx, by, bw, bh = mejor_box
        return x1 + bx + bw // 2, y1 + by + bh // 2, mejor_mx
    return None


def _extraer_candidatos_retry(mask, width, height):
    contornos, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    botones = []
    for cnt in contornos:
        bx, by, bw, bh = cv2.boundingRect(cnt)
        if bw < width * 0.045 or bw > width * 0.24:
            continue
        if bh < height * 0.018 or bh > height * 0.10:
            continue
        aspecto = bw / float(max(1, bh))
        if 1.8 <= aspecto <= 7.0:
            botones.append((bx, by, bw, bh))
    return botones


def detectar_boton_retry(bgr, retry_tpl=None):
    """
    Detecta la pantalla 'MISSION FAILED' y devuelve (cx, cy, confianza) del botón RETRY (0/1).
    Prioriza la plantilla retry.png de spawns/ o indicadores/ (gris + bordes Canny multi-escala)
    y usa color/geometría por filas como respaldo.
    """
    if bgr is None or bgr.size == 0 or bgr.ndim < 2:
        return None
    H, W = bgr.shape[:2]
    if retry_tpl is not None and retry_tpl.size > 0:
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
        tpl_gray = cv2.cvtColor(retry_tpl, cv2.COLOR_BGR2GRAY) if retry_tpl.ndim == 3 else retry_tpl
        x1, x2 = int(W * 0.12), int(W * 0.88)
        y1, y2 = int(H * 0.42), int(H * 0.96)
        roi = gray[y1:y2, x1:x2]
        if roi.size > 0:
            hit = _buscar_plantilla_retry(
                roi, tpl_gray, x1, y1,
                (0.50, 0.58, 0.66, 0.75, 0.85, 0.92, 1.0, 1.08, 1.18, 1.30, 1.45, 1.65),
                0.66,
            )
            if hit is not None:
                return hit
            roi_edges = cv2.GaussianBlur(cv2.Canny(roi, 45, 130), (3, 3), 0)
            tpl_edges = cv2.GaussianBlur(cv2.Canny(tpl_gray, 45, 130), (3, 3), 0)
            hit = _buscar_plantilla_retry(
                roi_edges, tpl_edges, x1, y1,
                (0.55, 0.60, 0.66, 0.72, 0.78, 0.85, 0.92, 1.0, 1.08, 1.16, 1.25, 1.35, 1.45, 1.55, 1.65),
                0.58,
            )
            if hit is not None:
                return hit

    if bgr.ndim != 3:
        return None
    y1, y2 = int(H * 0.48), int(H * 0.95)
    x1, x2 = int(W * 0.15), int(W * 0.88)
    roi = bgr[y1:y2, x1:x2]
    if roi.size == 0:
        return None

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([12, 55, 130]), np.array([36, 255, 255]))
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 5)))
    botones = _extraer_candidatos_retry(closed, W, H)
    if not botones:
        dilated = cv2.dilate(closed, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)), iterations=1)
        botones = _extraer_candidatos_retry(dilated, W, H)
    if not botones:
        return None

    # Agrupar botones por fila para que elementos dorados superiores no rompan la fila inferior.
    botones.sort(key=lambda b: b[1] + b[3] // 2)
    row_tol = max(14, int(H * 0.045))
    rows = []
    for box in botones:
        cy = box[1] + box[3] // 2
        if not rows or abs(cy - (rows[-1][0][1] + rows[-1][0][3] // 2)) > row_tol:
            rows.append([box])
        else:
            rows[-1].append(box)

    for row in reversed(rows):
        if len(row) >= 2:
            row.sort(key=lambda b: b[0])
            rx, ry, rw, rh = row[-1]
            cx, cy = x1 + rx + rw // 2, y1 + ry + rh // 2
            if cx >= W * 0.45:
                return cx, cy, min(0.99, 0.80 + 0.05 * len(row))

    single = [
        b for b in botones
        if W * 0.45 <= x1 + b[0] + b[2] // 2 <= W * 0.85
        and H * 0.55 <= y1 + b[1] + b[3] // 2 <= H * 0.93
    ]
    if single:
        bx, by, bw, bh = max(single, key=lambda b: (b[1] + b[3] // 2, b[0] + b[2] // 2))
        return x1 + bx + bw // 2, y1 + by + bh // 2, 0.74
    return None


def detectar_starting_verde(bgr, retry_xy=None):
    """
    Detecta el cartel verde 'STARTING (Xs)' que aparece en el lugar del botón RETRY
    cuando el clic ya fue aceptado por el servidor/juego.
    """
    H, W = bgr.shape[:2]
    if retry_xy is not None:
        rx, ry = int(retry_xy[0]), int(retry_xy[1])
        x1 = max(0, rx - int(W * 0.14))
        x2 = min(W, rx + int(W * 0.14))
        y1 = max(0, ry - int(H * 0.13))
        y2 = min(H, ry + int(H * 0.045))   # el cartel verde reemplaza al botón RETRY: incluye su propia fila
    else:
        x1, x2 = int(W * 0.48), int(W * 0.74)
        y1, y2 = int(H * 0.58), int(H * 0.78)

    roi = bgr[y1:y2, x1:x2]
    if roi.size == 0:
        return False

    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    # Verde brillante del texto 'STARTING (Xs)' (H: 38..85, S >= 110, V >= 130)
    mask = cv2.inRange(hsv, np.array([38, 110, 130]), np.array([85, 255, 255]))
    pix_verdes = int(np.count_nonzero(mask))
    if pix_verdes < max(18, int(roi.shape[0] * roi.shape[1] * 0.008)):
        return False

    # Verificar que los píxeles verdes estén agrupados horizontalmente como texto (ancho > alto)
    ys, xs = np.where(mask > 0)
    bw = int(xs.max() - xs.min() + 1)
    bh = int(ys.max() - ys.min() + 1)
    return bw >= max(16, int(bh * 1.4)) and bh >= 5



# ---------------- Contadores automáticos
def _leer_gris(ruta):
    try:
        return cv2.imdecode(np.fromfile(ruta, np.uint8), cv2.IMREAD_GRAYSCALE)
    except (OSError, cv2.error):
        return None


def cargar_plantillas_contadores(carpeta):
    out = {}
    if not os.path.isdir(carpeta):
        return out
    for arch in sorted(os.listdir(carpeta)):
        base, ext = os.path.splitext(arch)
        if ext.lower() not in IMG_EXTS:
            continue
        for clave, pref in CONT_PREFIJOS.items():
            if clave == "games":  # las partidas las cuenta el motor, no una plantilla
                continue
            if base.lower().startswith(pref):
                ruta = os.path.join(carpeta, arch)
                img = _leer_gris(ruta)
                color = None
                es_color = clave == "fragments" or clave.endswith("_fragments")
                if es_color:
                    try:
                        color = cv2.imdecode(np.fromfile(ruta, np.uint8), cv2.IMREAD_COLOR)
                    except (OSError, cv2.error):
                        color = None
                if (img is not None and img.shape[0] >= 8 and img.shape[1] >= 8
                        and (not es_color or color is not None)):
                    h, w = img.shape[:2]
                    if clave == "scrolls":
                        # El tamaño del icono cambia con la resolución y la escala del HUD.
                        tamanos = (12, 16, 20, 24, 28, 32, 36, 40, 48, 56, 64, 72)
                    elif es_color:
                        tamanos = (12, 16, 20, 24, 28, 32, 33, 40, 48)
                    else:
                        tamanos = (24, 32, 40, 48, 56, 64, 72)
                    # El fragmento divino conserva también el color, para distinguirlo de estrellas legendarias.
                    for side in tamanos:
                        esc = side / float(max(h, w))
                        nw, nh = max(8, int(round(w * esc))), max(8, int(round(h * esc)))
                        interp = cv2.INTER_AREA if esc < 1.0 else cv2.INTER_CUBIC
                        gris_tpl = cv2.resize(img, (nw, nh), interpolation=interp)
                        if es_color:
                            color_tpl = cv2.resize(color, (nw, nh), interpolation=interp)
                            out.setdefault(clave, []).append((gris_tpl, color_tpl))
                        else:
                            out.setdefault(clave, []).append(gris_tpl)
                break
    return out
