# -*- coding: utf-8 -*-
"""Lenguaje de rutas: validación y ejecución interrumpible."""
from .inputs import VK_MAP, normalize_key

HELP = ("hold w 2 · down w · up w · press space · wait 0.5 · move x y seg · rel dx dy seg · "
        "click x y · rclick x y · mousedown boton x y · mouseup boton")

# comando: (argumentos mínimos, tipos)
COMMANDS = {
    "hold": (2, "kf"), "down": (1, "k"), "up": (1, "k"), "press": (1, "k"), "wait": (1, "f"),
    "move": (2, "fff"), "rel": (2, "fff"), "click": (2, "ff"), "rclick": (2, "ff"),
    "mousedown": (1, "bff"), "mouseup": (1, "b"),
}


def parse(text, reserved=()):
    """Devuelve (comandos, errores). Una línea inválida no se ejecuta."""
    commands, errors = [], []
    for number, line in enumerate(str(text).splitlines(), 1):
        parts = line.strip().lower().split()
        if not parts or parts[0].startswith("#"):
            continue
        name, args = parts[0], parts[1:]
        if name not in COMMANDS:
            errors.append(f"Línea {number}: comando desconocido '{name}'.")
            continue
        minimum, kinds = COMMANDS[name]
        if not minimum <= len(args) <= len(kinds):
            errors.append(f"Línea {number}: '{name}' tiene una cantidad de datos incorrecta.")
            continue
        try:
            values = []
            for index, (kind, raw) in enumerate(zip(kinds, args)):
                if kind == "f":
                    value = float(raw)
                    if value != value or abs(value) > 100000:
                        raise ValueError
                    is_duration = (
                        name == "wait"
                        or (name == "hold" and index == 1)
                        or (name in ("move", "rel") and index == 2)
                    )
                    if is_duration and value < 0:
                        raise ValueError
                elif kind == "k":
                    raw = normalize_key(raw)
                    if raw not in VK_MAP and len(raw) != 1:
                        raise ValueError
                    if raw in reserved:
                        errors.append(f"Línea {number}: '{raw}' es un atajo de TitanSlayer.")
                        raise KeyError
                    value = raw
                else:
                    if raw not in ("left", "right", "middle"):
                        raise ValueError
                    value = raw
                values.append(value)
        except ValueError:
            errors.append(f"Línea {number}: dato inválido en '{line.strip()}'.")
            continue
        except KeyError:
            continue
        commands.append((name, values))
    return commands, errors


def move_to(x, y, inputs, wait):
    current_x, current_y = inputs.backend.cursor()
    dx, dy = int(x) - current_x, int(y) - current_y
    if not dx and not dy:
        return False
    if abs(dx) > 450 or abs(dy) > 450:
        for step in range(1, 7):
            inputs.move_abs(current_x + dx * step / 6, current_y + dy * step / 6)
            if wait(0.008):
                return True
        return False
    return move_relative(dx, dy, inputs, wait, steps=4)


def move_relative(dx, dy, inputs, wait, steps=3):
    dx, dy = int(dx), int(dy)
    distance = max(abs(dx), abs(dy))
    if not distance:
        return False
    if distance <= 6:
        inputs.move_rel(dx, dy)
        return False
    steps = min(steps, max(2, distance // 4))
    sent_x = sent_y = 0
    for step in range(1, steps + 1):
        next_x, next_y = round(dx * step / steps), round(dy * step / steps)
        inputs.move_rel(next_x - sent_x, next_y - sent_y)
        sent_x, sent_y = next_x, next_y
        if wait(0.004):
            return True
    return False


def click(x, y, button, inputs, wait):
    if x is not None:
        if move_to(x, y, inputs, wait):
            return
        inputs.move_abs(x, y)
        if wait(0.10):
            return
    inputs.down("button", button)
    try:
        wait(0.08)
    finally:
        inputs.up("button", button)


def run(commands, inputs, stop, wait):
    """Ejecuta comandos ya validados. `wait(s)` respeta la pausa y devuelve True al detener."""
    previous = None
    try:
        for name, args in commands:
            if wait(0):
                return
            if name in ("hold", "press"):
                inputs.down("key", args[0])
                try:
                    wait(max(0.0, args[1]) if name == "hold" else 0.04)
                finally:
                    inputs.up("key", args[0])
            elif name == "down":
                inputs.down("key", args[0])
            elif name == "up":
                inputs.up("key", args[0])
            elif name == "wait":
                wait(max(0.0, args[0]))
            elif name in ("move", "rel"):
                if len(args) > 2 and args[2] > 0 and wait(args[2]):
                    return
                if name == "rel":
                    move_relative(args[0], args[1], inputs, wait)
                else:
                    target = int(args[0]), int(args[1])
                    if previous is None:
                        move_to(*target, inputs, wait)
                    else:
                        move_relative(target[0] - previous[0], target[1] - previous[1], inputs, wait)
                    previous = target
            elif name in ("click", "rclick"):
                previous = int(args[0]), int(args[1])
                click(*previous, "right" if name == "rclick" else "left", inputs, wait)
            elif name == "mousedown":
                if len(args) == 3:
                    previous = int(args[1]), int(args[2])
                    move_to(*previous, inputs, wait)
                inputs.down("button", args[0])
            elif name == "mouseup":
                inputs.up("button", args[0])
            if stop.is_set():
                return
    finally:
        inputs.release_all()
