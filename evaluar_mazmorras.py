"""Evalúa el generador de la interfaz en semillas fijas con el motor nativo."""

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

from niveles import MOTOR, RECURSO, MotorTemporal
from palacio import RESERVAS, ModeloTeselas, posiciones, ruta_palacio, sintetizar
from salas import GeneradorNeuronal, RAIZ


def relieve_galerias(mapa):
    # Orden espacial: renumerar una sala o cambiar su decoración no altera la firma.
    plano = posiciones(mapa)
    entrada_x, entrada_y = plano[mapa[2112]]
    galerias = []
    for sala in RESERVAS:
        if sala not in plano:
            continue
        x, y = plano[sala]
        tipos = [t & 31 for t in mapa[30 * (sala - 1) : 30 * sala]]
        relieve = tuple(t if t in (0, 2, 11, 20) else 1 for t in tipos)
        galerias.append((x - entrada_x, y - entrada_y, relieve))
    return hashlib.sha256(repr(sorted(galerias)).encode()).hexdigest()


def evaluar_lote(directorio, semillas):
    motor = MotorTemporal()
    try:
        red = GeneradorNeuronal(directorio)
        detalle = ModeloTeselas(directorio / "teselas_nivel1.npz")
        original = (MOTOR / RECURSO).read_bytes()
        resultados = []
        for seed in semillas:
            for intento in range(16):
                mapa = sintetizar(motor, red, detalle, original, seed, intento)
                ruta = ruta_palacio(motor, mapa, seed)
                if ruta:
                    break
            resultados.append(
                dict(
                    semilla=seed,
                    intentos=intento + 1,
                    pasos=len(ruta or b""),
                    salas=len(posiciones(mapa)),
                    firma=hashlib.sha256(mapa).hexdigest() if ruta else None,
                    relieve=relieve_galerias(mapa) if ruta else None,
                )
            )
        return resultados
    finally:
        motor.cerrar()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--modelo", type=Path, default=RAIZ / "resultados")
    p.add_argument("--inicio", type=int, default=76100)
    p.add_argument("--cantidad", type=int, default=24)
    p.add_argument("--salida", type=Path, required=True)
    args = p.parse_args()
    if args.cantidad <= 0:
        p.error("La cantidad debe ser positiva.")
    semillas = list(range(args.inicio, args.inicio + args.cantidad))
    with ProcessPoolExecutor(3) as pool:
        tareas = [pool.submit(evaluar_lote, args.modelo, semillas[i::3]) for i in range(3)]
        filas = sorted((f for t in tareas for f in t.result()), key=lambda f: f["semilla"])
    validas = [f for f in filas if f["pasos"]]
    resumen = dict(
        mundos=len(filas),
        completados=len(validas),
        primera_propuesta=sum(f["intentos"] == 1 for f in validas),
        mundos_distintos=len({f["firma"] for f in validas}),
        relieves_distintos=len({f["relieve"] for f in validas}),
        media_intentos=mean(f["intentos"] for f in filas),
    )
    args.salida.write_text(json.dumps(dict(resumen=resumen, partidas=filas), indent=2), "utf8")
    print(resumen, flush=True)


if __name__ == "__main__":
    main()
