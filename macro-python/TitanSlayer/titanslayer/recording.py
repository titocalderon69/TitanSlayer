# -*- coding: utf-8 -*-
"""Conversión de eventos grabados (teclado y mouse) al guion de texto de una ruta."""
CLICK_MAX = 0.6


def construir_script(eventos, pos_inicial=None):
    eventos = sorted(eventos, key=lambda e: e[0])
    if not eventos:
        return ""
    if pos_inicial:
        eventos.insert(0, (eventos[0][0] - 0.001, "move", pos_inicial))
    lineas = []
    cursor = eventos[0][0]
    i = 0
    while i < len(eventos):
        t, tipo, arg = eventos[i]
        hueco = max(0.0, t - cursor)
        if tipo == "move":
            lineas.append(f"move {arg[0]} {arg[1]} {hueco:.3f}")
            cursor = t
            i += 1
            continue
        if hueco >= 0.02:
            lineas.append(f"wait {hueco:.3f}")
        if tipo == "kd":
            if i + 1 < len(eventos) and eventos[i + 1][1] == "ku" and eventos[i + 1][2] == arg:
                dur = eventos[i + 1][0] - t
                lineas.append(f"hold {arg} {dur:.3f}")
                cursor = eventos[i + 1][0]
                i += 2
                continue
            lineas.append(f"down {arg}")
        elif tipo == "ku":
            lineas.append(f"up {arg}")
        elif tipo == "bd":
            boton, x, y = arg
            sig = eventos[i + 1] if i + 1 < len(eventos) else None
            if sig and sig[1] == "bu" and sig[2] == boton and sig[0] - t < CLICK_MAX and boton in ("left", "right"):
                lineas.append(f"{'click' if boton == 'left' else 'rclick'} {x} {y}")
                cursor = sig[0]
                i += 2
                continue
            lineas.append(f"mousedown {boton} {x} {y}")
        elif tipo == "bu":
            lineas.append(f"mouseup {arg}")
        cursor = t
        i += 1
    return "\n".join(lineas)
