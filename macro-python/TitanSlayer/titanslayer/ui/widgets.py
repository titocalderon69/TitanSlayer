# -*- coding: utf-8 -*-
"""Controles reutilizables."""
import tkinter as tk

import cv2
import numpy as np

from . import theme as t


def label(parent, text="", size=12, weight="normal", fg=t.TEXT, bg=None, **options):
    return tk.Label(parent, text=text, font=t.font(size, weight), fg=fg, bg=bg or parent["bg"], **options)


def card(parent, bg=t.CARD):
    return tk.Frame(parent, bg=bg, highlightthickness=1, highlightbackground=t.BORDER, highlightcolor=t.BORDER)


class Button(tk.Button):
    STYLES = {"normal": (t.CARD_ALT, t.TEXT, "#47202D"), "gold": (t.GOLD, "#1A1206", t.GOLD_LIGHT),
              "green": ("#1F6A41", t.TEXT, "#278453"), "red": ("#6B1426", t.TEXT, "#8A1C33"),
              "amber": ("#7A6220", t.TEXT, "#95782A"), "ghost": (t.SIDEBAR, t.TEXT, t.CARD_ALT)}

    def __init__(self, parent, text, command=None, style="normal", size=12, padx=10, pady=4, **options):
        self.background, foreground, self.hover = self.STYLES[style]
        super().__init__(parent, text=text, command=command, font=t.font(size, "bold"), bg=self.background,
                         fg=foreground, activebackground=self.hover, activeforeground=foreground,
                         disabledforeground="#6E5A61", relief="flat", bd=0, padx=t.px(padx), pady=t.px(pady),
                         highlightthickness=1, highlightbackground=t.BORDER, highlightcolor=t.GOLD,
                         cursor="hand2", **options)
        self.foreground = foreground
        self.bind("<Enter>", lambda _e: self._hover(True), add="+")
        self.bind("<Leave>", lambda _e: self._hover(False), add="+")

    def _hover(self, inside):
        if str(self["state"]) != "disabled":
            self.config(bg=self.hover if inside else self.background,
                        highlightbackground=t.GOLD if inside else t.BORDER)

    def enable(self, enabled):
        state = "normal" if enabled else "disabled"
        if str(self["state"]) != state:
            self.config(state=state, cursor="hand2" if enabled else "arrow",
                        bg=self.background if enabled else t.CARD, highlightbackground=t.BORDER)


class Tooltip:
    def __init__(self, widget, text):
        self.widget, self.text, self.window, self.job = widget, text, None, None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def _schedule(self, _event=None):
        self.hide()
        self.job = self.widget.after(450, self._show)

    def _show(self):
        text = self.text() if callable(self.text) else self.text
        self.window = popup(self.widget, text, self.widget.winfo_rootx() + t.px(8),
                            self.widget.winfo_rooty() + self.widget.winfo_height() + t.px(4))

    def hide(self, _event=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.window:
            self.window.destroy()
            self.window = None


def popup(master, text, x, y):
    window = tk.Toplevel(master)
    window.overrideredirect(True)
    window.attributes("-topmost", True)
    tk.Label(window, text=text, font=t.font(11), bg=t.SIDEBAR, fg=t.TEXT, padx=t.px(7), pady=t.px(4),
             highlightthickness=1, highlightbackground=t.GOLD, justify="left", wraplength=t.px(300)).pack()
    window.geometry(f"+{x}+{y}")
    return window


class Slider(tk.Frame):
    def __init__(self, parent, low, high, value, suffix, on_change, step=1, width=130,
                 formatter=None, text_width=6):
        super().__init__(parent, bg=parent["bg"])
        self.low, self.high, self.step, self.suffix, self.on_change = low, high, step, suffix, on_change
        self.formatter = formatter
        self.width = t.px(width)
        self.canvas = tk.Canvas(self, width=self.width, height=t.px(18), bg=parent["bg"],
                                highlightthickness=0, cursor="hand2")
        self.canvas.pack(side="left")
        self.text = label(self, size=11, weight="bold", width=text_width,
                          anchor="w" if formatter else "e")
        self.text.pack(side="left", padx=(t.px(4), 0) if formatter else 0)
        self.value = value
        self.canvas.bind("<Button-1>", self._drag)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: self.on_change(self.value))
        self._draw()

    def _drag(self, event):
        pad = t.px(8)
        fraction = min(1.0, max(0.0, (event.x - pad) / (self.width - 2 * pad)))
        steps = round(fraction * (self.high - self.low) / self.step)
        self.value = round(self.low + steps * self.step, 2)
        self._draw()

    def _draw(self):
        pad, y, r = t.px(8), t.px(9), t.px(6)
        x = pad + (self.value - self.low) / (self.high - self.low) * (self.width - 2 * pad)
        self.canvas.delete("all")
        self.canvas.create_line(pad, y, self.width - pad, y, fill=t.BORDER, width=t.px(3), capstyle="round")
        self.canvas.create_line(pad, y, x, y, fill=t.GOLD, width=t.px(3), capstyle="round")
        self.canvas.create_oval(x - r, y - r, x + r, y + r, fill=t.GOLD_LIGHT, outline=t.BG)
        text = self.formatter(self.value) if self.formatter else f"{self.value:g}{self.suffix}"
        self.text.config(text=text)


def checkbox(parent, text, variable, command):
    return tk.Checkbutton(parent, text=text, variable=variable, command=command, font=t.font(11), bg=parent["bg"],
                          fg=t.TEXT, activebackground=parent["bg"], activeforeground=t.GOLD_LIGHT,
                          selectcolor=t.CARD_ALT, highlightthickness=0, bd=0, anchor="w", cursor="hand2")


def smooth_curve(points, samples=24):
    """Curva cúbica monótona: pasa por cada punto sin inventar picos entre ellos."""
    if len(points) < 3:
        return list(points)
    slopes = [(y1 - y0) / (x1 - x0) for (x0, y0), (x1, y1) in zip(points, points[1:])]
    tangents = [slopes[0]]
    for before, after in zip(slopes, slopes[1:]):
        tangents.append(0.0 if before * after <= 0 else 2 * before * after / (before + after))
    tangents.append(slopes[-1])
    curve = []
    for index, ((x0, y0), (x1, y1)) in enumerate(zip(points, points[1:])):
        width = x1 - x0
        for step in range(samples):
            u = step / samples
            y = ((2 * u**3 - 3 * u**2 + 1) * y0 + (u**3 - 2 * u**2 + u) * width * tangents[index]
                 + (-2 * u**3 + 3 * u**2) * y1 + (u**3 - u**2) * width * tangents[index + 1])
            curve.append((x0 + width * u, y))
    curve.append(points[-1])
    return curve


def scale_range(values):
    """Límites redondos alrededor de los datos (mínimo 10 s de rango)."""
    low, high = min(values), max(values)
    step = next((s for s in (5, 10, 15, 30, 60, 120, 300, 600) if (high - low) / s <= 4), 1800)
    bottom = max(0, int(low // step) * step)
    top = int(-(-high // step)) * step
    if top - bottom < 2 * step:
        top = bottom + 2 * step
        if bottom >= step and high <= bottom:
            bottom, top = bottom - step, top - step
    return bottom, top


def _bgr(color):
    return tuple(int(color[i:i + 2], 16) for i in (5, 3, 1))


class RunChart(tk.Canvas):
    """Línea suave con un punto por partida, mediana punteada y detalle al pasar el mouse."""

    SCALE = 3   # se dibuja al triple y se reduce: Tk no suaviza bordes por sí mismo

    def __init__(self, parent):
        super().__init__(parent, bg=t.CARD, highlightthickness=0, height=t.px(60))
        self.runs, self.points, self.tip, self.hovered, self.image = [], [], None, None, None
        self.bind("<Configure>", lambda _e: self.draw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda _e: self._hide())

    def set_data(self, runs):
        if runs != self.runs:
            self.runs = list(runs)
            self.draw()

    def draw(self):
        self._hide()
        self.delete("all")
        self.points = []
        width, height = self.winfo_width(), self.winfo_height()
        visible = self.runs[-30:]
        if not visible or width < t.px(80) or height < t.px(30):
            self.create_text(width / 2, height / 2, fill=t.MUTED, font=t.font(11),
                             text="Las duraciones aparecen al terminar tu primera partida")
            return
        left, right, top, bottom = t.px(42), width - t.px(12), t.px(10), height - t.px(10)
        low, high = scale_range([r["seconds"] for r in visible])

        def y_of(seconds):
            return bottom - (bottom - top) * (seconds - low) / (high - low)

        first = len(self.runs) - len(visible)
        for index, run in enumerate(visible):
            x = (left + right) / 2 if len(visible) == 1 else left + t.px(6) + (
                right - left - t.px(12)) * index / (len(visible) - 1)
            result = {"win": "Victoria", "loss": "Derrota"}.get(run["outcome"], "Sin resultado")
            self.points.append((x, y_of(run["seconds"]), run["outcome"],
                                f"Partida {first + index + 1} · {mmss(run['seconds'])} · {result}"))
        self.image = self._render(width, height, left, right, (top, (top + bottom) / 2, bottom),
                                  y_of(median(self.runs)))
        self.create_image(0, 0, image=self.image, anchor="nw")
        for seconds, y in ((high, top), ((high + low) / 2, (top + bottom) / 2), (low, bottom)):
            self.create_text(left - t.px(6), y, anchor="e", text=mmss(seconds), fill=t.MUTED, font=t.font(9))

    def _render(self, width, height, left, right, grid, middle):
        k = self.SCALE
        image = np.full((height * k, width * k, 3), _bgr(t.CARD), np.uint8)

        def at(x, y):
            return int(round(x * k)), int(round(y * k))

        for y in grid:
            cv2.line(image, at(left, y), at(right, y), _bgr(t.BORDER), k)
        x = left
        while x < right:
            cv2.line(image, at(x, middle), at(min(right, x + t.px(3)), middle), _bgr(t.GOLD_LIGHT), k, cv2.LINE_AA)
            x += t.px(7)
        if len(self.points) > 1:
            curve = np.array([at(px, py) for px, py in smooth_curve([(p[0], p[1]) for p in self.points])], np.int32)
            cv2.polylines(image, [curve], False, _bgr(t.GOLD), t.px(2) * k, cv2.LINE_AA)
        for px, py, outcome, _tip in self.points:
            color = {"win": t.GREEN, "loss": t.RED}.get(outcome, t.GOLD_LIGHT)
            cv2.circle(image, at(px, py), t.px(4) * k, _bgr(color), -1, cv2.LINE_AA)
        small = cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
        return tk.PhotoImage(master=self, data=cv2.imencode(".png", small)[1].tobytes(), format="png")

    def _motion(self, event):
        found = min(self.points, key=lambda p: abs(p[0] - event.x), default=None)
        if found is None or abs(found[0] - event.x) > t.px(14):
            self._hide()
        elif found != self.hovered:
            self._hide()
            self.hovered = found
            self.tip = popup(self, found[3], event.x_root + t.px(10), event.y_root - t.px(28))

    def _hide(self):
        if self.tip:
            self.tip.destroy()
        self.tip = self.hovered = None


def median(runs):
    values = sorted(r["seconds"] for r in runs)
    if not values:
        return None
    middle = len(values) // 2
    return values[middle] if len(values) % 2 else (values[middle - 1] + values[middle]) / 2


def mmss(seconds):
    minutes, rest = divmod(max(0, int(seconds)), 60)
    return f"{minutes:02d}:{rest:02d}"


def hhmmss(seconds):
    hours, rest = divmod(max(0, int(seconds)), 3600)
    return f"{hours:02d}:{rest // 60:02d}:{rest % 60:02d}"
