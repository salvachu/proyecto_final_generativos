"""Prueba la interfaz, los generadores y el borrado en una biblioteca temporal."""

import tempfile
import tkinter as tk
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch

from explorar import MODELOS, Explorador
from partidas import huella


def probar(carpeta):
    root = tk.Tk()
    root.withdraw()
    app = Explorador(root, carpeta)
    try:
        original = app.partida.id
        assert app.lista.current() == 0 and not app.boton_borrar.winfo_manager()
        try:
            app.bib.borrar(original, app.partida.seed, app.partida.revision)
        except ValueError:
            pass
        else:
            raise AssertionError("Se permitió borrar el original.")
        guardados = {}
        for indice, tipo in enumerate(MODELOS.values()):
            anterior = app.partida
            app.selector_modelo.current(indice)
            app.selector_modelo.event_generate("<<ComboboxSelected>>")
            assert app.partida is anterior
            with patch("explorar.secrets.randbelow", return_value=101):
                app.generar.invoke()
            limite = monotonic() + 120
            while app.creacion and monotonic() < limite:
                root.update()
                sleep(0.01)
            assert not app.creacion and app.partida.id != anterior.id
            identificador = app.partida.id
            edicion = app.bib.db.execute(
                "SELECT tipo FROM edicion WHERE mundo=?", (identificador,)
            ).fetchone()
            assert edicion == (tipo,) and app.boton_borrar.winfo_manager() == "pack"
            guardados[identificador] = (app.partida.mapa, huella(app.partida.paso(2)))
        assert len(guardados) == len(MODELOS)
        # V4 y V5 comparten planificador; su dinámica se distingue en la partida.
        assert len({mapa for mapa, _ in guardados.values()}) >= 4
        assert [i for i, _ in app.mundos] == [original, *guardados]
        for indice, (identificador, (mapa, firma)) in enumerate(guardados.items(), 1):
            app.lista.current(indice)
            app.lista.event_generate("<<ComboboxSelected>>")
            root.update()
            assert app.partida.id == identificador and app.partida.mapa == mapa
            assert huella(app.partida.game.frame) == firma
        destino = app.partida.id
        with patch("explorar.messagebox.askyesno", return_value=False):
            app.boton_borrar.invoke()
        assert app.partida.id == destino
        with patch("explorar.messagebox.askyesno", return_value=True):
            app.boton_borrar.invoke()
        assert app.partida.id == original and app.lista.current() == 0
        assert not app.boton_borrar.winfo_manager()
        assert [i for i, _ in app.mundos] == [original, *list(guardados)[:-1]]
        assert app.bib.db.execute("PRAGMA foreign_key_check").fetchall() == []
        for i, (mapa, firma) in list(guardados.items())[:-1]:
            app.abrir(i)
            assert app.partida.mapa == mapa and huella(app.partida.game.frame) == firma
    finally:
        app.cerrar()


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch("explorar.messagebox.showerror") as error,
    ):
        probar(Path(tmp))
        error.assert_not_called()
    print("Selector, cinco modelos, original protegido y borrado verificados.")
