"""Ajusta el restaurador local de teselas con el recurso original del nivel 1."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from niveles import MOTOR, RECURSO
from palacio import MASCARA, PISOS, posiciones, ventana
from salas import RAIZ


def ejemplos(mapa, salas):
    contextos, filas, objetivos = [], [], []
    for sala in salas:
        tiles = np.frombuffer(mapa, np.uint8, 30, (sala - 1) * 30).reshape(3, 10) & 31
        for f in range(3):
            for c in range(10):
                contextos.append(ventana(tiles, f, c))
                filas.append(f)
                objetivos.append(int(tiles[f, c]))
    return (
        torch.tensor(np.stack(contextos)),
        F.one_hot(torch.tensor(filas), 3).float(),
        torch.tensor(objetivos),
    )


def ajustar(datos, epocas, reflejar=False):
    torch.manual_seed(2109)
    e, h, out = nn.Embedding(33, 8), nn.Linear(123, 64), nn.Linear(64, 32)

    def predecir(x, fila):
        return out(h(torch.cat((e(x).flatten(1), fila), 1)).relu())

    opt = torch.optim.AdamW([*e.parameters(), *h.parameters(), *out.parameters()], lr=0.002)
    x, filas, y = datos
    if reflejar:
        simetria = torch.arange(33)
        for izq, der in ((16, 17), (23, 24), (28, 29)):
            simetria[izq], simetria[der] = der, izq
        espejo = simetria[x.reshape(-1, 3, 5).flip(-1).reshape(-1, 15)]
        x = torch.cat((x, espejo))
        filas = torch.cat((filas, filas))
        y = torch.cat((y, simetria[y]))
    for _ in range(epocas):
        for idx in torch.randperm(len(y)).split(96):
            vista = x[idx].masked_fill(torch.rand(x[idx].shape) < 0.12, MASCARA)
            loss = F.cross_entropy(predecir(vista, filas[idx]), y[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
    return predecir, [e.weight, h.weight, h.bias, out.weight, out.bias]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", type=Path, default=RAIZ / "resultados")
    args = parser.parse_args()
    args.salida.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    mapa = (MOTOR / RECURSO).read_bytes()
    salas = set(posiciones(mapa))
    primera = {6, 11, 17, 21}
    resto = sorted(salas - primera)
    pliegues = [sorted(primera), *(resto[i::4] for i in range(4))]
    metricas = {}
    for nombre, reflejar in (("v2", False), ("con_reflejo", True)):
        errores, suelos = [], []
        for reserva in pliegues:
            train = ejemplos(mapa, sorted(salas - set(reserva)))
            test = ejemplos(mapa, reserva)
            modelo, _ = ajustar(train, 32, reflejar)
            with torch.no_grad():
                logits = modelo(*test[:2])
                errores.extend(F.cross_entropy(logits, test[2], reduction="none").tolist())
                opciones = torch.tensor(PISOS)
                pertenece = test[2][:, None] == opciones
                mask = pertenece.any(1)
                suelos.extend(
                    F.cross_entropy(
                        logits[mask][:, opciones],
                        pertenece[mask].long().argmax(1),
                        reduction="none",
                    ).tolist()
                )
        metricas[nombre] = dict(
            entropia=float(np.mean(errores)), entropia_pisos=float(np.mean(suelos))
        )
    usar_reflejo = all(metricas["con_reflejo"][k] < v for k, v in metricas["v2"].items())
    _, pesos = ajustar(ejemplos(mapa, sorted(salas)), 32, usar_reflejo)
    np.savez_compressed(
        args.salida / "teselas_nivel1.npz",
        **{k: p.detach().numpy() for k, p in zip("ewbvc", pesos)},
    )
    informe = dict(pliegues=pliegues, metricas=metricas, usa_reflejo=usar_reflejo)
    (args.salida / "ajuste_teselas.json").write_text(json.dumps(informe, indent=2), "utf8")
    print(informe, flush=True)
