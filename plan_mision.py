"""Plan de misión V4: columnas de entrada, espada, salida y guardia, carril y siete cotas."""

import numpy as np

ANCHO = 7
PASOS = 5 + ANCHO


def opciones(prefijo, sector):
    t = len(prefijo)
    if t == 0:
        return (2, 3, 4)
    inicio = prefijo[0]
    if t == 1:
        return (
            tuple(range(inicio)) if sector % 2 == 0 else tuple(range(inicio + 1, ANCHO))
        )
    if t == 2:
        return tuple(x for x in range(ANCHO) if x not in prefijo)
    if t == 3:
        return tuple(x for x in range(ANCHO) if x != inicio)
    if t == 4:
        return (0, 1)
    x = t - 5
    # Los dos carriles están separados por una sala de altura. Tres escalones
    # como máximo caben entre los descansillos de dos salas vecinas.
    anclas = {inicio: 3, prefijo[1]: 1 if sector < 2 else 6}
    return tuple(
        h
        for h in range(7)
        if all(abs(h - alt) <= 3 * abs(x - col) for col, alt in anclas.items())
        and (x == 0 or abs(h - prefijo[-1]) <= 3)
    )


class Planificador:
    def __init__(self, pesos):
        with np.load(pesos) as d:
            self.sector, self.pos, self.token, self.w, self.b = (
                d[k] for k in ("sector", "pos", "token", "w", "b")
            )

    def generar(self, sector, rng):
        z = self.sector[sector].copy()
        plan = []
        for t in range(PASOS):
            posibles = opciones(plan, sector)
            logits = (self.w @ np.tanh(z + self.pos[t]) + self.b)[list(posibles)]
            pesos = np.exp(logits - logits.max())
            valor = rng.choices(posibles, weights=pesos.tolist())[0]
            plan.append(valor)
            z += self.token[t, valor]
        return plan
