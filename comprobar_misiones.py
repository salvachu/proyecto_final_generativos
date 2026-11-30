"""Genera misiones y reproduce la solución guardada en otra sesión de SDLPoP."""

import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from misiones import nueva_mision
from niveles import Game, MotorTemporal, botones
from palacio import posiciones
from salas import GeneradorNeuronal


def probar(seed):
    motor = MotorTemporal()
    try:
        mapa, ruta = nueva_mision(motor, GeneradorNeuronal(), seed)
        plano = posiciones(mapa)
        assert len(set(plano.values())) == len(plano) == mapa[2048]
        for s, (x, y) in plano.items():
            for i, (dx, dy) in enumerate(((-1, 0), (1, 0), (0, -1), (0, 1))):
                vecina = mapa[1952 + 4 * (s - 1) + i]
                if vecina:
                    assert plano[vecina] == (x + dx, y + dy)
                    assert mapa[1952 + 4 * (vecina - 1) + (i ^ 1)] == s
        inicio = plano[mapa[2112]]

        def localizar(t):
            return plano[mapa.index(t, 0, 720) // 30 + 1]

        espada, salida = localizar(22), localizar(16)

        def galeria_inferior(t):
            idx = mapa.index(t, 0, 720)
            s, celda = divmod(idx, 30)
            arriba = mapa[1952 + 4 * s + 2]
            return bool(arriba and mapa[(arriba - 1) * 30 + celda] not in (0, 20))

        cambio_galeria = galeria_inferior(22) != galeria_inferior(16)
        dx, dy = espada[0] - inicio[0], espada[1] - inicio[1]
        assert dx and dy
        assert (dx > 0) == bool(seed % 2) and (dy > 0) == bool(seed % 4 >= 2)
        guardias = [plano[s] for s in plano if mapa[2118 + s] < 30]
        assert len(guardias) == 1
        armado = combate = False
        vistas = set()
        motor.cargar(mapa)
        with Game(motor.ruta, 1, seed) as g:
            for accion in ruta:
                assert g.frame.end == "playing" and accion < 32
                f = g.step(botones(accion))
                armado |= f.state[6] == 229
                combate |= f.state[7] == 2
                vistas.add(f.state[1])
            assert armado and f.end == "level_complete"
        fisica = bytes(1 if t in (3, 14, 19) else t for t in mapa[:720])
        firma = hashlib.sha256(fisica + mapa[1952:2115]).hexdigest()
        return {
            "semilla": seed,
            "inicio": inicio,
            "espada": espada,
            "salida": salida,
            "guardia": guardias[0],
            "salas": len(plano),
            "visitadas": len(vistas),
            "pasos": len(ruta),
            "combate": combate,
            "cambio_galeria": cambio_galeria,
            "terreno": firma,
        }
    finally:
        motor.cerrar()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--desde", type=int, default=89400)
    p.add_argument("--mundos", type=int, default=32)
    p.add_argument("--procesos", type=int, default=3)
    p.add_argument("--salida", type=Path)
    a = p.parse_args()
    with ProcessPoolExecutor(a.procesos) as pool:
        mundos = []
        for mundo in pool.map(probar, range(a.desde, a.desde + a.mundos)):
            mundos.append(mundo)
            print(mundo["semilla"], mundo["pasos"], flush=True)
    sectores = Counter(
        ("derecha" if m["espada"][0] > m["inicio"][0] else "izquierda")
        + (" abajo" if m["espada"][1] > m["inicio"][1] else " arriba")
        for m in mundos
    )
    resultado = {
        "completados": len(mundos),
        "terrenos_distintos": len({m["terreno"] for m in mundos}),
        "sectores": sectores,
        "mundos": mundos,
    }
    if a.salida:
        a.salida.write_text(json.dumps(resultado, indent=2) + "\n", encoding="utf-8")
    print(resultado["completados"], "completados.", dict(sectores))


if __name__ == "__main__":
    main()
