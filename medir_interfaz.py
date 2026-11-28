"""Mide cien pasos de la interfaz Tk en una partida temporal del nivel original."""

import tempfile
import tkinter as tk
from pathlib import Path
from time import perf_counter

import numpy as np

from explorar import Explorador
from partidas import huella


def main():
    with tempfile.TemporaryDirectory() as carpeta:
        root = tk.Tk()
        app = Explorador(root, Path(carpeta))
        inicios, periodos = [], []
        paso = app.partida.paso

        def medir(_botones):
            inicios.append(perf_counter())
            i = len(inicios)
            frame = paso(2 if 15 <= i < 36 or 50 <= i < 65 else 0)
            periodos.append(frame.next_ticks / 60)
            if i == 100:
                root.after_idle(root.quit)
            return frame

        try:
            root.update()
            app.partida.paso = medir
            app.iniciar()
            root.after(30_000, root.quit)
            root.mainloop()
            if len(inicios) != 100:
                raise RuntimeError("Medición interrumpida antes del paso 100.")
            intervalos = 1000 * np.diff(inicios)
            print(f"Objetivo del motor: {1000 * np.mean(periodos[:-1]):.2f} ms")
            print(f"Intervalo medio: {intervalos.mean():.2f} ms")
            print(f"Percentil 95: {np.percentile(intervalos, 95):.2f} ms")
            print("Firma final:", huella(app.partida.game.frame))
        finally:
            app.cerrar()


if __name__ == "__main__":
    main()
