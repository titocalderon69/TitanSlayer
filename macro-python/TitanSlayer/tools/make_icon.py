# -*- coding: utf-8 -*-
"""Genera assets/titanslayer.ico (borgoña y dorado) con Pillow."""
import os

from PIL import Image, ImageDraw

SIZE = 512
image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
draw = ImageDraw.Draw(image)
gold, light, wine = (212, 175, 55, 255), (240, 206, 105, 255), (58, 18, 32, 255)
shield = [(256, 16), (464, 92), (436, 340), (256, 496), (76, 340), (48, 92)]
draw.polygon(shield, fill=wine)
draw.line(shield + [shield[0], shield[1]], fill=gold, width=22, joint="curve")
for mirror in (False, True):
    def side(points):
        return [(SIZE - x, y) if mirror else (x, y) for x, y in points]
    draw.polygon(side([(130, 120), (170, 112), (300, 318), (272, 342)]), fill=light)   # hoja
    draw.line(side([(250, 348), (326, 298)]), fill=gold, width=22)                     # guarda
    draw.line(side([(292, 330), (338, 396)]), fill=gold, width=30)                     # mango

target = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "titanslayer.ico")
os.makedirs(os.path.dirname(target), exist_ok=True)
image.save(target, sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
print("Ícono generado:", target)
