# Plan: la notebook de entrenamiento y las métricas del informe

14/11/2026 · Desafío Nº 1 de Aprendizaje por Refuerzo II · entrega: 13/12/2026

Este plan dice cómo armar la notebook que entrena al robot en simulación, qué mide y qué figuras, tablas y fragmentos de código van al informe. Parte de la consigna `docs/uba-2026-mia-ar2-dp.pdf`, que cito como [DP]. El diseño del problema (simulador, observación, acciones, máscara, recompensa, curriculum) ya está en `plan_robot_navegacion.md`, que acá llamo "el plan del robot"; no lo repito. Si los dos documentos difieren sobre la notebook o las métricas, vale este.

**Estado (15/11/2026):** la notebook está escrita (`entrenamiento_auditable.py` es la fuente; `tools/ejecutar_notebook.py` genera el `.ipynb` y la ejecuta). `SMOKE` corre de punta a punta en unos 100 s con 31 pruebas que pasan, y `INFORME` rehace las mismas tablas desde los CSV. El contrato con SB3 de la sección 5.4 se verificó contra sb3-contrib 2.9.0 (el adaptador implementa `env_method("action_masks")`). Todavía no hay una corrida `FULL`. Los rendimientos de la sección 6 siguen siendo estimaciones: la medición de `SMOKE` dio unos 17.000 pasos por segundo con 256 entornos, y la CPU rinde algo más que la GPU.

## Índice

1. [Qué pide la consigna y con qué se cumple](#1-qué-pide-la-consigna-y-con-qué-se-cumple)
2. [Qué se entrega](#2-qué-se-entrega)
3. [La notebook: bloques y modos](#3-la-notebook-bloques-y-modos)
4. [Contenido sección por sección](#4-contenido-sección-por-sección)
5. [Decisiones de implementación](#5-decisiones-de-implementación)
6. [Experimentos y corridas](#6-experimentos-y-corridas)
7. [Métricas](#7-métricas)
8. [Figuras y tablas del informe](#8-figuras-y-tablas-del-informe)
9. [El informe](#9-el-informe)
10. [Orden de construcción y fechas](#10-orden-de-construcción-y-fechas)
11. [Dónde corre](#11-dónde-corre)
12. [Riesgos propios de la notebook](#12-riesgos-propios-de-la-notebook)
13. [Preguntas abiertas y próximo paso](#13-preguntas-abiertas-y-próximo-paso)

---

## 1. Qué pide la consigna y con qué se cumple

| Ítem de [DP] | Qué pide | Con qué se cumple | Dónde se produce |
| --- | --- | --- | --- |
| Enunciado | Un script en Python que resuelva un problema real con PPO, RLHF, MARL, TD3, SAC o IL | Notebook con PPO y máscara de acciones, más su copia `.py` | Toda la notebook |
| a | Bibliotecas de entornos o entorno propio | Entorno propio: simulador 2D en lote | Secciones 3 a 6 |
| b | PDF de 3 carillas o más, con lo más relevante del código | Informe de 6 a 8 carillas con 4 fragmentos de código | [Sección 9](#9-el-informe) |
| c | Explicar el problema, cómo se abordó y los inconvenientes con su solución | Tres secciones del informe; los inconvenientes salen de una bitácora que se lleva desde el primer día | [Sección 9](#9-el-informe) |
| d | Al menos 2 gráficos de convergencia: recompensa contra episodios o pasos. Se puede suavizar con media móvil | F1 y F2, y además F4 | Sección 10 de la notebook |
| e | Comparar al menos 2 agentes | E1 compara 3 agentes; E0 compara 2 juegos de hiperparámetros | Secciones 9 a 12 |
| f | El script funciona. En lo posible, en Google Colab | Modo `SMOKE`, con botón para abrirlo en Colab | [Sección 3](#3-la-notebook-bloques-y-modos) |
| Recuadro | PDF al campus; grupo de 1 a 4; URL del repositorio en el PDF; 13/12/2026 | Carátula del informe; repositorio público con una etiqueta de entrega | [Sección 9](#9-el-informe) |

Leer la consigna con cuidado cambia tres cosas respecto de lo que decía el plan del robot.

1. **Los gráficos de convergencia son de recompensa, no de éxito.** El plan del robot ofrecía "éxito y recompensa contra pasos". La consigna pide recompensa. Los dos gráficos obligatorios pasan a ser de retorno por episodio; la curva de éxito queda como tercera figura.
2. **La notebook tiene que andar sola en Colab.** Eso obliga a que sea un único archivo: sin módulos propios que importar y sin archivos que tengan que existir de antemano. Los mapas se generan dentro de la notebook a partir de semillas.
3. **La comparación de agentes conviene cubrirla dos veces.** E1 compara tres agentes que se diferencian solo en la máscara. Creo que eso cumple el ítem e, pero el ejemplo de la consigna es "TD3 vs TD3 variando hiperparámetros". Sumo E0, que compara los hiperparámetros de este plan contra los del paper, para tener una comparación que calce con el ejemplo al pie de la letra. Cuesta 3 corridas.

El docente pidió validar el desafío por correo antes de avanzar [S1 00:20:29]. Ese correo es el lugar para preguntar si tres variantes de máscara cuentan como agentes distintos.

---

## 2. Qué se entrega

| Pieza | Archivo | Para qué |
| --- | --- | --- |
| Notebook | `entrenamiento_auditable.ipynb` | El script de la consigna |
| Copia en texto | `entrenamiento_auditable.py`, generada con `jupytext` | Cumple "script en Python" al pie de la letra y permite ver diferencias entre versiones |
| Notebook ejecutada | `runs/<id>/notebook_ejecutada.ipynb` y `.html` | La evidencia: código y salidas juntos |
| Registros | `runs/<id>/**/train.csv`, `val.csv`, `eval_episodios.csv` | De acá salen todas las figuras y tablas |
| Políticas finales | Un checkpoint por corrida, más los pesos del actor en `.npz` | Repetir la evaluación sin reentrenar |
| Figuras y tablas | `runs/<id>/figuras/`, `runs/<id>/tablas/`, `numeros.json` | Lo que cita el informe |
| Informe | `informe/informe.pdf` | Lo que se sube al campus |
| Repositorio | URL pública, con la etiqueta `entrega-v1` | La consigna pide la URL en el PDF |

---

## 3. La notebook: bloques y modos

![La notebook: cinco bloques, tres modos y lo que llega al informe](plan_notebook_img/01_flujo_notebook.svg)

La notebook mantiene las 16 secciones (0 a 15) del plan del robot. Se agrupan en cinco bloques y se corre en uno de tres modos. El modo es un parámetro de la primera celda.

| | `SMOKE` | `FULL` | `INFORME` |
| --- | --- | --- | --- |
| Para qué sirve | Demostrar que todo el recorrido funciona (ítem f) | Producir los resultados | Rehacer las figuras y tablas del informe sin entrenar |
| Dónde corre | Colab o cualquier CPU | La máquina con GPU | Colab o cualquier CPU |
| Agentes | Sin máscara y máscara avanzada | Todos los de E0 a E4 | Los de la corrida `FULL` publicada |
| Semillas | 1 | 5 en E1; 3 en el resto | — |
| Entornos y pasos | 256 entornos; 300.000 pasos por agente; niveles N0 a N2 | 1024 entornos; 10 millones de pasos por corrida | — |
| Tiempo (estimación) | De 5 a 10 minutos | De 2 a 16 horas, según el rendimiento medido | Menos de 1 minuto |
| Qué deja | Las mismas figuras y tablas, con la leyenda "SMOKE: no son los resultados del informe" | Todo | Las figuras y tablas del informe |

Tres puntos sobre los modos:

- **`SMOKE` usa el mismo código que `FULL`.** Solo cambian números de la configuración. Así, que `SMOKE` ande en Colab dice algo sobre `FULL`.
- **`SMOKE` entrena dos agentes, no uno.** El plan del robot preveía uno. Con dos, quien abra la notebook en Colab ve los dos gráficos de convergencia y una comparación, que es lo que pide la consigna. No prometo que en 300.000 pasos se note la diferencia entre agentes.
- **`INFORME` es nuevo.** Lee los CSV de la corrida `FULL`, que quedan en el repositorio, y vuelve a dibujar las figuras del informe. Le permite al docente comprobar en Colab que las figuras salen de esos registros, sin esperar un entrenamiento de horas. Los CSV pesan poco: unas 150 filas por corrida.

Al abrirla en Colab, la notebook arranca en `SMOKE`.

---

## 4. Contenido sección por sección

Las columnas S, F e I dicen si la sección corre en `SMOKE`, `FULL` e `INFORME`.

| # | Sección | Contenido concreto | S | F | I | Qué deja |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | Portada | Qué hace la notebook, los tres modos, cómo auditarla, métricas y umbrales fijados de antemano, límite de la reproducibilidad en GPU | ✓ | ✓ | ✓ | — |
| 1 | Entorno | Instala versiones fijas si está en Colab; si no, solo las comprueba. Versiones, GPU, commit de git, semillas, identificador de la corrida | ✓ | ✓ | ✓ | `entorno.json`, `pip_freeze.txt` |
| 2 | Configuración | Un diccionario base y los cambios de cada modo. Lo convierte en un objeto inmutable y calcula su hash | ✓ | ✓ | ✓ | `config.json` + hash |
| 3 | Simulador | Simulador de referencia (un entorno, bucles simples) y simulador en lote | ✓ | ✓ | | — |
| 4 | Pruebas del simulador | Las 8 pruebas de la sección 6.4 del plan del robot. Si una falla, la notebook se detiene | ✓ | ✓ | | Tabla de pruebas, figuras de episodios |
| 5 | Entorno de RL | Estimador de pose, memoria, observación, recompensa, fin de episodio, las tres máscaras, curriculum, registro por episodio, adaptador para SB3 | ✓ | ✓ | | — |
| 6 | Pruebas del entorno | Observación en [−1, 1]; máscara nunca vacía en 100.000 estados; ninguna acción prohibida ejecutada; episodios truncados bien marcados | ✓ | ✓ | | Tabla de pruebas |
| 7 | Mapas | Genera los bancos desde sus semillas si no están, valida que cada mapa tenga camino, comprueba el hash | ✓ | ✓ | | Muestra de mapas, hashes |
| 8 | Líneas de base | Política aleatoria, aleatoria con cada máscara y heurística, en el banco de validación y en el de evaluación | ✓ | ✓ | | Tabla T0 |
| 9 | Entrenamiento | Bucle sobre experimentos, agentes y semillas. Mide el rendimiento antes de empezar | ✓ | ✓ | | `train.csv`, `val.csv`, checkpoints |
| 10 | Curvas | Lee los CSV y dibuja F1 a F4 y las figuras de diagnóstico | ✓ | ✓ | ✓ | Figuras |
| 11 | Evaluación final | El último checkpoint de cada corrida sobre los 600 mapas | ✓ | ✓ | lee | `eval_episodios.csv`, T1, F5, F6 |
| 12 | Ablaciones | E2 (se evalúa, no se entrena), E3 y E4 | | ✓ | lee | T2, T3, F8 |
| 13 | Episodios de muestra | Trayectorias de cada agente sobre 3 mapas fijos | ✓ | ✓ | | F7 |
| 14 | Exportación | Pesos a C y a `.npz`, vectores dorados, prueba de paridad | | ✓ | | `policy_weights.h`, `golden_vectors.json` |
| 15 | Cierre | Manifiesto de hashes, `numeros.json`, informe de la corrida | ✓ | ✓ | ✓ | `MANIFEST.sha256`, `RUN_REPORT.md` |

En `INFORME`, las secciones 11 y 12 no evalúan: leen los CSV ya publicados.

Tamaño esperado: de 1.200 a 1.500 líneas de código, algo más que las 1.000 a 1.300 del plan del robot, por el registro por episodio y el modo `INFORME`. Es una estimación.

---

## 5. Decisiones de implementación

### 5.1 Un solo archivo

Todo el código vive en la notebook. No hay `import` de módulos propios. Es lo que permite abrirla en Colab con un clic y lo que le deja al auditor un único documento para leer.

El costo es que no hay una carpeta de pruebas aparte: las pruebas son celdas, y una prueba que falla detiene la ejecución.

### 5.2 Configuración

La sección 2 define un diccionario base (el del apéndice A del plan del robot) y tres juegos de cambios, uno por modo. Los parámetros de `papermill` solo pueden elegir el modo, los experimentos, las semillas y el dispositivo. Ningún número aparece suelto en otra celda.

Cada agente de cada experimento es un juego de cambios sobre la configuración base, con nombre. Por ejemplo: `E1/sin_mascara` cambia `mascara.variante`; `E0/hp_paper` cambia `gamma` y `ent_coef`. La tabla de agentes se imprime en la notebook.

### 5.3 Los tres agentes de E1 comparten todo menos la máscara

Los tres se entrenan con la misma clase, `MaskablePPO`. El agente sin máscara recibe una máscara con todas las acciones permitidas. Así la única diferencia entre agentes es la función de máscara, y nadie puede atribuir el resultado a diferencias entre `PPO` y `MaskablePPO`.

La recompensa es la misma para los tres. Por eso sus curvas de retorno se pueden comparar entre sí.

### 5.4 Contrato con Stable-Baselines3

Es el punto con más riesgo y se prueba el primer día, antes de escribir el simulador.

- El entorno en lote se presenta como un entorno vectorizado de SB3.
- `MaskablePPO` pide las máscaras llamando al método `action_masks` de cada entorno. El adaptador tiene que contestar esa llamada con las N máscaras.
- Al terminar un episodio, el entorno se reinicia solo y devuelve la primera observación del episodio siguiente. La última observación del episodio terminado va en `infos`, junto con la marca de truncado.

Esto lo escribo de memoria: hay que leerlo en el código de la versión instalada.

**Prueba del primer día.** Un entorno mínimo de 5 acciones donde la máscara deja una sola acción buena. Tiene que cumplirse que el agente lo resuelve, que nunca se ejecuta una acción prohibida y que el valor de un episodio truncado se calcula con la observación terminal.

**Invariante permanente.** En cada paso, el entorno comprueba que la acción recibida estaba permitida por la máscara del agente. El contador de violaciones va al CSV y tiene que ser 0 en todas las corridas.

Si la integración no anda el 16/11, se pasa al plan B1 o B2 de la sección 9.3 del plan del robot.

### 5.5 Registro por episodio dentro del entorno

La recompensa media que informa SB3 (`ep_rew_mean`) promedia los últimos 100 episodios. Con 1024 entornos terminan entre 400 y 6.000 episodios por actualización, así que esos 100 son una muestra chica y sesgada hacia los episodios cortos. No sirve para el gráfico de convergencia.

El entorno lleva la cuenta él mismo: retorno acumulado, largo, resultado, y la suma de cada término de la recompensa por episodio. Un callback vacía esos acumuladores al final de cada actualización y escribe una fila en `train.csv`. Cada fila resume todos los episodios terminados en esos 65.536 pasos.

### 5.6 Episodios que vencen todos juntos

Al empezar, los 1024 entornos arrancan en el mismo paso. Un agente sin entrenar agota el tiempo en casi todos, y los 1024 episodios vencen en el mismo paso.

Según recuerdo, SB3 calcula el valor de cada episodio truncado con una pasada de la red por entorno, dentro de un bucle de Python. Mil pasadas en un solo paso frenarían el entrenamiento.

La mitigación es barata: el primer episodio de cada entorno arranca con una cantidad de pasos ya consumidos sorteada entre 0 y 149. Hay que medir si alcanza. Si no alcanza, es un motivo más para el plan B2.

### 5.7 Semillas

Cada corrida recibe una semilla de la lista declarada. Con ella se siembran Python, numpy, PyTorch, el generador del entorno y SB3.

La evaluación usa semillas propias, que no dependen de la semilla de entrenamiento y son las mismas para todos los agentes. Todos se evalúan sobre los mismos mapas, con las mismas ganancias y los mismos errores sorteados por episodio.

### 5.8 Mapas dentro de la notebook

Los bancos se generan en CPU con numpy a partir de tres semillas (entrenamiento, validación y evaluación). Las coordenadas se guardan en milímetros enteros. Así el hash de cada banco sale igual en cualquier máquina, y la notebook puede generarlo en Colab y comprobarlo contra el hash que figura en la configuración.

Cada mapa guarda también el largo de su camino más corto, que sale de la validación. Se usa después para la métrica de eficiencia.

En `SMOKE` los bancos son más chicos (500 mapas por nivel en lugar de 20.000) y tienen otro hash, declarado aparte.

### 5.9 Checkpoints y pesos

De cada corrida se guarda el último checkpoint, que es el que se reporta. No se elige el mejor.

El checkpoint de SB3 es un archivo que ejecuta código al cargarse. Para que un auditor pueda repetir la evaluación sin cargar un archivo así, la notebook guarda además los pesos del actor en `.npz`, que son solo números, e incluye una función de unas 15 líneas que calcula la red con numpy. La sección 11 puede evaluar con cualquiera de las dos vías, y una prueba comprueba que dan las mismas acciones.

### 5.10 Medir el rendimiento antes de entrenar

La sección 9 empieza con una medición de un minuto: pasos por segundo del simulador solo, del simulador con la red, y del entrenamiento completo, con 256, 1024 y 4096 entornos, en GPU y en CPU. El resultado queda en la notebook y decide cuántos entornos usar.

Es posible que la CPU rinda parecido a la GPU: la red es chica y SB3 pasa las observaciones por numpy en cada paso. Si pasa eso, se usa la CPU y se dice.

---

## 6. Experimentos y corridas

Los experimentos son los de la sección 11 del plan del robot, más E0. Una corrida es un agente entrenado con una semilla.

| Exp. | Qué compara | Agentes | Semillas | Corridas nuevas | Qué aporta al informe |
| --- | --- | --- | --- | --- | --- |
| **E1** | La máscara | Sin máscara, simple, avanzada | 0 a 4 | 15 | F1, F2, F3, T1. Cumple los ítems d y e |
| **E0** | Los hiperparámetros | Los de este plan (γ = 0,99; entropía 0,005) contra los del paper (γ = 0,999; entropía 0,001), ambos con máscara avanzada | 0 a 2 | 3 | F4. Cumple el ítem e al pie de la letra |
| **E2** | Qué aporta cada parte | La política avanzada de E1, evaluada con cuatro recortes | 0 a 4 | 0 (solo evalúa) | T2 |
| **E3** | El hardware | H0, H1 y HS, con máscara avanzada | 0 a 2 | 6 | T3, F8 |
| **E4** | La aleatorización | Con y sin aleatorización de dominio | 0 a 2 | 3 | Una fila de T2 |

Donde una comparación necesita la máscara avanzada en H0 con los hiperparámetros de este plan, reutiliza las corridas de E1 con las mismas semillas.

**Total:** 27 corridas de 10 millones de pasos, 270 millones de pasos.

| Rendimiento del entrenamiento | Una corrida | Las 27 corridas en serie |
| --- | --- | --- |
| 50.000 pasos por segundo (el objetivo) | ~3,5 minutos | ~1,5 horas |
| 5.000 pasos por segundo (diez veces menos) | ~35 minutos | ~15 horas |

Son cuentas sobre un rendimiento que todavía no medí. A eso se suman la validación periódica y la evaluación final, que son cortas.

**Orden de ejecución:** E1, E0, E3, E4. E2 no entrena. Si el tiempo no alcanza, E1 y E0 solos ya cumplen la consigna.

**E0 con cuidado.** Solo cambian γ y el coeficiente de entropía. Los demás valores por defecto del paper (un entorno, lotes de 64, 10 pasadas) no se pueden llevar a un simulador en lote sin que la corrida tarde horas. El informe tiene que decir que E0 no reproduce la configuración completa del paper.

**Dos configuraciones congeladas.** Los experimentos de simulación se corren con la configuración `v1`, que se congela el 22/11 con una etiqueta de git. Si el robot llega al corte del 30/11, la identificación del sistema cambia los rangos de aleatorización y da una configuración `v2`. La política que va al robot se entrena con `v2`. Si las 27 corridas tardan menos de 2 horas, se repiten con `v2` y el informe reporta esas; si tardan más, el informe reporta `v1`, y lo dice.

---

## 7. Métricas

### 7.1 Unidades

- **Paso:** un paso de decisión (mover, frenar, medir y decidir). Es la unidad del eje horizontal de todas las curvas.
- **Episodio:** desde un reinicio hasta la llegada, el choque o los 150 pasos.
- **Retorno:** la suma sin descuento de las recompensas de un episodio. Es el "Reward" de la consigna.
- **Corrida:** un agente entrenado con una semilla.

Para leer el retorno hace falta una escala. Con la recompensa de la sección 7.4 del plan del robot, un episodio suma: de 10 a 20 por llegar, según los pasos usados; hasta unos 8 por progreso, según la distancia inicial; −10 por chocar; y entre −3 y −6 de costo de tiempo si agota los 150 pasos. Un agente que casi siempre llega debería promediar más de 12, y uno que casi siempre choca, menos de 0. Son cuentas sobre el diseño de la recompensa; los valores reales los dan las líneas de base.

### 7.2 Durante el entrenamiento

Una fila de `train.csv` por actualización de PPO, es decir, cada 65.536 pasos (unas 153 filas por corrida).

| Métrica | Definición | Para qué |
| --- | --- | --- |
| Retorno medio | Media del retorno de los episodios terminados en la actualización. También desvío y percentiles 10, 50 y 90 | F1: la curva de convergencia de la consigna |
| Largo medio | Media de pasos por episodio | Diagnóstico |
| Éxito, choque, tiempo agotado, llegada falsa | Fracción de los episodios terminados que acaba de cada forma. Suman 1 | Entender por qué se mueve el retorno |
| Términos de la recompensa | Media por episodio de cada término: progreso, proximidad, tiempo, llegada y choque | Detectar una recompensa mal balanceada |
| Uso de acciones | Fracción de pasos con cada una de las 5 acciones; fracción de giros | Ver cuánto cuesta girar para mirar |
| Acciones bloqueadas | Fracción de pasos en que la máscara bloquea cada acción | Saber cuánto decide la máscara y cuánto la red |
| Acciones riesgosas elegidas | Fracción de pasos en que el agente ejecuta una acción que la máscara avanzada habría bloqueado | Ver qué aprende a evitar el agente sin máscara. En el agente con máscara avanzada tiene que ser 0 |
| Diagnóstico de PPO | KL aproximada, fracción recortada, entropía, pérdida del crítico, varianza explicada, tasa de aprendizaje | Detectar un entrenamiento inestable |
| Nivel | Nivel del curriculum vigente | Marcar los cambios de nivel en las curvas |
| Costo | Pasos por segundo y tiempo de reloj acumulado | T5 |

La entropía no se compara entre agentes: una máscara que deja menos acciones baja la entropía sin que el agente haya aprendido nada.

### 7.3 Validación periódica

Cada 500.000 pasos (20 puntos por corrida), la política determinista corre sobre los 120 mapas del banco de validación. Se guarda en `val.csv`: retorno medio, éxito, choque, tiempo agotado y pasos medios de los episodios exitosos.

Esta es la curva que permite comparar agentes, porque los mapas son los mismos durante toda la corrida y para todos los agentes.

Con 120 episodios, cada punto de éxito de una semilla tiene un error de unos ±5 puntos porcentuales. El promedio de las semillas lo baja. El banco de validación tiene además otro uso: elegir hiperparámetros. El banco de evaluación no se toca para eso.

### 7.4 Evaluación final

El último checkpoint de cada corrida, con política determinista, sobre los 600 mapas del banco de evaluación. `eval_episodios.csv` tiene una fila por episodio; las tablas se calculan desde ahí.

| Métrica | Definición | Cómo se agrega |
| --- | --- | --- |
| Éxito | El robot declara la llegada a tiempo y la distancia verdadera es de 0,15 m o menos | Por semilla; después media y desvío entre semillas |
| Éxito limpio | Éxito sin ningún contacto. En H0 coincide con el éxito | Igual |
| Choque, tiempo agotado, llegada falsa | Las otras tres formas de terminar. Con el éxito suman 100 % | Igual |
| Pasos | Pasos de decisión del episodio. Se reporta sobre los episodios exitosos y sobre todos | Media por semilla; después media y desvío |
| Tiempo nominal | Pasos ponderados por su duración: el avance largo cuenta 2 | Igual |
| Fracción de giros | Giros sobre pasos totales | Igual |
| Eficiencia del camino | Distancia recorrida sobre el largo del camino más corto, en episodios exitosos. 1 es lo ideal | Mediana por semilla |
| Retorno | El mismo retorno del entrenamiento, con política determinista | Media por semilla |
| Por dificultad | Todas las anteriores, separadas en las 6 dificultades del banco | F5 |

El camino más corto sale de una búsqueda sobre una grilla de 2 cm, que lo alarga un poco. La eficiencia sirve para comparar agentes entre sí, no como valor absoluto.

Los pasos se reportan sobre los episodios exitosos porque un agente que choca enseguida tiene episodios cortos, y eso no es una virtud.

### 7.5 Convergencia

Tres números por corrida, que resumen las curvas:

| Métrica | Definición |
| --- | --- |
| Pasos hasta el umbral | Primer punto de validación con éxito de 80 % o más que se sostiene en el punto siguiente. Resolución: 0,5 millones de pasos. Si no llega, se anota "no llega" |
| Área bajo la curva | Promedio del éxito de validación sobre los 20 puntos. Premia aprender antes |
| Retorno final | Retorno de validación en el último punto |

El 80 % se fija ahora, antes de entrenar. Para cada agente se reporta cuántas semillas llegan al umbral y la mediana de pasos entre las que llegan.

### 7.6 Estadística

- **La unidad es la semilla.** El resultado de un agente es la media de sus semillas, con el desvío entre ellas, el mínimo y el máximo. Las figuras muestran además cada semilla.
- **Intervalo por semilla.** Cada porcentaje de una semilla lleva su intervalo de Wilson al 95 %. Con 600 episodios y un éxito de 90 %, es de unos ±2,4 puntos.
- **No se juntan los episodios de todas las semillas** en un solo intervalo: eso trataría como independientes episodios de una misma política y achicaría el error de más.
- **Criterio de comparación**, fijado en el plan del robot: un agente supera a otro si la diferencia de medias es mayor que la suma de los desvíos. Con 5 semillas el desvío mismo es una estimación gruesa; si dos agentes quedan cerca, el informe dice que no se pueden separar.
- **Se reportan todas las semillas y el último checkpoint.** No se descarta ninguna corrida.

### 7.7 Cómo leer las curvas de recompensa

![Dos curvas de recompensa: por qué hacen falta las dos](plan_notebook_img/02_curvas_convergencia.svg)

- **El curriculum corta la curva de entrenamiento.** En cada cambio de nivel los mapas se vuelven más difíciles y el retorno baja. La curva F1 marca los cambios con líneas verticales y el epígrafe lo explica. Sin eso, parece que el agente desaprende.
- **La curva de validación no tiene ese problema.** Mide siempre los mismos mapas. Por eso van las dos.
- **Entrenamiento y validación no dan el mismo número.** En el entrenamiento la política explora; en la validación elige la acción más probable.
- **El retorno no se compara entre niveles de hardware.** En H1 un contacto no termina el episodio, así que los episodios suman distinto. E3 se compara con éxito y pasos, no con retorno.
- **Media móvil.** Cada punto de F1 ya promedia cientos o miles de episodios. Se dibuja el punto crudo en trazo fino y, encima, una media móvil de 5 actualizaciones. El epígrafe dice la ventana.

---

## 8. Figuras y tablas del informe

### 8.1 Figuras

| # | Figura | Ejes y series | Qué responde | Va en |
| --- | --- | --- | --- | --- |
| **F1** | Convergencia en entrenamiento, E1 | Retorno medio por episodio contra pasos. Tres agentes; media y banda de ± un desvío entre 5 semillas; cambios de nivel marcados | ¿Los agentes convergen? ¿Cuál aprende antes? Ítems d y e | Cuerpo |
| **F2** | Convergencia en validación, E1 | Retorno en los 120 mapas fijos contra pasos. Tres agentes; líneas horizontales para la heurística y la política aleatoria con máscara | ¿Cuánto aporta el aprendizaje sobre la máscara sola? Ítems d y e | Cuerpo |
| **F3** | Éxito en validación, E1 | Éxito contra pasos, tres agentes, con el umbral de 80 % marcado | ¿Cuántos pasos hasta el umbral? | Cuerpo |
| **F4** | Convergencia, E0 | Retorno de validación contra pasos, dos juegos de hiperparámetros | ¿Pesan los hiperparámetros que cambié respecto del paper? Ítems d y e | Cuerpo |
| **F5** | Éxito por dificultad | Éxito en cada una de las 6 dificultades; un punto por semilla y la media, por agente | ¿Dónde se separan los agentes? | Cuerpo |
| **F6** | Cómo terminan los episodios | Una barra apilada por agente: éxito, choque, tiempo agotado, llegada falsa | ¿De qué fallan? | Anexo |
| **F7** | Trayectorias | 3 mapas fijos × 3 agentes, con el recorrido y los puntos donde giró para mirar | ¿Qué hace el agente? | Cuerpo, una sola |
| **F8** | Niveles de hardware, E3 | Éxito y pasos de H0, H1 y HS; un punto por semilla | ¿Alcanza con girar el chasis? | Cuerpo |
| **F9** | Simulación contra robot | Éxito simulado y real por disposición, con intervalos | ¿Cuánto se pierde al transferir? | Cuerpo, si hay robot |
| D1–D3 | Diagnóstico | KL, entropía, varianza explicada; términos de la recompensa; uso de acciones | ¿El entrenamiento fue sano? | Notebook; al anexo si explican un inconveniente |

Los dos gráficos de convergencia que exige la consigna son F1 y F2. F4 es el tercero.

### 8.2 Tablas

| # | Tabla | Filas y columnas |
| --- | --- | --- |
| **T0** | Líneas de base sin aprendizaje | Política aleatoria, aleatoria con máscara simple, aleatoria con máscara avanzada, heurística × éxito, choque, pasos, retorno |
| **T1** | Resultado principal. Equivale a la Tabla 1 del paper | 3 agentes × éxito (media ± desvío, mínimo y máximo), choque, tiempo agotado, pasos, fracción de giros, eficiencia, pasos hasta el umbral, semillas que llegan |
| **T2** | Ablaciones. Equivale a la Tabla 2 del paper | Política completa; sin la regla de los hombros; sin sonar; sin el rumbo de la cámara; máscara sola con política aleatoria; sin aleatorización × éxito, choque, pasos |
| **T3** | Niveles de hardware | H0, H1, HS × éxito, éxito limpio, pasos, tiempo nominal |
| **T4** | Configuración | Hiperparámetros, semillas, hash de la configuración y de los bancos de mapas |
| **T5** | Costo | GPU, pasos por segundo, minutos por corrida, horas totales |

T1 lleva al lado los números del paper (43,7 ± 20,9; 64,1 ± 23,1; 98,8 ± 0,2), con la aclaración de que el robot, los sensores y los mapas son distintos y los números no se comparan uno a uno.

### 8.3 Reglas de dibujo

- **Un color y un trazo por agente**, iguales en todas las figuras y definidos una sola vez en la configuración. El trazo distinto (lleno, rayas, puntos) hace que la figura se lea impresa en gris.
- **Paleta apta para daltonismo.**
- **Eje horizontal en millones de pasos de decisión**, con la misma escala en F1 a F4.
- **Cada epígrafe dice** cuántas semillas hay, qué es la banda, la ventana de la media móvil y el identificador de la corrida.
- **Formato:** SVG para la notebook y PDF vectorial para el informe. Letra legible al tamaño final.
- **Nombre de archivo estable:** `F1_convergencia_entrenamiento.svg`. La carpeta es la de la corrida.

### 8.4 Ninguna cifra se copia a mano

La sección 15 escribe `numeros.json` con cada cifra que el informe cita (por ejemplo `E1.avanzada.exito_media`) y las tablas en Markdown. El informe las incluye desde esos archivos. Si se reentrena con la configuración `v2`, el informe se rehace sin tipear un número.

Si hay que resignar algo por tiempo, esto es lo primero que se saca: las tablas se copian a mano y se revisan una vez contra la notebook.

---

## 9. El informe

La consigna pide 3 carillas como mínimo. Propongo de 6 a 8, más un anexo.

| # | Sección | Carillas | Contenido | Ítem de [DP] |
| --- | --- | --- | --- | --- |
| — | Encabezado | — | Título, integrantes, URL del repositorio con la etiqueta de entrega, enlace para abrir la notebook en Colab, identificador de la corrida | Recuadro |
| 1 | El problema | ½ | Navegar hasta un objetivo con un robot de dos motores, un sonar fijo y una cámara cenital. Qué se toma del paper y qué se adapta | c |
| 2 | Cómo se abordó | 1½ | Entorno propio, observación, acciones, recompensa, máscara, PPO, curriculum. Un diagrama. Media carilla para lo que la materia no dio: máscara de acciones, curriculum y recompensa por diferencia de potencial | a, c |
| 3 | Código relevante | 1 | Cuatro fragmentos de hasta 25 líneas, cada uno con el enlace a su lugar en el repositorio | b |
| 4 | Resultados | 2 | F1, F2, F3 y T1; F4; F5 o T2; F8 o T3. Las líneas de base de T0 | d, e |
| 5 | Inconvenientes y cómo se resolvieron | 1 | De 4 a 6 casos de la bitácora, cada uno con su evidencia | c |
| 6 | Del simulador al robot | 1 | F9 y la brecha, si el robot llegó al corte. Si no, un párrafo de trabajo en curso | — |
| 7 | Conclusiones y límites | ½ | Qué se puede afirmar y qué no | — |
| A | Anexo | Libre | F6, T4, T5, figuras de diagnóstico, cómo reproducir | f |

**Los cuatro fragmentos de código:**

1. La función de la máscara avanzada, con sus seis reglas.
2. El paso del entorno en lote: recompensa y fin de episodio.
3. El adaptador para SB3 y la creación de `MaskablePPO` con sus hiperparámetros.
4. El bucle de entrenamiento sobre agentes y semillas.

**La bitácora.** El ítem c pide los inconvenientes encontrados y su solución. Reconstruirlos en diciembre de memoria es difícil. Desde el primer día se lleva `informe/bitacora.md`, con una fila por problema:

| Fecha | Qué pasó | Evidencia | Causa | Qué se cambió | Efecto |
| --- | --- | --- | --- | --- | --- |

La evidencia es un identificador de corrida, una figura o un mensaje de error. Ya hay dos candidatos, que salieron del simulador de juguete de la versión web y hay que confirmar en el simulador real: un sonar angosto al frente no ve una esquina al costado del camino, y de ahí salió la regla de mirar los hombros; y un hueco de 25 cm es intransitable para un robot de 24 cm de diámetro, y de ahí sale validar cada mapa.

**Reglas de redacción**, que siguen lo que pidió el docente para el desafío libre [S4 02:07:40–02:09:17]:

- Cada resultado se compara contra una línea de base sin aprendizaje.
- Se reportan todas las semillas.
- Los resultados negativos van al informe. Si la máscara avanzada no supera a la simple, se dice.
- Lo que es estimación o no se pudo comprobar se marca.

**Cómo se arma el PDF.** `informe/informe.md` se convierte con `pandoc`, que ya se usa para la versión web del plan del robot. Queda por decidir si se pasa por LaTeX o por HTML e impresión a PDF.

---

## 10. Orden de construcción y fechas

Las etapas siguen los hitos del plan del robot: M1 el 20/11, M2 el 27/11 y M7 el 11/12. Cada una termina con algo que se puede ejecutar.

| Etapa | Fechas | Qué se construye | Secciones | Listo cuando |
| --- | --- | --- | --- | --- |
| 1 · Integración | 15/11 | Repositorio, imagen con versiones fijas, entorno mínimo en lote con `MaskablePPO`, bitácora | 0, 1, 2 | El agente resuelve el entorno mínimo; 0 acciones prohibidas ejecutadas; hay una primera medición de pasos por segundo |
| 2 · Simulador | 16 y 17/11 | Simulador de referencia, simulador en lote, sus pruebas y figuras | 3, 4 | Las 8 pruebas pasan; los dos simuladores dan las mismas trayectorias |
| 3 · Entorno de RL | 18/11 | Estimador, memoria, observación, recompensa, máscaras, curriculum, registro por episodio | 5, 6 | Las pruebas pasan; `train.csv` se escribe con una política aleatoria |
| 4 · Mapas y líneas de base | 19/11 | Bancos con hash; política aleatoria, con máscara y heurística | 7, 8 | La heurística resuelve N1. Si no, hay un error antes de entrenar |
| 5 · Primer entrenamiento | 20/11 (M1) | Bucle de entrenamiento, validación periódica, curvas F1 a F3 | 9, 10 | `SMOKE` corre de punta a punta en la máquina propia y en Colab; máscara avanzada con éxito de 90 % o más en N0 a N2 con una semilla |
| 6 · Curriculum completo | 21 y 22/11 | Una semilla con los 10 millones de pasos; búsqueda corta de hiperparámetros en N2; evaluación final y T1 | 11 | Configuración `v1` congelada con etiqueta de git |
| 7 · Corrida `FULL` | 23 al 25/11 | E1, E0, E3 y E4; evaluaciones de E2; trayectorias | 12, 13 | 27 corridas con sus registros; ninguna descartada |
| 8 · Cierre | 26 y 27/11 (M2) | Exportación, manifiesto, `numeros.json`, modo `INFORME` | 14, 15 | `INFORME` rehace las figuras en una sesión nueva de Colab; borrador del informe con los resultados de simulación |
| 9 · Robot | 28/11 al 7/12 | Reentrenar con la configuración `v2` si el robot llegó al corte; notebook de análisis de los ensayos | — | Política `v2` exportada; F9 |
| 10 · Informe | 8 al 11/12 (M7) | Informe final | — | PDF con todos los ítems de la [sección 1](#1-qué-pide-la-consigna-y-con-qué-se-cumple) |
| 11 · Verificación | 12/12 | Abrir el enlace de Colab que figura en el PDF en una sesión nueva y correr `SMOKE` | — | Corre sin tocar nada. Se sube al campus |

Dos avisos:

- **La primera semana es exigente.** Son seis días para tener simulador, entorno y primer entrenamiento. Si el 20/11 no está, lo primero que se recorta es E3 y E4, no las pruebas del simulador.
- **El borrador del informe queda el 27/11**, con los resultados de simulación. Así el corte del 30/11 no pone en riesgo la entrega: si el robot no llega, el informe ya existe.

---

## 11. Dónde corre

**En la máquina propia.** PyTorch, SB3 y Jupyter son código de terceros, así que corren en un contenedor: sin red, de solo lectura, con un usuario sin privilegios, con la carpeta `runs/` como única carpeta con escritura y con versiones fijas por hash. La imagen se construye en dos pasos: uno descarga los paquetes y otro los instala sin red.

`papermill` ejecuta la notebook dentro del contenedor y deja la copia ejecutada. No necesita red: el kernel de Jupyter habla por la interfaz local, que sigue existiendo. Hay que darle carpetas temporales con escritura para Jupyter y matplotlib.

**Editar.** Un servidor de Jupyter al que se entra por el navegador necesita un puerto abierto, y eso choca con el contenedor sin red. Propongo editar la copia `.py` con cualquier editor y ejecutar con `papermill`. Si querés el modo interactivo, hay que decidir cómo: es la pregunta 5.

**Mac.** La Mac no le pasa la GPU a Docker. En la Mac se desarrolla y se corre `SMOKE` en CPU; `FULL` corre en la máquina con GPU. Docker Desktop se abre solo para correr y se cierra después.

**Colab.** Corre en una máquina de Google, no en la tuya, así que la regla del contenedor no aplica. La primera celda instala versiones fijas de `sb3-contrib` y sus dependencias y usa el PyTorch que Colab ya trae. Eso hace que la versión de PyTorch en Colab no sea la de la corrida `FULL`; la notebook lo imprime. La GPU gratuita que se usó en la cursada es una T4 [V04 01:31].

**Kaggle.** El docente lo recomendó para entrenamientos largos en segundo plano [S3 02:08:41]. Queda como alternativa si la máquina con GPU no está disponible.

**Repositorio.** La consigna pide su URL. El botón de Colab necesita que sea público y esté en GitHub. Al repositorio va solo la carpeta del desafío: no van el material de la cursada, los videos, las transcripciones ni el PDF del paper. El enlace del informe apunta a la etiqueta `entrega-v1`, para que abra la versión entregada y no una posterior.

---

## 12. Riesgos propios de la notebook

Los riesgos del proyecto están en la sección 15 del plan del robot. Estos son los de la notebook y el informe.

| # | Riesgo | Prob. | Impacto | Mitigación | Plan B |
| --- | --- | --- | --- | --- | --- |
| 1 | El entorno en lote no se integra con `MaskablePPO` como espero | Media | Alto | Etapa 1: se prueba antes de escribir el simulador | Planes B1 y B2 del plan del robot |
| 2 | El rendimiento es mucho menor que el objetivo | Media | Medio | Medición en la sección 9; reinicios desfasados | Menos experimentos (E1 y E0); 3 semillas en lugar de 5, dicho en el informe |
| 3 | La curva de entrenamiento confunde por los saltos del curriculum | Alta | Medio | F2 sobre mapas fijos; cambios de nivel marcados | — |
| 4 | El agente sin máscara no aprende los niveles difíciles | Media | Bajo | Es el resultado del paper; se reporta | — |
| 5 | Con 5 semillas no se separan la máscara simple y la avanzada | Media | Medio | Criterio fijado antes; todas las semillas a la vista | Decir que no se separan |
| 6 | Colab cambia sus versiones y `SMOKE` deja de andar | Media | Alto | Versiones fijas; verificación del 12/12 en sesión nueva | Kaggle; instrucciones para correrlo en la máquina propia |
| 7 | La sesión de Colab se corta | Baja | Bajo | `SMOKE` dura minutos; `INFORME`, segundos | — |
| 8 | Elegir hiperparámetros mirando el banco de evaluación | Baja | Alto | Banco de validación aparte; el de evaluación se usa una vez | — |
| 9 | Reentrenar con `v2` cambia los números del informe a último momento | Media | Medio | `numeros.json`; regla de las dos configuraciones | Reportar `v1` y decirlo |
| 10 | La recompensa moldeada sube sin que suba el éxito | Media | Medio | Términos de la recompensa en el registro; el éxito al lado del retorno | Simplificar la recompensa |
| 11 | Un error en el registro por episodio falsea las curvas | Baja | Alto | Prueba: los episodios de `train.csv` suman lo mismo que un conteo independiente en un entorno chico | — |
| 12 | La notebook queda demasiado larga para leerla | Media | Bajo | Portada con mapa de secciones; pruebas y figuras junto al código que prueban | — |
| 13 | No se llevó la bitácora y la sección de inconvenientes queda pobre | Media | Medio | Empieza en la etapa 1; una fila por problema | Reconstruir desde el historial de git |

---

## 13. Preguntas abiertas y próximo paso

| # | Pregunta | Qué cambia |
| --- | --- | --- |
| 1 | ¿El desafío es individual o en grupo? | Integrantes en el informe y reparto del trabajo |
| 2 | ¿Dónde va el repositorio? ¿Puede ser público en GitHub? | La URL del informe y el botón de Colab |
| 3 | ¿Qué sistema operativo y qué GPU tiene la máquina de entrenamiento? ¿Tiene Docker con acceso a la GPU? | Cómo se empaqueta la corrida `FULL` |
| 4 | ¿El docente acepta tres variantes de máscara como agentes distintos? | Cuánto pesa E0 en el informe. Va en el correo de validación |
| 5 | ¿Querés editar la notebook de forma interactiva o alcanza con editar el `.py` y ejecutar? | Cómo se arma el contenedor de desarrollo |
| 6 | ¿El docente dio alguna plantilla o formato para el PDF? | El armado del informe. No encontré ninguna en `docs/` |

**Próximo paso:** la etapa 1. Es un día de trabajo y despeja el riesgo más grande: si el entorno en lote se integra con `MaskablePPO` y cuántos pasos por segundo da.

**Fuentes:** [DP] es `docs/uba-2026-mia-ar2-dp.pdf`. Los códigos [S1], [S3], [S4] y [V04] son los de `resumen_materia_AR2.md`. Las secciones citadas "del plan del robot" son de `plan_robot_navegacion.md`.
