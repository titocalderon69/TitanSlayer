# -*- coding: utf-8 -*-
"""Captura del monitor principal. Las ventanas propias se tapan antes de analizar el cuadro."""
import cv2
import mss
import numpy as np


class ScreenCapture:
    """Usar como contexto y desde un solo hilo (mss no se comparte entre hilos)."""

    def __init__(self, exclusions=lambda: ()):
        self.exclusions = exclusions
        self._sct = None
        self.left = self.top = 0

    def __enter__(self):
        self._sct = mss.mss()
        monitors = self._sct.monitors
        self.monitor = next((m for m in monitors[1:] if m["left"] == 0 and m["top"] == 0),
                            monitors[1] if len(monitors) > 1 else monitors[0])
        self.left, self.top = self.monitor["left"], self.monitor["top"]
        return self

    def __exit__(self, *_error):
        self._sct.close()
        self._sct = None

    def grab(self):
        frame = cv2.cvtColor(np.asarray(self._sct.grab(self.monitor)), cv2.COLOR_BGRA2BGR)
        return mask_rectangles(frame, self.exclusions(), (self.left, self.top))


def mask_rectangles(frame, rectangles, origin=(0, 0)):
    height, width = frame.shape[:2]
    for x0, y0, x1, y1 in rectangles:
        x0, x1 = (min(width, max(0, v - origin[0])) for v in (x0, x1))
        y0, y1 = (min(height, max(0, v - origin[1])) for v in (y0, y1))
        frame[y0:y1, x0:x1] = 0
    return frame
