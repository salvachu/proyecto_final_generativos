# Mazmorras de Persia

Juega el primer nivel original de *Prince of Persia* o explora una variante creada por el world model. El original y los mundos V1–V4 usan la simulación de SDLPoP. En V5, un modelo de transiciones calcula cómo evoluciona el mundo al pulsar o soltar las teclas. Cada mundo tiene su propia partida y su propio mapa explorado.

## Versiones jugables

- [Versión 1 funcional](https://github.com/salvachu/proyecto_final_generativos/tree/version-1-funcional) conserva el juego, los pesos y la corrección de cámara que se probó con el Mundo 7.
- [Versión 2 optimizada](https://github.com/salvachu/proyecto_final_generativos/tree/version-2-optimizada). El juego descuenta del intervalo entre pasos el tiempo de dibujo y guardado, reutiliza la imagen de la pantalla y recoge pulsaciones breves de WASD entre dos pasos. Durante el juego en Windows solicita un temporizador de mayor precisión. Cada paso sigue guardándose en SQLite.
- [Versión 3 entrenada](https://github.com/salvachu/proyecto_final_generativos/tree/version-3-entrenada). Mantiene los controles de la V2 y usa un generador espacial reentrenado para las galerías de los mundos nuevos. Abre **Nivel 1 original** para comparar y **Generar nivel** dos veces para recorrer dos variantes.
- [Versión 4 · Misiones variadas](https://github.com/salvachu/proyecto_final_generativos/tree/version-4-misiones). **Generar nivel** crea una nueva disposición de la entrada, la espada, el guardia y la salida. La espada puede quedar arriba a la izquierda, arriba a la derecha, abajo a la izquierda o abajo a la derecha de la entrada.

- [Versión 5 · Dinámica aprendida](https://github.com/salvachu/proyecto_final_generativos/tree/version-5-dinamica). El planificador genera el mapa y un modelo de estado gobierna movimiento, combate e interacciones. El selector incluye los cinco generadores.

En una medición local de 100 pasos de la interfaz de Windows, con el mismo recorrido y el mismo estado e imagen finales, el intervalo medio pasó de 94,73 ms a 83,34 ms. El objetivo del motor era 83,33 ms. El percentil 95 pasó de 96,86 ms a 84,15 ms. Puedes repetir el recorrido con `python medir_interfaz.py` en el entorno del proyecto. Los tiempos dependen del equipo.

## Abrir y jugar

En la carpeta del proyecto en Windows, ejecuta lo siguiente en PowerShell.

```powershell
.\Abrir_demo.cmd
```

En una instalación nueva, usa Python 3.13 con Tk y crea el entorno una sola vez. El repositorio incluye el motor compilado para Windows x64 y los pesos necesarios para jugar.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install numpy Pillow h5py onnxruntime
.\Abrir_demo.cmd
```

- En **Nivel** aparece primero **Nivel 1 original** y después tus mundos en orden de creación. **Borrar nivel** aparece al seleccionar un mundo generado y pide confirmación antes de eliminar su partida.
- Elige **Modelo para generar** y pulsa **Generar nivel**. Puedes elegir **Dinámica aprendida (V5)**, **Misiones variadas (V4)**, **Reentrenado (V3)**, **Clásico (V2)** o **Inicial (V1)**. La selección se aplica a la siguiente creación. Cada mundo guardado se reanuda con la versión que lo creó.
- **A / D** o las flechas mueven al príncipe. **W** salta y **W + Shift** permite agarrarse a un borde. **S** sirve para agacharse o bajar. Frente a la espada, mantén **Shift** para recogerla. En combate, **Shift** ataca y **W** bloquea. Ante la puerta abierta, pulsa **W** para salir.
- **P** pausa o reanuda. **Espacio** reanuda en reposo. La sala dorada indica dónde estás. Pasa el cursor sobre otra sala descubierta para ver el destino y haz clic para viajar. El príncipe aparece en la sala elegida con su inventario y su vida. Pulsa **A** o **D** para seguir jugando.
- **Reintentar desde la entrada** empieza otro intento y conserva las salas descubiertas. Cerrar la ventana guarda el último paso confirmado. En Windows, la biblioteca está en `%LOCALAPPDATA%\PrinceOfPersiaMundos\mundos.sqlite3`.

## Qué genera el modelo

### Dinámica de la V5

Cada transición usa los controles, la geometría local y el estado del príncipe, el guardia y los objetos. Cinco redes neuronales predicen movimiento, reacción del guardia, efectos sobre la salud, interacción con objetos y cierre de rejas. Esas decisiones se aprendieron de 872 combinaciones etiquetadas por una simulación docente simplificada. Un árbol de regresión adicional aprendió el tiempo de desplazamiento con 2.830 cruces de celda de 86 partidas reales de SDLPoP. En 514 cruces de otras 17 partidas el error medio fue de 1,67 fotogramas, frente a 2,13 al asignar tres fotogramas a todos los cruces. [Medición del ritmo](resultados/ajuste_dinamica_v5.json)

Las posiciones se calculan por casillas y el dibujo interpola entre ellas con sprites del juego. En combate, acércate con la espada, pulsa **Shift** para atacar y **W** para bloquear. Pisa una placa junto a la espada para abrir la salida. En una repisa con espacio debajo puedes bajar con **S + Shift**. Los objetos recogidos, la vida del guardia y las losas caídas forman parte del estado persistente. La física y las animaciones de V5 son aproximaciones jugables del original.

Antes de entregar el mapa, una búsqueda de acciones usa el mismo modelo para encontrar un recorrido con recogida de espada y salida. Para repetir la prueba de 32 semillas, ejecuta `python comprobar_dinamica.py`. Para reproducir el entrenamiento, instala `requirements.txt` y ejecuta `python entrenar_dinamica.py --episodios datos/nivel1/episodes` con las grabaciones HDF5 del proyecto.

### Generación de la V4

En V4 un planificador neuronal genera las posiciones relativas de los objetivos, la galería de entrada y el perfil de alturas. La semilla fija uno de cuatro sectores para la espada. El modelo muestrea un plan dentro de ese sector. La red espacial de V3 propone el acabado de las columnas. Un ensamblador convierte el plan en salas nativas, enlaza las galerías en los extremos y conecta las placas cercanas a la espada con la puerta de salida. Hay recorridos que exigen volver por otra galería. SDLPoP simula al príncipe, las caídas, los objetos y el combate.

Antes de guardar cada mundo, el generador ejecuta una partida desde la entrada, detecta la animación de recogida de la espada y exige el evento de fin de nivel. Guarda en SQLite el mapa y la secuencia de teclas que lo resolvió. Si el jugador automático falla, se prueba otro plan. Puedes abrir el original y reanudar tus partidas antiguas desde el mismo selector.

### Cómo se generaban los mundos de V3

La tercera versión conservaba la ruta occidental de la espada y ampliaba galerías a partir del plano original.

1. La red espacial ONNX propone diez columnas por galería usando imágenes del motor, el terreno vecino, la dirección y la acción de avance. Las galerías pueden extender los accesos al guardia o los dos pisos del sector occidental. Antes o después del guardia, el relieve propuesto sirve para situar un pozo con pinchos entre dos zonas de carrera y aterrizaje.
2. Una segunda red, entrenada para reconstruir casillas ocultas de las salas del nivel 1, muestrea suelo, pilares, escombros, antorchas y partes del techo según las casillas próximas. El entrenamiento final usa las 21 salas del plano original. En una prueba previa con cuatro salas reservadas, la entropía cruzada fue 1,018.
3. El ensamblado conserva la estructura de las salas de misión, los enlaces entre plantas y los mecanismos originales. El método combina terreno aprendido y diseño original. Antes de ofrecer cada mundo, un jugador automático debe llegar al evento nativo de fin de nivel con las teclas normales.
4. SQLite guarda las acciones y los viajes. Al abrir una partida, la aplicación reproduce el historial y comprueba la imagen y el estado del motor. Se pueden retomar también los mundos de las versiones anteriores.

## Reproducir las pruebas

La V4 se entrenó con 65.536 planes sintéticos y 12.000 actualizaciones de pesos. Se seleccionó el checkpoint con 4.096 planes de validación y se evaluó con otros 8.192 planes. La entropía cruzada en prueba fue 1,022 frente a 1,229 al elegir uniformemente entre las opciones permitidas. Esta métrica mide la predicción del plan. La jugabilidad se comprueba por separado con el motor. [Entrenamiento V4](resultados/ajuste_mision.json) · [Recorridos V4](resultados/pruebas_misiones_v4.json)

```powershell
.\.venv\Scripts\python.exe entrenar_misiones.py
.\.venv\Scripts\python.exe comprobar_misiones.py --mundos 64 --salida pruebas_v4_locales.json
```

El primer comando reproduce el entrenamiento con PyTorch. El segundo genera mundos y reproduce cada solución desde cero en un segundo proceso del juego. En las 64 semillas de la prueba se completaron 64 mundos con 64 configuraciones de terreno distintas al ignorar los acabados del suelo. En 16 mundos la espada quedó en cada uno de los cuatro sectores. También se completaron las ocho semillas de 2147483640 a 2147483647. Para jugar basta con los pesos incluidos en el repositorio.

### Pruebas de V3

En V3 se compararon tres ajustes de la cabeza espacial partiendo de los pesos de V2. Se usaron recorridos de entrenamiento de 512 mundos, ejemplos de galerías de otros 1.024 mapas docentes y capturas del nivel original. La selección usó 12 mundos de validación. En otros 48 mundos reservados para la evaluación final, el acierto de la siguiente columna con las columnas anteriores conocidas pasó del 67,4 % al 84,8 %. En los 222 ejemplos de cruce de sala de esa prueba, la entropía cruzada bajó de 1,614 a 1,315. Para el modelo de detalle se conservaron los pesos anteriores tras comparar el entrenamiento con salas reflejadas en cinco particiones. [Resultados del generador](resultados/ajuste_espacial.json) · [Resultados del modelo de detalle](resultados/ajuste_teselas.json)

```powershell
.\.venv\Scripts\python.exe comprobar_palacio.py
.\.venv\Scripts\python.exe evaluar_mazmorras.py --salida pruebas_locales.json
```

La prueba recorre el original y ocho mapas diferentes, verifica los enlaces bidireccionales y comprueba que solo se pueda viajar a salas conocidas desde la partida. También prueba la reanudación y, en encuentros aislados con el motor, la recogida de la espada y su uso frente a un guardia.

En una evaluación adicional con semillas 76100 a 76123, SDLPoP llegó a la salida en las 24 variantes entregadas por la V3. Hubo 24 configuraciones distintas al comparar la posición y el relieve de las galerías nuevas, agrupando los elementos decorativos e ignorando los números de sala. En tres semillas el motor aceptó la primera propuesta. El generador necesitó una media de 2,67 propuestas por nivel, la misma que V2 en esas semillas. [Recorridos y firmas del terreno](resultados/pruebas_variantes_v3.json)

Para reproducir el entrenamiento, instala `requirements.txt`. Ejecuta `entrenar_salas.py` para la red espacial y `entrenar_teselas.py` para el modelo de detalle. En `resultados/` están el checkpoint de PyTorch `mundo_espacial.pt`, la exportación completa `mundo_salas.onnx`, las dos partes que usa la interfaz (`contexto_sala.onnx` y `columnas_sala.onnx`) y los pesos de detalle `teselas_nivel1.npz`. En Linux compila el motor con el parche actualizado siguiendo `sdlpop-recorder/README.md` en una carpeta nueva.

La entrega histórica v1.0.0 generaba pasillos y un sótano al descubrirlos. Sus experimentos y entregables siguen disponibles en la [memoria de generación](output/pdf/Memoria_generacion.pdf), la [evaluación visual](PREDICCION.md) y la [entrega histórica v1.0.0](https://github.com/salvachu/proyecto_final_generativos/releases/tag/v1.0.0).

## Referencias

- Snodgrass y Ontañón investigan cómo incorporar el movimiento del jugador en la generación de niveles. En este proyecto la comprobación de movimiento se realiza directamente con el motor. [Player Movement Models for Video Game Level Generation, IJCAI 2017](https://www.ijcai.org/proceedings/2017/105)
- El formato de salas y la simulación física proceden de SDLPoP, con el parche de captura distribuido en clase. [Código del motor, revisión utilizada](https://github.com/NagyD/SDLPoP/tree/f7be2e939375d369d26e1d10bcdd5ca74d3002a2)
