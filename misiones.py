"""Composición de misiones V4 y verificación con entradas reales de teclado."""

import random

from niveles import Game, botones
from palacio import posiciones
from plan_mision import ANCHO, Planificador
from salas import DERECHA, PASILLO, PISOS, RAIZ

PALETA_GUARDIA_NIVEL_1 = 2


def colorear_guardias(mapa):
    """Aplica a los guardias sin color de las misiones V4 el uniforme del nivel 1."""
    datos = bytearray(mapa)
    for s, casilla in enumerate(datos[2119:2143]):
        if casilla < 30 and datos[2263 + s] == 0:
            datos[2263 + s] = PALETA_GUARDIA_NIVEL_1
    return bytes(datos)


def perfil(cotas):
    alturas = []
    for x in range(ANCHO * 10):
        i, col = divmod(x, 10)
        # Entre dos descansillos hay hasta tres repisas de un piso.
        if col < 3 and i:
            a, b, espacio = cotas[i - 1], cotas[i], col + 4
        elif col >= 7 and i + 1 < ANCHO:
            a, b, espacio = cotas[i], cotas[i + 1], col - 6
        else:
            alturas.append(cotas[i] + 1)
            continue
        pasos = min(abs(a - b), (espacio + 1) // 2)
        alturas.append(a + pasos * (1 if b > a else -1) + 1)
    return alturas


def cruce_de_galeria(plan):
    espada, salida, guardia, inferior = plan[1:5]
    if inferior or (guardia + salida) % 2:
        return None
    izquierda = espada + salida < ANCHO - 1
    borde = 1 if izquierda else ANCHO * 10 - 2
    cota = plan[5] if izquierda else plan[-1]
    return 66 + 14 * borde, 55 + 63 * (cota + 2)


def construir(plan, red, seed, intento):
    entrada, espada, salida, guardia, inferior, *cotas = plan
    h = perfil(cotas)
    ancho = len(h)
    datos = bytearray(2305)
    datos[2119:2143] = bytes([30]) * 24
    salas = {}
    for c in range(ANCHO):
        tramo = h[c * 10 : c * 10 + 10]
        for y in range((min(tramo) - 1) // 3, (max(tramo) + 3) // 3 + 1):
            salas[c, y] = len(salas) + 1
    if len(salas) > 24:
        return None
    datos[2048] = len(salas)

    def celda(x, y):
        sala = salas[x // 10, y // 3]
        return (sala - 1) * 30 + y % 3 * 10 + x % 10

    def poner(x, y, t, bg=0):
        idx = celda(x, y)
        datos[idx], datos[720 + idx] = t, bg
        return divmod(idx, 30)

    repisas_bajas = []
    for (c, y), s in salas.items():
        datos[2048 + s], datos[2072 + s] = c + 1, y + 1
        p = 1952 + 4 * (s - 1)
        datos[p : p + 4] = bytes(
            salas.get((c + dx, y + dy), 0)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
        )
        vecina = salas.get((c - 1, y), 0)
        codigos = red.columnas(
            datos,
            s,
            vecina,
            red.entrada,
            red.entrada,
            2,
            DERECHA,
            seed,
            intento,
            PASILLO,
        )
        for col, token in enumerate(codigos):
            x = c * 10 + col
            borde = min(x, ancho - 1 - x)
            bajo = h[x] + min(3, borde)
            alto = h[x]
            if borde >= 6 and y == alto // 3 and token >= 12:
                repisas_bajas.append(x)
            for f in range(3):
                fila = 3 * y + f
                if borde == 0 or fila > bajo or fila < h[x] - 2:
                    t = 20
                elif fila == bajo or (borde >= 2 and fila == alto):
                    t = PISOS[token % 4]
                elif borde >= 5 and fila == alto + 1:
                    t = 20
                else:
                    t = 0
                poner(x, fila, t)

    # En los extremos las dos galerías se unen por escalones. Los objetos
    # de misión se colocan sobre el descansillo de cada columna.
    def punto(c, carril):
        x = 10 * c + (4 if c == ANCHO - 1 else 5)
        return x, h[x] + 3 * carril

    ex, ey = punto(entrada, inferior)
    s, pos = divmod(celda(ex, ey), 30)
    datos[2112:2115] = bytes((s + 1, pos, 0 if espada > entrada else 255))
    sx, sy = punto(espada, inferior)
    poner(sx, sy, 22)
    cruce = cruce_de_galeria(plan)
    carril_salida = 1 if cruce else inferior
    dx, dy = punto(salida, carril_salida)
    # La placa de la galería de la espada abre la salida a distancia.
    # Las dos mitades de la puerta deben quedar en un mismo descansillo.
    dx -= int(salida != 0)
    s, pos = poner(dx, dy, 16)
    poner(dx + 1, dy, 17)
    for x in (sx - 1, sx + 1):
        poner(x, sy, 15, 1)
    datos[1440] = 128
    datos[1441], datos[1697] = 128 | (((s + 1) & 3) << 5) | pos, ((s + 1) & 28) << 3
    # Un guardia que queda entre la espada y la puerta puede proteger el
    # trayecto de regreso. El resto patrulla la galería paralela.
    en_ida = min(entrada, espada) <= guardia <= max(entrada, espada)
    en_regreso = min(espada, salida) < guardia < max(espada, salida) and not en_ida
    carril_guardia = inferior if en_regreso else 1 - inferior
    if guardia == salida:
        carril_guardia = 1 - carril_salida
    gx, gy = punto(guardia, carril_guardia)
    s, pos = divmod(celda(gx, gy), 30)
    datos[2119 + s], datos[2143 + s], datos[2215 + s] = pos, 255 if gx > ex else 0, 0
    # Botín y baldosa suelta en la galería secundaria.
    px, py = punto(entrada, 1 - inferior)
    poner(px, py, 10)
    lx, ly = punto(salida, 1 - carril_salida)
    if guardia == salida:
        lx += 1
    poner(lx, ly, 11)
    # Otra placa acciona una reja local. Ambas están en terreno llano
    # en el centro de una sala secundaria, lejos de las escaleras exteriores.
    c_reja = next(
        c for c in range(1, ANCHO - 1) if c not in (guardia, entrada, salida, espada)
    )
    reja_x, reja_y = punto(c_reja, 1 - inferior)
    sala, pos = poner(reja_x, reja_y, 4)
    for col in (reja_x - 2, reja_x + 1):
        poner(col, reja_y, 15, 2)
    datos[1442], datos[1698] = (
        128 | (((sala + 1) & 3) << 5) | pos,
        ((sala + 1) & 28) << 3,
    )
    # Los pinchos y la poción se ven al explorar el segundo recorrido.
    tx, ty = punto(espada, 1 - inferior)
    if espada != guardia and cruce is None:
        poner(tx, ty, 2)
    # Materializar algunas columnas bajas propuestas por la red en descansillos
    # donde el príncipe tenga apoyo a ambos lados para saltar o trepar.
    rng = random.Random((seed << 8) + intento)
    rng.shuffle(repisas_bajas)
    protegidas = {ex, sx, dx, dx + 1, gx, px, lx, tx, reja_x}
    pendientes = rng.randint(1, 4)
    for col in repisas_bajas:
        altura = h[col]
        if (
            h[col - 1] != altura
            or h[col + 1] != altura
            or any(abs(col - p) < 3 for p in protegidas)
        ):
            continue
        suelo = datos[celda(col, altura)]
        if suelo not in PISOS:
            continue
        poner(col, altura, 0)
        poner(col, altura + 1, suelo)
        protegidas.add(col)
        pendientes -= 1
        if not pendientes:
            break
    return colorear_guardias(datos)


def certificar(motor, mapa, seed, cruce=None):
    plano = posiciones(mapa)

    def objetivo(tipo):
        idx = mapa.index(tipo, 0, 720)
        s, celda = divmod(idx, 30)
        rx, ry = plano[s + 1]
        return (rx - 1) * 140 + 66 + 14 * (celda % 10), (ry - 1) * 189 + 55 + 63 * (
            celda // 10
        )

    espada, puerta = objetivo(22), objetivo(16)
    motor.cargar(mapa)
    ruta = bytearray()
    armado = False
    trepar = quieto = estancado = 0
    previo = None
    previo_objetivo, ancla_x, ancla_y = None, 0, 0
    with Game(motor.ruta, 1, seed) as juego:
        for _ in range(2200):
            f = juego.frame
            _, s, x, y, _, _, anim, _ = f.state
            if s not in plano:
                return None
            rx, ry = plano[s]
            x += (rx - 1) * 140
            y += (ry - 1) * 189
            armado |= anim == 229
            if armado and cruce and abs(x - cruce[0]) <= 14 and abs(y - cruce[1]) < 8:
                cruce = None
            buscando_cruce = armado and cruce is not None
            tx, ty = (cruce or puerta) if armado else espada
            dist = tx - x
            quieto = quieto + 1 if previo == (x, y) else 0
            previo = x, y
            estancado = (
                estancado + 1
                if previo_objetivo == (tx, ty)
                and abs(x - ancla_x) < 12
                and abs(y - ancla_y) < 30
                else 0
            )
            if not estancado:
                ancla_x, ancla_y = x, y
            previo_objetivo = tx, ty
            if estancado > 180:
                return None
            if armado and f.state[7] == 2:
                mask = (16 if len(ruta) % 5 else 0) | (2 if dist > 0 else 1)
            elif trepar:
                mask = 20
                trepar -= 1
            elif not buscando_cruce and abs(dist) <= 28 and abs(ty - y) < 4:
                if anim != 15:
                    mask = 0
                elif armado and abs(dist) <= 10:
                    mask = 4
                elif not armado and abs(dist) <= 11:
                    mask = 16
                else:
                    mask = 18 if dist > 0 else 17
            elif quieto >= 5 and anim == 15:
                trepar, quieto, mask = 28, 0, 20
            else:
                mask = 2 if dist > 0 else 1
            f = juego.step(botones(mask))
            ruta.append(mask)
            if f.end != "playing":
                return bytes(ruta) if armado and f.end == "level_complete" else None
    return None


def nueva_mision(motor, red, seed):
    planes = Planificador(RAIZ / "resultados/plan_mision.npz")
    rng = random.Random(seed)
    for intento in range(24):
        plan = planes.generar(seed % 4, rng)
        mapa = construir(plan, red, seed, intento)
        if mapa is not None:
            ruta = certificar(motor, mapa, seed, cruce_de_galeria(plan))
            if ruta:
                return mapa, ruta
    raise RuntimeError("El motor no pudo verificar esta semilla. Genera otro nivel.")
