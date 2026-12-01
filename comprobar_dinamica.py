"""Recorridos V5, decisiones de combate y reanudación con el predictor activo."""

import tempfile
from dataclasses import replace
from pathlib import Path

from dinamica import MundoDinamico, nueva_mision_dinamica
from juego_v5 import JuegoV5
from niveles import botones
from partidas import Biblioteca, Partida, huella
from salas import GeneradorNeuronal


def interacciones(m):
    e = m.inicial
    gx, gy = e.guardia_x, m.guardia_y
    encuentro = replace(e, x=gx, y=gy, espada=True)
    assert m.paso(encuentro, 0).vida == 2
    assert m.paso(encuentro, 4).vida == 3
    herido = m.paso(encuentro, 16)
    assert herido.vida_guardia == 1 and m.paso(herido, 16).vida_guardia == 0
    mortal = replace(encuentro, vida=1)
    muerto = m.paso(mortal, 0)
    assert muerto.vida == 0 and m.paso(muerto, 16) == muerto
    lejos = replace(e, vida_guardia=0)
    sx, sy = m.espada
    armado = m.paso(replace(lejos, x=sx, y=sy), 16)
    assert armado.espada and m.tile(sx, sy, armado) == 1
    for tipo in (10, 11, 15):
        x, y = next(p for p, t in m.tiles.items() if t == tipo)
        n = m.paso(replace(lejos, x=x, y=y, vida=2), 16)
        if tipo == 10:
            assert n.vida == 3 and n.pocion and m.tile(x, y, n) == 1
        elif tipo == 11:
            assert n.losa_rota and m.tile(x, y, n) == 0
        else:
            assert n.abiertas & m.placas[x, y]


def reanudar(mapa, ruta):
    with tempfile.TemporaryDirectory() as tmp:
        bib = Biblioteca(Path(tmp) / "v5.db")
        try:
            with JuegoV5(mapa) as juego:
                id_ = bib.crear(20, mapa, ruta, juego.frame, tipo="dinamica_v5")
            p = Partida(bib, None, id_)
            try:
                for accion in ruta:
                    p.paso(accion)
                    if len(p.vistas) > 1:
                        break
                assert len(p.vistas) > 1
                otra = next(s for s in p.vistas if s != p.game.frame.state[1])
                p.viajar(otra)
                assert p.game.frame.state[1] == otra
                p.paso(2)
                firma, estado = huella(p.game.frame), p.game.estado
            finally:
                p.game.close()
            p = Partida(bib, None, id_)
            try:
                assert p.game.estado == estado and huella(p.game.frame) == firma
            finally:
                p.game.close()
        finally:
            bib.db.close()


if __name__ == "__main__":
    red = GeneradorNeuronal()
    for seed in range(20, 52):
        mapa, ruta = nueva_mision_dinamica(red, seed)
        with JuegoV5(mapa) as juego:
            salas = set()
            for accion in ruta:
                f = juego.step(botones(accion))
                salas.add(f.state[1])
            assert f.end == "level_complete" and juego.estado.espada and len(salas) > 1
        if seed == 20:
            interacciones(MundoDinamico(mapa))
            reanudar(mapa, ruta)
    print(
        "32 misiones V5 completadas con espada, combate, objetos y guardado verificados."
    )
