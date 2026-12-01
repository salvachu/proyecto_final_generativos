"""Presentación del estado de la V5 con sprites de Prince of Persia."""

from dataclasses import replace
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw

from dinamica import MundoDinamico, duracion
from niveles import MOTOR, Frame, action_mask


@lru_cache(maxsize=160)
def sprite(grupo, numero, espejo=False):
    with Image.open(MOTOR / "data" / grupo / f"res{numero}.png") as png:
        if grupo == "GUARD":
            paleta = (MOTOR / "data/PRINCE/res10.bin").read_bytes()[48:96]
            png.putpalette([v * 255 // 63 for v in paleta] + [0] * 720)
            png.info["transparency"] = 0
        im = png.convert("RGBA")
    return im.transpose(Image.Transpose.FLIP_LEFT_RIGHT) if espejo else im


def estampar(im, grupo, indice, x, base, espejo=False):
    figura = sprite(grupo, indice, espejo)
    im.paste(figura, (x, base - figura.height), figura)


class JuegoV5:
    def __init__(self, mapa):
        self.mundo = MundoDinamico(mapa)
        self.estado = self.anterior = self.mundo.inicial
        self.fase = self.pendientes = self.ultimo_mask = self.indice = 0
        self.intervalo = 1
        self.destinos = {}
        self.fondos = {}
        self.process = False

    def __enter__(self):
        self.process = True
        self.frame = self.fotograma(0)
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.process = False
        self.fondos.clear()

    def fondo(self, sala):
        e = self.estado
        clave = sala, e.espada, e.losa_rota, e.abiertas, e.pocion
        if clave in self.fondos:
            return self.fondos[clave]
        im = Image.new("RGB", (320, 200), (8, 11, 17))
        d = ImageDraw.Draw(im)
        rx, ry = self.mundo.plano[sala]
        for f in range(3):
            for c in range(10):
                x, b = c * 32, (f + 1) * 63
                gx, gy = (rx - 1) * 10 + c, (ry - 1) * 3 + f
                t = self.mundo.tile(gx, gy, e)
                if t == 20:
                    d.rectangle((x, b - 63, x + 31, b - 1), fill="#435361")
                    estampar(im, "VDUNGEON", (364, 366, 368, 370)[(gx + gy) % 4], x, b)
                    continue
                if (gx + gy * 3) % 5 == 0:
                    estampar(im, "VDUNGEON", 324, x, b - 24)
                if t == 0:
                    continue
                d.rectangle((x, b - 6, x + 31, b - 1), fill="#405365")
                d.line((x + 1, b - 6, x + 30, b - 6), fill="#687c8e")
                if t in (11, 14):
                    estampar(im, "VDUNGEON", 300, x, b)
                if t == 3:
                    estampar(im, "VDUNGEON", 287, x + 8, b - 2)
                elif t == 19:
                    d.rectangle((x + 16, b - 44, x + 18, b - 27), fill="#995e28")
                    d.polygon(
                        [
                            (x + 13, b - 43),
                            (x + 17, b - 55),
                            (x + 21, b - 44),
                            (x + 17, b - 39),
                        ],
                        fill="#ffac33",
                    )
                elif t == 16:
                    estampar(im, "VDUNGEON", 326, x + 16, b - 5)
                    if e.abiertas & 2:
                        estampar(im, "VDUNGEON", 344, x + 15, b - 5)
                elif t == 4:
                    largo = 9 if e.abiertas & 4 else 57
                    for dx in range(2, 31, 6):
                        d.line(
                            (x + dx, b - 62, x + dx, b - 62 + largo),
                            fill="#8799ab",
                            width=2,
                        )
                elif t == 15:
                    d.line((x + 4, b - 4, x + 28, b - 4), fill="#c1a47b", width=2)
                elif t == 2:
                    estampar(im, "VDUNGEON", 329, x, b - 2)
                elif t == 22:
                    d.line((x + 5, b - 5, x + 25, b - 13), fill="white", width=2)
                    d.line((x + 10, b - 11, x + 13, b - 4), fill="#feb64f", width=2)
                elif t == 10:
                    d.rectangle((x + 14, b - 18, x + 17, b - 11), fill="#d9edff")
                    d.ellipse(
                        (x + 11, b - 13, x + 20, b - 4),
                        fill="#bd323c",
                        outline="#eaccc2",
                    )
        d.rectangle((0, 189, 319, 199), fill="black")
        self.fondos[clave] = im
        return im

    def fotograma(self, mask):
        e, a = self.estado, self.anterior
        sala = self.mundo.sala(e.x, e.y)
        self.destinos[sala] = (e.x, e.y)
        rx, ry = self.mundo.plano[sala]
        t = (
            self.fase / self.intervalo
            if self.mundo.sala(a.x, a.y) == sala and e.vida and not e.salida
            else 1
        )
        px = round((a.x + (e.x - a.x) * t - (rx - 1) * 10) * 32) + 16
        py = round((a.y + (e.y - a.y) * t - (ry - 1) * 3 + 1) * 63) - 4
        im = self.fondo(sala).copy()
        d = ImageDraw.Draw(im)
        if self.mundo.sala(e.guardia_x, self.mundo.guardia_y) == sala:
            gx = (
                round(
                    (a.guardia_x + (e.guardia_x - a.guardia_x) * t - (rx - 1) * 10) * 32
                )
                + 16
            )
            gy = (self.mundo.guardia_y % 3 + 1) * 63 - 4
            signo = 1 if gx < px else -1
            guardia = (
                784 if not e.vida_guardia else 756 if e.espera_guardia >= 2 else 753
            )
            estampar(im, "GUARD", guardia, gx - 14, gy, signo > 0)
            if e.vida_guardia:
                d.line(
                    (gx + signo * 6, gy - 17, gx + signo * 24, gy - 22), fill="#d8dbef"
                )
        pose = 401
        if not e.vida:
            pose = 478
        elif e.y != a.y:
            pose = 435
        elif mask & 8:
            pose = 430
        elif e.x != a.x:
            pose = 404 + self.indice % 8
        fig = sprite("KID", pose, e.direccion > 0)
        im.paste(fig, (px - fig.width // 2, py - fig.height), fig)
        if e.espada and e.vida:
            d.line(
                (
                    px + 5 * e.direccion,
                    py - 17,
                    px + (25 if mask & 16 else 17) * e.direccion,
                    py - (34 if mask & 4 else 22),
                ),
                fill="#f4edda",
                width=2,
            )
        for i in range(3):
            x = 3 + i * 10
            d.polygon(
                [(x, 191), (x + 7, 194), (x, 198)],
                fill="#e63233" if i < e.vida else "#54272e",
            )
        fin = "death" if not e.vida else "level_complete" if e.salida else "playing"
        estado = (
            1,
            sala,
            66 + 14 * (e.x % 10),
            55 + 63 * (e.y % 3),
            0 if e.direccion > 0 else -1,
            e.vida,
            pose - 400,
            2 if e.espada else 0,
        )
        return Frame(self.indice, mask, 5, 5, fin, estado, np.asarray(im), sala)

    def step(self, buttons):
        if self.frame.end != "playing":
            raise ValueError("Este intento ya terminó.")
        mask = action_mask(buttons)
        if self.fase == 0 or self.fase == self.intervalo:
            accion = mask | self.pendientes
            self.anterior = self.estado
            self.estado = self.mundo.paso(self.estado, accion)
            self.intervalo = duracion(self.anterior, self.estado, accion)
            self.fase = 1
            self.pendientes = 0
        else:
            self.pendientes |= mask & ~self.ultimo_mask
            self.fase += 1
        self.ultimo_mask = mask
        self.indice += 1
        self.frame = self.fotograma(mask)
        return self.frame

    def travel(self, sala, *, legacy=False):
        if self.frame.end != "playing":
            raise ValueError("Reintenta desde la entrada para viajar.")
        # La biblioteca también recuerda salas descubiertas en intentos anteriores.
        rx, ry = self.mundo.plano[sala]
        candidatos = [self.destinos[sala]] if sala in self.destinos else []
        candidatos.extend(
            ((rx - 1) * 10 + c, (ry - 1) * 3 + f)
            for f in range(3)
            for c in (4, 5, 3, 6, 2, 7, 1, 8, 0, 9)
        )
        for x, y in candidatos:
            if self.mundo.tile(x, y, self.estado) not in (0, 2, 4, 11, 20):
                self.estado = replace(self.estado, x=x, y=y, caida=0)
                break
        self.anterior = self.estado
        self.pendientes = self.ultimo_mask = self.fase = 0
        self.indice += 1
        self.frame = self.fotograma(64 + sala)
        return self.frame
