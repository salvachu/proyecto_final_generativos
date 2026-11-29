"""Amplía el world model visual con una salida autorregresiva de terreno."""

import argparse
import json
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from niveles import MOTOR, RECURSO, Game, ModeloColumnas, MotorTemporal, certificar
from salas import (
    ABAJO,
    ARRIBA,
    DERECHA,
    INICIAL,
    IZQUIERDA,
    MISMA,
    PASILLO,
    VACIO,
    reducir,
    rol,
    tokens,
)


def muestra(prev, actual, botones, mapa, origen, destino, tipo, dir_, grupo):
    return (
        prev,
        actual,
        botones,
        tokens(mapa, origen) if origen else [VACIO] * 10,
        tipo,
        dir_,
        tokens(mapa, destino),
        grupo,
    )


def recoger(lote):
    motor = MotorTemporal()
    docente = ModeloColumnas((MOTOR / RECURSO).read_bytes())
    ejemplos = []
    try:
        for seed in lote:
            mapa = docente.generar(seed)
            total = mapa[2048]
            previo = None

            def observar(antes, mask, despues):
                nonlocal previo
                origen, destino = antes.state[1], despues.state[1]
                actual = reducir(antes.rgb)
                bits = [(mask >> j) & 1 for j in range(5)]
                if previo is None:
                    ejemplos.append(muestra(actual, actual, [0] * 5, mapa, 0, 1, 0, INICIAL, seed))
                    if seed % 8:
                        # El arranque original tiene una única postura. Permitir que
                        # cada galería interior sirva también de terreno inicial.
                        for destino_inicial in range(2, total - 1):
                            ejemplos.append(
                                muestra(
                                    actual,
                                    actual,
                                    [0] * 5,
                                    mapa,
                                    0,
                                    destino_inicial,
                                    0,
                                    INICIAL,
                                    seed,
                                )
                            )
                elif origen != destino or antes.index % 41 == 0:
                    ejemplos.append(
                        muestra(
                            previo,
                            actual,
                            bits,
                            mapa,
                            origen,
                            destino,
                            rol(destino, total),
                            DERECHA if origen != destino else MISMA,
                            seed,
                        )
                    )
                previo = actual

            certificar(motor, mapa, seed, observar)
    finally:
        motor.cerrar()
    return ejemplos


def guardar_lote(semillas, carpeta):
    """Guarda las capturas de un lote para repetir ajustes sin simularlo otra vez."""
    path = carpeta / f"lote-{semillas[0]}-{semillas[-1]}-{len(semillas)}.npz"
    if not path.exists():
        ejemplos = recoger(semillas)
        with tempfile.NamedTemporaryFile(dir=carpeta, delete=False, suffix=".npz") as archivo:
            temporal = Path(archivo.name)
        try:
            np.savez_compressed(
                temporal,
                semillas=semillas,
                **{f"c{i}": np.stack(col) for i, col in enumerate(zip(*ejemplos))},
            )
            temporal.replace(path)
        finally:
            temporal.unlink(missing_ok=True)
    with np.load(path) as datos:
        if not np.array_equal(datos["semillas"], semillas):
            raise ValueError(f"Las semillas del lote no coinciden en {path}")
    return path


def semillas_ajuste(mundos, adicionales):
    semillas = list(range(31000, 31000 + mundos))
    siguiente = semillas[-1] + 1
    while len(semillas) < mundos + adicionales:
        if siguiente % 8:
            semillas.append(siguiente)
        siguiente += 1
    return semillas


def lotes_guardados(semillas, carpeta):
    carpeta.mkdir(parents=True, exist_ok=True)
    lotes = [semillas[i : i + 8] for i in range(0, len(semillas), 8)]
    with ProcessPoolExecutor(4) as pool:
        futuros = [pool.submit(guardar_lote, lote, carpeta) for lote in lotes]
        for i, futuro in enumerate(futuros, 1):
            yield futuro.result()
            if i % 8 == 0 or i == len(lotes):
                print(f"Capturas disponibles: {i}/{len(lotes)} lotes", flush=True)


def leer_lotes(archivos):
    for path in archivos:
        with np.load(path) as datos:
            yield from zip(*(datos[f"c{i}"] for i in range(8)))


def galerias_de_entrenamiento(cantidad):
    """Pares de galerías contiguas con el contexto visual que recibe el generador jugable."""
    original = (MOTOR / RECURSO).read_bytes()
    docente = ModeloColumnas(original)
    motor = MotorTemporal()
    referencias = []
    try:
        with Game(motor.ruta, 1, 47) as juego:
            for sala in (2, 3, 5, 6):
                previa = reducir(juego.travel(sala).rgb)
                referencias.append((previa, reducir(juego.step(()).rgb)))
    finally:
        motor.cerrar()
    for i in range(cantidad):
        semilla = 810000 + i
        mapa = docente.generar(semilla)
        for destino in range(2, mapa[2048] - 1):
            ant, act = referencias[(i + destino) % len(referencias)]
            yield muestra(
                ant, act, [0, 1, 0, 0, 0], mapa, destino - 1, destino, PASILLO, DERECHA, -semilla
            )


def originales():
    mapa = (MOTOR / RECURSO).read_bytes()
    base = Path("datos/compactos")
    muestras = []
    for ep in json.loads((base / "indice.json").read_text("utf8"))["episodios"]:
        # Las partidas de prueba del modelo visual no intervienen en el ajuste.
        if ep["conjunto"] != "entrenamiento":
            continue
        with np.load(base / f"{ep['semilla']}.npz") as f:
            rgb, acciones, salas = f["rgb"], f["botones"], f["salas"]
        for t in range(1, len(acciones)):
            a, b = map(int, salas[t : t + 2])
            if a == b and t % 57:
                continue
            enlaces = mapa[1952 + 4 * (a - 1) : 1956 + 4 * (a - 1)]
            if a != b and b not in enlaces:
                continue
            direccion = MISMA if a == b else (IZQUIERDA, DERECHA, ARRIBA, ABAJO)[enlaces.index(b)]
            tipo = {1: 0, 9: 2, 2: 3}.get(b, 1)
            muestras.append(
                muestra(
                    rgb[t - 1], rgb[t], acciones[t], mapa, a, b, tipo, direccion, -ep["semilla"]
                )
            )
    return muestras


def separar_inferencia(directorio):
    """Exporta la parte visual común a todas las columnas y el decodificador."""
    import onnx

    completo = directorio / "mundo_salas.onnx"
    grafo = onnx.load(completo).graph
    # La primera normalización de la cabeza consume el contexto visual de MundoEspacial.
    (normalizacion,) = [n for n in grafo.node if n.op_type == "LayerNormalization"]
    contexto = normalizacion.input[0]
    onnx.utils.extract_model(
        str(completo),
        str(directorio / "contexto_sala.onnx"),
        ["anterior", "actual", "botones"],
        [contexto],
    )
    onnx.utils.extract_model(
        str(completo),
        str(directorio / "columnas_sala.onnx"),
        [contexto, "vecina", "rol", "direccion", "prefijo"],
        ["logits"],
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mundos", type=int, default=96)
    p.add_argument("--extra-entrenamiento", type=int, default=428)
    p.add_argument("--pasos", type=int, default=8000)
    p.add_argument(
        "--galerias-docentes",
        type=int,
        default=1024,
        help="Mundos adicionales para ejemplos de galerías adyacentes.",
    )
    p.add_argument(
        "--cache",
        type=Path,
        default=Path(tempfile.gettempdir()) / "persia-espacial-v3" / "capturas",
    )
    p.add_argument("--referencia", type=Path, default=Path("resultados/referencia_v2.pt"))
    p.add_argument("--salida", type=Path, default=Path("resultados"))
    args = p.parse_args()
    if (
        args.mundos < 1
        or args.extra_entrenamiento < 0
        or args.pasos < 1
        or args.galerias_docentes < 0
    ):
        p.error("Usa al menos un mundo y un paso de ajuste, y cero o más mundos adicionales.")
    args.salida.mkdir(exist_ok=True, parents=True)
    semillas = semillas_ajuste(args.mundos, args.extra_entrenamiento)
    prueba = list(range(60000, 60384, 8))
    if set(semillas).intersection(prueba):
        p.error("Las semillas de prueba deben quedar fuera del ajuste.")
    muestras = originales()
    muestras.extend(galerias_de_entrenamiento(args.galerias_docentes))
    for grupo in (semillas, prueba):
        muestras.extend(leer_lotes(lotes_guardados(grupo, args.cache)))
    ajustar(args, muestras)


def ajustar(args, muestras):
    import torch
    from torch.nn import functional as F

    from modelo import MundoEspacial

    torch.set_num_threads(3)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Preparando {len(muestras)} ejemplos en {device}", flush=True)
    modelo = MundoEspacial()
    referencia = torch.load(args.referencia, map_location="cpu", weights_only=True)["modelo"]
    modelo.load_state_dict(referencia)
    modelo.to(device).eval()
    grupos = np.array([m[-1] for m in muestras])
    prueba = np.flatnonzero(np.isin(grupos, range(60000, 60384, 8)))
    validacion = (grupos > 0) & (grupos % 8 == 0)
    val = np.setdiff1d(np.flatnonzero(validacion), prueba)
    train = np.flatnonzero(~validacion)

    def imagenes(lote, campo):
        rgb = torch.as_tensor(np.stack([m[campo] for m in lote]), device=device)
        return rgb.permute(0, 3, 1, 2).float() / 255

    botones, vecina, tipo, dir_, objetivo = [
        torch.as_tensor(np.stack([m[c] for m in muestras]), device=device) for c in range(2, 7)
    ]
    botones = botones.float()
    vecina, tipo, dir_, objetivo = [t.long() for t in (vecina, tipo, dir_, objetivo)]
    ant, act = imagenes(muestras[:1], 0), imagenes(muestras[:1], 1)
    # El codificador compartido con la predicción RGB permanece congelado.
    with torch.no_grad():
        bloques = []
        for i in range(0, len(muestras), 64):
            lote = muestras[i : i + 64]
            bloques.append(
                modelo.contexto_visual(imagenes(lote, 0), imagenes(lote, 1), botones[i : i + 64])
            )
        latente = torch.cat(bloques)
    path = args.salida / "mundo_espacial.pt"

    def logits(i):
        return modelo.terreno(latente[i], vecina[i], tipo[i], dir_[i], objetivo[i])

    @torch.no_grad()
    def medir(indices):
        scores = logits(indices)
        errores = F.cross_entropy(scores.transpose(1, 2), objetivo[indices], reduction="none")
        cruza = dir_[indices] >= DERECHA
        return dict(
            entropia=errores.mean().item(),
            entropia_cruces=errores[cruza].mean().item(),
            acierto=(scores.argmax(-1) == objetivo[indices]).float().mean().item(),
            cruces=int(cruza.sum().item()),
        )

    base_val = medir(val)
    cruces = train[(dir_[train] >= DERECHA).cpu().numpy()]
    reales = train[grupos[train] > -810000]
    historial = []
    mejor = float("inf")
    # Misma arquitectura de inferencia. Variar el inicio, la tasa y la mezcla
    # de cruces permite seleccionar sobre mundos completos, sin tocar el test.
    for semilla, tasa, n_cruces in ((175, 0.0008, 40), (317, 0.0005, 64), (911, 0.00035, 48)):
        torch.manual_seed(semilla)
        rng = np.random.default_rng(semilla)
        modelo.load_state_dict(referencia)
        optim = torch.optim.AdamW(modelo.terreno.parameters(), lr=tasa)
        ciclo = torch.optim.lr_scheduler.CosineAnnealingLR(optim, args.pasos, eta_min=tasa * 0.08)
        mejor_variante = float("inf")
        ultimo_mejor = 0
        curva = []
        for paso in range(1, args.pasos + 1):
            i = np.concatenate([rng.choice(reales, 128 - n_cruces), rng.choice(cruces, n_cruces)])
            scores = logits(i)
            loss = F.cross_entropy(scores.transpose(1, 2), objetivo[i])
            optim.zero_grad(set_to_none=True)
            loss.backward()
            optim.step()
            ciclo.step()
            if paso % 400 and paso != args.pasos:
                continue
            medidas = medir(val)
            puntuacion = (medidas["entropia"] + medidas["entropia_cruces"]) / 2
            curva.append(dict(paso=paso, **medidas))
            if puntuacion < mejor_variante:
                mejor_variante, ultimo_mejor = puntuacion, paso
            if puntuacion < mejor:
                mejor = puntuacion
                torch.save(dict(modelo=modelo.state_dict(), paso=paso, semilla=semilla), path)
            if paso - ultimo_mejor >= 2000:
                break
        historial.append(
            dict(semilla=semilla, tasa=tasa, cruces_por_lote=n_cruces, validacion=curva)
        )
        print(f"Candidato {semilla}: {paso} actualizaciones; mejor paso {ultimo_mejor}", flush=True)
    modelo.load_state_dict(referencia)
    base_prueba = medir(prueba)
    elegido = torch.load(path, map_location=device, weights_only=True)
    modelo.load_state_dict(elegido["modelo"])
    fin_val, fin_prueba = medir(val), medir(prueba)
    modelo.cpu().eval()
    from torch import nn

    class Exportar(nn.Module):
        def __init__(self, red):
            super().__init__()
            self.red = red

        def forward(self, anterior, actual, botones, vecina, rol, direccion, prefijo):
            return self.red.predecir_sala(
                anterior, actual, botones, vecina, rol, direccion, prefijo
            )

    entradas = (
        ant[:1].cpu(),
        act[:1].cpu(),
        botones[:1].float().cpu(),
        vecina[:1].long().cpu(),
        tipo[:1].long().cpu(),
        dir_[:1].long().cpu(),
        objetivo[:1].long().cpu(),
    )
    nombres = ["anterior", "actual", "botones", "vecina", "rol", "direccion", "prefijo"]
    torch.onnx.export(
        Exportar(modelo),
        entradas,
        args.salida / "mundo_salas.onnx",
        dynamo=False,
        input_names=nombres,
        output_names=["logits"],
        opset_version=17,
    )
    separar_inferencia(args.salida)
    import onnxruntime as ort

    sesion = ort.InferenceSession(
        str(args.salida / "mundo_salas.onnx"), providers=["CPUExecutionProvider"]
    )
    ref = Exportar(modelo)(*entradas).detach().numpy()
    out = sesion.run(None, dict(zip(nombres, [a.numpy() for a in entradas])))[0]
    np.testing.assert_allclose(ref, out, rtol=1e-4, atol=2e-5)
    with np.load("datos/compactos/47000.npz") as f:
        Image.fromarray(f["rgb"][0]).save(args.salida / "contexto_entrada.png")
    baseline = np.bincount(objetivo[train].cpu().numpy().ravel(), minlength=24) + 1
    constante = float(-np.log(baseline / baseline.sum())[objetivo[val].cpu().numpy()].mean())
    datos = dict(
        ejemplos_entrenamiento=len(train),
        ejemplos_validacion=len(val),
        mundos_docentes=args.mundos + args.extra_entrenamiento,
        mundos_validacion=len(np.unique(grupos[val])),
        entropia_cruzada_validacion=fin_val["entropia"],
        mundos_entrenamiento_simulados=len(set(grupos[train][grupos[train] > 0])),
        mundos_docentes_adicionales_sin_simulacion=args.galerias_docentes,
        ejemplos_prueba=len(prueba),
        mundos_prueba=len(set(grupos[prueba])),
        seleccion=dict(semilla=elegido["semilla"], paso=elegido["paso"]),
        validacion_referencia=base_val,
        validacion_final=fin_val,
        prueba_referencia=base_prueba,
        prueba_final=fin_prueba,
        candidatos=historial,
        referencia_frecuencias=constante,
        error_max_exportacion=float(np.max(np.abs(ref - out))),
    )
    (args.salida / "ajuste_espacial.json").write_text(json.dumps(datos, indent=2), "utf8")
    print("Comparación final de prueba:", base_prueba, fin_prueba, flush=True)


if __name__ == "__main__":
    main()
