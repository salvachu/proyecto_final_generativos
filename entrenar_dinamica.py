"""Entrena las redes de transición y ajusta el ritmo con partidas de SDLPoP."""

import argparse
import itertools
import json
from pathlib import Path

import h5py
import numpy as np
from sklearn.neural_network import MLPClassifier
from sklearn.tree import DecisionTreeRegressor

from niveles import RAIZ
from preparar import particion


def movimiento(
    apoyo, mover, subir, bajar, frente_libre, arriba_libre, repisa, debajo_libre
):
    if not apoyo and debajo_libre:
        return "caer_avanzando" if mover and frente_libre else "caer"
    if bajar and debajo_libre:
        return "bajar"
    if subir and arriba_libre:
        if repisa:
            return "trepar"
        return "saltar_avanzando" if mover and frente_libre else "saltar"
    return "avanzar" if mover and frente_libre else "quieto"


def objeto(tile, shift, arriba, puerta_abierta):
    if tile == 22 and shift:
        return "espada"
    if tile == 10 and shift:
        return "pocion"
    if tile == 15:
        return "abrir"
    if tile == 11:
        return "soltar"
    if tile in (16, 17) and arriba and puerta_abierta:
        return "salir"
    return "nada"


def guardia(misma_fila, alcance, acercarse, libre, listo, armado, ataque, bloqueo):
    if not misma_fila:
        return "esperar"
    if alcance:
        if armado and ataque:
            return "herido"
        if listo:
            return "bloqueado" if armado and bloqueo else "golpear"
    elif acercarse and libre:
        return "avanzar"
    return "esperar"


def salud(pinchos, aterriza, caida, golpe, pocion):
    if pinchos or (aterriza and caida >= 3):
        return -3
    if golpe or (aterriza and caida == 2):
        return -1
    return int(pocion)


def reja(placa, ocupada, tiempo):
    if placa:
        return 5
    return max(int(ocupada), tiempo - 1)


def exportar(red, valores):
    a = red.tree_
    return [
        [
            int(a.feature[i]),
            float(a.threshold[i]),
            int(a.children_left[i]),
            int(a.children_right[i]),
            valores[i],
        ]
        for i in range(a.node_count)
    ]


def entrenar_ritmo(carpeta):
    # Tiempo de tránsito observado entre dos cambios de celda dentro de una sala.
    # Los cortes de cámara y las esperas largas no son desplazamientos continuos.
    muestras = {"entrenamiento": [], "prueba": []}
    episodios = {k: 0 for k in muestras}
    for archivo in sorted(carpeta.glob("*.h5")):
        with h5py.File(archivo) as f:
            parte = particion(int(f.attrs["seed"]))
            if parte not in muestras:
                continue
            aux = f["states/aux"][:].astype(int)
            botones = f["actions/buttons"][:]
        episodios[parte] += 1
        celdas = np.stack(
            [aux[:, 1], (aux[:, 2] - 58) // 14, (aux[:, 3] + 8) // 63], axis=1
        )
        previo = 0
        for i in np.flatnonzero(np.any(celdas[1:] != celdas[:-1], axis=1)) + 1:
            dt = i - previo
            s0, x0, y0 = celdas[previo]
            s, x, y = celdas[i]
            if s == s0 and 1 <= dt <= 16 and abs(x - x0) <= 1 and abs(y - y0) <= 1:
                izq, der, up, down, shift = botones[previo:i].max(0)
                rasgos = (
                    int(x != x0),
                    int(np.sign(y - y0)),
                    int(izq or der),
                    int(up),
                    int(down),
                    int(shift),
                )
                muestras[parte].append((rasgos, dt))
            previo = i
    x, y = zip(*muestras["entrenamiento"])
    red = DecisionTreeRegressor(max_depth=6, min_samples_leaf=16, random_state=51).fit(
        x, y
    )
    duraciones = np.clip(red.tree_.value[:, 0, 0].round(), 1, 16).astype(int)
    x, y = zip(*muestras["prueba"])
    y = np.array(y)
    pred = duraciones[red.apply(x)]
    informe = {
        "episodios": episodios,
        "cruces": {k: len(v) for k, v in muestras.items()},
        "error_absoluto_medio_fotogramas": float(abs(y - pred).mean()),
        "error_base_tres_fotogramas": float(abs(y - 3).mean()),
    }
    return exportar(red, duraciones.tolist()), informe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--episodios", type=Path, default=RAIZ / "datos/nivel1/episodes"
    )
    args = parser.parse_args()
    bits = (0, 1)
    salida = {}
    parametros = {}
    cobertura = {}
    for fn, dominio in (
        (movimiento, [bits] * 8),
        (objeto, [range(32), bits, bits, bits]),
        (guardia, [bits] * 8),
        (salud, [bits, bits, range(5), bits, bits]),
        (reja, [bits, bits, range(6)]),
    ):
        x = list(itertools.product(*dominio))
        y = [fn(*fila) for fila in x]
        nombre = fn.__name__
        tamanos = [len(d) for d in dominio]
        offsets = np.cumsum([0, *tamanos[:-1]])
        indices = np.asarray(x) + offsets
        codificado = np.zeros((len(x), sum(tamanos)))
        np.put_along_axis(codificado, indices, 1, axis=1)
        red = MLPClassifier(
            hidden_layer_sizes=(48,),
            solver="lbfgs",
            alpha=1e-5,
            max_iter=800,
            tol=1e-7,
            random_state=51,
        ).fit(codificado, y)
        w, v = (a.astype("float32") for a in red.coefs_)
        b, c = (a.astype("float32") for a in red.intercepts_)
        logits = np.maximum(0, w[indices].sum(1) + b) @ v + c
        assert np.array_equal(red.classes_[logits.argmax(1)], y)
        salida[nombre] = red.classes_.tolist()
        for clave, valor in (
            ("offset", offsets),
            ("w", w),
            ("b", b),
            ("v", v),
            ("c", c),
        ):
            parametros[f"{nombre}_{clave}"] = valor
        cobertura[nombre] = {"combinaciones": len(x), "iteraciones": red.n_iter_}
        print(nombre, len(x), "transiciones verificadas")
    salida["ritmo"], informe = entrenar_ritmo(args.episodios)
    informe["redes_de_transicion"] = cobertura
    np.savez_compressed(RAIZ / "resultados/transiciones_v5.npz", **parametros)
    print(informe)
    (RAIZ / "resultados/ajuste_dinamica_v5.json").write_text(
        json.dumps(informe, indent=2) + "\n", "utf-8"
    )
    (RAIZ / "resultados/dinamica_v5.json").write_text(
        json.dumps(salida, separators=(",", ":")) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
