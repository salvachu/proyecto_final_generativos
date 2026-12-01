"""World model V5. Rollout discreto condicionado por controles, sin simulador nativo."""

import heapq
import json
import random
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import count

import numpy as np

from misiones import construir
from palacio import posiciones
from plan_mision import Planificador
from salas import RAIZ

DESPLAZAMIENTO = {
    "quieto": (0, 0),
    "avanzar": (1, 0),
    "saltar": (0, -1),
    "saltar_avanzando": (1, -1),
    "trepar": (1, -1),
    "caer": (0, 1),
    "caer_avanzando": (1, 1),
    "bajar": (0, 1),
}


@lru_cache(maxsize=1)
def pesos():
    return json.loads((RAIZ / "resultados/dinamica_v5.json").read_text("utf-8"))


@lru_cache(maxsize=5)
def red_transicion(cabeza):
    with np.load(RAIZ / "resultados/transiciones_v5.npz") as archivo:
        return tuple(archivo[f"{cabeza}_{k}"] for k in ("offset", "w", "b", "v", "c"))


@lru_cache(maxsize=1024)
def inferir(cabeza, *rasgos):
    if cabeza != "ritmo":
        offsets, w, b, v, c = red_transicion(cabeza)
        latente = np.maximum(0, w[offsets + rasgos].sum(0) + b)
        return pesos()[cabeza][int((latente @ v + c).argmax())]
    nodos = pesos()["ritmo"]
    nodo = nodos[0]
    while nodo[0] >= 0:
        columna, umbral, izq, der, _ = nodo
        nodo = nodos[izq if rasgos[columna] <= umbral else der]
    return nodo[4]


@dataclass(frozen=True, slots=True)
class Estado:
    x: int
    y: int
    guardia_x: int
    direccion: int = 1
    vida: int = 3
    vida_guardia: int = 2
    espera_guardia: int = 0
    caida: int = 0
    espada: bool = False
    pocion: bool = False
    losa_rota: bool = False
    abiertas: int = 0
    salida: bool = False
    tiempo_reja: int = 0


def duracion(e, n, mask):
    if n.salida or n.vida == 0:
        return 1
    if (e.x, e.y) == (n.x, n.y):
        return 3
    dy = n.y - e.y
    return inferir(
        "ritmo",
        e.x != n.x,
        dy,
        bool(mask & 3),
        bool(mask & 4),
        bool(mask & 8),
        bool(mask & 16),
    )


class MundoDinamico:
    def __init__(self, mapa):
        self.plano = posiciones(mapa)
        self.salas = {(x - 1, y - 1): s for s, (x, y) in self.plano.items()}
        self.tiles, self.placas = {}, {}
        for s, (rx, ry) in self.plano.items():
            for pos in range(30):
                xy = (rx - 1) * 10 + pos % 10, (ry - 1) * 3 + pos // 10
                idx = (s - 1) * 30 + pos
                tile = mapa[idx] & 31
                self.tiles[xy] = tile
                if tile == 15:
                    self.placas[xy] = 1 << mapa[720 + idx]
                if mapa[2118 + s] == pos:
                    gx, self.guardia_y = xy
                if mapa[2112] == s and mapa[2113] == pos:
                    inicio = xy
                if tile == 22:
                    self.espada = xy
                if tile == 16:
                    self.puerta = xy
        self.inicial = Estado(*inicio, gx, direccion=-1 if mapa[2114] else 1)

    def sala(self, x, y):
        return self.salas[x // 10, y // 3]

    def tile(self, x, y, e):
        t = self.tiles.get((x, y), 20)
        if t == 11 and e.losa_rota:
            return 0
        if (t == 22 and e.espada) or (t == 10 and e.pocion):
            return 1
        return t

    def libre(self, x, y, e):
        t = self.tile(x, y, e)
        return t != 20 and (t != 4 or bool(e.abiertas & 4))

    def paso(self, e, mask):
        if e.vida <= 0 or e.salida:
            return e
        dx = -1 if mask & 1 else int(bool(mask & 2))
        dir_ = dx or e.direccion
        up, down, shift = bool(mask & 4), bool(mask & 8), bool(mask & 16)
        x, y = e.x, e.y
        tile = self.tile(x, y, e)
        evento = inferir("objeto", tile, shift, up, bool(e.abiertas & 2))
        if evento == "salir":
            return replace(e, salida=True)
        espada = e.espada or evento == "espada"
        abiertas = e.abiertas | (self.placas.get((x, y), 0) if evento == "abrir" else 0)
        nx = x + dir_
        apoyo = tile != 0 or not self.libre(x, y + 1, e)
        frente = self.libre(nx, y, e)
        arriba = self.libre(x, y - 1, e) and (not dx or self.libre(nx, y - 1, e))
        repisa = self.libre(nx, y - 1, e) and self.tile(nx, y - 1, e) != 0
        en_duelo = (
            espada
            and e.vida_guardia > 0
            and e.y == self.guardia_y
            and abs(e.x - e.guardia_x) <= 1
        )
        mov = inferir(
            "movimiento",
            apoyo,
            bool(dx),
            up and not en_duelo,
            down and shift,
            frente,
            arriba,
            repisa,
            self.libre(x, y + 1, e),
        )
        mx, my = DESPLAZAMIENTO[mov]
        x += mx * dir_
        y += my
        if not self.libre(x, y, e):
            x, y = e.x, e.y
        gx, gy, hp = e.guardia_x, self.guardia_y, e.vida_guardia
        paso_guardia = 1 if x > gx else -1
        distancia = abs(x - gx)
        espera = max(0, e.espera_guardia - 1)
        golpe = False
        if hp > 0:
            seguir = (
                self.libre(gx + paso_guardia, gy, e)
                and self.tile(gx + paso_guardia, gy, e) != 0
            )
            reaccion = inferir(
                "guardia",
                y == gy,
                distancia <= 1,
                distancia <= 6,
                seguir,
                espera == 0,
                espada,
                shift and not down,
                up,
            )
            if reaccion == "avanzar":
                gx += paso_guardia
            elif reaccion == "herido":
                hp -= 1
                espera = 2
            elif reaccion in ("golpear", "bloqueado"):
                golpe = reaccion == "golpear"
                espera = 3
        caida = min(4, e.caida + 1) if mov.startswith("caer") else 0
        llegada = self.tile(x, y, e)
        aterriza = llegada != 0 or not self.libre(x, y + 1, e)
        delta = inferir(
            "salud", llegada == 2, aterriza, caida, golpe, evento == "pocion"
        )
        tiempo = inferir(
            "reja",
            self.placas.get((x, y)) == 4 or self.placas.get((e.x, e.y)) == 4,
            llegada == 4,
            e.tiempo_reja,
        )
        abiertas = (abiertas & ~4) | (4 if tiempo else 0)
        return Estado(
            x,
            y,
            gx,
            dir_,
            max(0, min(3, e.vida + delta)),
            hp,
            espera,
            0 if aterriza else caida,
            espada,
            e.pocion or evento == "pocion",
            e.losa_rota or evento == "soltar",
            abiertas,
            tiempo_reja=tiempo,
        )

    def resolver(self, limite=12000):
        """Busca entradas con el mismo predictor que utiliza la partida."""
        inicial = self.inicial
        contador = count()
        cola = [(0, next(contador), 0, inicial)]
        previo = {inicial: None}
        costos = {inicial: 0}
        for _ in range(limite):
            if not cola:
                break
            _, _, costo, e = heapq.heappop(cola)
            if costo != costos[e]:
                continue
            if e.salida and e.espada:
                ruta = []
                while previo[e]:
                    anterior, accion = previo[e]
                    ruta.append(bytes([accion]) * duracion(anterior, e, accion))
                    e = anterior
                return b"".join(reversed(ruta))
            for accion in (1, 2, 5, 6, 4, 16, 17, 18, 24, 0):
                n = self.paso(e, accion)
                if not n.vida or costo + 1 >= costos.get(n, 10**9):
                    continue
                costos[n] = costo + 1
                previo[n] = e, accion
                gx, gy = self.puerta if n.espada else self.espada
                distancia = abs(gx - n.x) + abs(gy - n.y)
                heapq.heappush(
                    cola, (costo + 1 + 3 * distancia, next(contador), costo + 1, n)
                )
        return None


def nueva_mision_dinamica(red, seed):
    planificador = Planificador(RAIZ / "resultados/plan_mision.npz")
    rng = random.Random(seed)
    for intento in range(24):
        plan = planificador.generar(seed % 4, rng)
        mapa = construir(plan, red, seed, intento)
        if mapa:
            ruta = MundoDinamico(mapa).resolver()
            if ruta:
                return mapa, ruta
    raise RuntimeError("La V5 no encontró una misión con recorrido verificado.")
