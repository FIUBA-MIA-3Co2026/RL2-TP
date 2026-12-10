# Plan: robot diferencial que navega con PPO y máscara de acciones, del simulador al ESP32-S3

14/11/2026 · revisión 4 del 7/12/2026 · Desafío de Aprendizaje por Refuerzo II · entrega: 13/12/2026

Este plan adapta el paper de Tsampazis et al. (2023) a un robot de dos motores con un ESP32-S3 y un sonar fijo, localizado por una cámara cenital. El robot no lleva cámara ni servo: gira sobre su eje para mirar con el sonar. La cámara va fija sobre la arena, conectada a la PC, y le da al robot su posición, su rumbo y la posición del objetivo. El entrenamiento se hace entero en una notebook de Jupyter que un tercero puede auditar, sobre un simulador 2D propio que corre en lote en la GPU. La simulación sola ya cumple la consigna del desafío; el robot real es la segunda mitad y tiene un punto de corte el 30/11.

**Estado:** es un plan, no hay código escrito. Los números de hardware (tamaño de los pasos, tiempos, umbrales, errores de la cámara) son valores iniciales de diseño: se reemplazan por mediciones en la etapa de identificación del sistema. Donde algo es una estimación mía, lo digo.

**Versión navegable:** https://claude.ai/artifact/GscooBYSnxD6EKR1mFEyJS

**Al 7/12/2026:**
- La simulación está entrenada (corrida `FULL_c9d1c8d2`).
- El hardware del robot se probó con `firmware/prueba_hw/`.
- La cámara del setup A está calibrada.

Faltan el firmware de navegación y las herramientas de PC: la revisión 4 los planifica.

**Al 8/12/2026:**
- **Firmware y herramientas.** El firmware de navegación y las herramientas de PC andan. El robot navega en modo `REMOTO` con la política `f82d285c` (E3/H1 s0), sin reentrenar.
- **Ensayos en la arena real.** Sin obstáculos y con una caja, llegó en las 23 corridas, sin ningún contacto. Con dos cajas llegó en 7 de 10, y sin contacto en 3. Resultados y lo que se aprendió en la [sección 12.7](#127-resultados-en-la-arena-real-812); el reporte del día es `informe/reporte_2026-12-08.md`.

## Revisión 4: firmware con WiFi, OTA y política intercambiable

7/12/2026. Esta revisión completa el firmware y las herramientas de PC ([sección 13](#13-firmware-y-herramientas-de-pc)). No cambia la simulación ni la formulación del problema.

| Tema | Revisión 3 | Revisión 4 |
| --- | --- | --- |
| Base del firmware | ESP-IDF | Arduino-ESP32 2.0.17 en PlatformIO, la base de `firmware/prueba_hw/`, que ya se probó en el robot |
| Conexión | WiFi, sin más detalle | Credenciales en `.env`, ignorado por git, que se inyectan al compilar. mDNS y anuncio por UDP, sin IP fijas |
| Actualización del firmware | Por USB | Por WiFi (OTA): la PC empuja el binario por HTTP, con vuelta atrás automática. El USB queda para recuperar el robot |
| Pesos de la red | Compilados en `policy_weights.h` | Paquete `.pol` en LittleFS, que se carga por WiFi sin recompilar. Trae los parámetros del contrato y sus vectores dorados |
| Motor de inferencia | Fijo, 36 → 64 → 64 → 5 | Perceptrón genérico: los tamaños y las activaciones salen del paquete |
| Modo `REMOTO` | El robot manda el sonar; la PC arma la observación y decide | El robot arma siempre la observación y la máscara; solo la decisión va a la PC |
| Parada | Comando de la PC y pulsador | Comando de la PC y latido. El pulsador no se usa |

La idea central: el firmware tiene un **contrato** fijo y una **política** que se enchufa.
- El contrato es la observación de 36 valores, la máscara de 5 bits y la acción, con el código que las arma.
- Cambiar de modelo es subir un archivo; cambiar el contrato es una versión nueva del firmware.

## Revisión 3: cámara cenital y giro del chasis en lugar del servo

**Corrección.** La revisión 2 puso la cámara a bordo del robot. Fue una mala lectura mía: lo que pediste era lo contrario. Esta revisión deja una sola cámara, la cenital, y saca todo lo que dependía de la cámara a bordo. Mantiene el otro cambio: sin servo, el chasis de tres ruedas gira sobre su eje para observar.

**Sí, el chasis puede reemplazar al servo, y con la cámara cenital el reemplazo sale mejor.** El costo principal de girar un chasis sin encoders es no saber cuánto giró. La cámara cenital mide el rumbo del robot en cada paso, así que ese error no se acumula.

![Girar para mirar: el chasis hace de servo y la memoria guarda lo visto](plan_robot_img/11_girar_para_mirar.svg)

### Qué cambió respecto de la revisión 1

| Tema | Revisión 1 | Revisión 3 |
| --- | --- | --- |
| Distancia y ángulo al objetivo | Cámara cenital en la PC + marcadores | Igual |
| Lecturas laterales del sonar | Servo que barre a ±45° | El chasis gira 30° por paso; una memoria de 12 sectores guarda lo que ya miró |
| Rumbo del robot | Lo mide la cámara; solo se usa para el ángulo al objetivo | Lo mide la cámara; además ubica cada lectura del sonar y corrige cada giro |
| Ritmo de control | Tick continuo de 100 ms | Paso de decisión: mover, frenar, medir y decidir (de 0,6 a 1,4 s) |
| Acciones | 6 primitivas de velocidad, con arcos | 5 primitivas de desplazamiento fijo, sin arcos |
| Observación | 18 valores × 2 instantes | 36 valores de un solo instante, con la memoria por sectores |
| Piezas a sumar | Servo, capacitor, resistencias y 2 microswitches | Resistencias, un capacitor y marcadores impresos. Opcional: 2 microswitches |
| Presupuesto de entrenamiento | 30 millones de ticks | 10 millones de pasos de decisión |

**De la revisión 2 queda** lo que venía de girar el chasis: el paso de decisión, las cinco primitivas, la memoria por sectores y la regla de la máscara que obliga a mirar los costados antes de avanzar. **Se va** lo que venía de la cámara a bordo: la baliza de color y su detector, la búsqueda del objetivo, el giroscopio como pieza recomendada y la medición a mano de los ensayos.

Los niveles de hardware quedan así: H0 es lo que ya tenés (sonar fijo, con la cámara cenital), H1 suma dos microswitches y HS es la variante con servo, que queda solo en simulación como referencia.

### Servo o giro del chasis

| Aspecto | Servo | Giro del chasis |
| --- | --- | --- |
| Piezas | Servo, soporte, capacitor y un pin de PWM | Ninguna |
| Riesgo eléctrico | Picos de corriente que pueden reiniciar el ESP32 | No agrega |
| Tiempo para mirar a un lado | ~0,1 s, sin mover el robot | Un paso completo (~0,6 s) y otro para volver |
| Costados del camino | Los mide en cada parada | Solo si el robot gira a mirarlos. La máscara lo exige antes de avanzar |
| Precisión del ángulo | Buena (±5°) | Cada giro sale con error (±20 %, supuesto inicial). La cámara mide el rumbo después de cada paso y el giro siguiente lo corrige |
| Efecto sobre la pose | Ninguno | El robot cambia de rumbo; la cámara lo mide |
| Seguridad de la maniobra | No aplica | Al girar en el lugar el robot no sale de su círculo de barrido |
| Qué hay que modelar | El calendario del barrido y la vibración del servo | El error de cada giro, que la propia cámara mide |

Mi lectura: el giro del chasis es la mejor opción para este hardware. Cuesta tiempo por episodio, no piezas. Hay dos puntos a tener en cuenta.

- **Pasos.** Un sonar angosto que mira al frente no ve una esquina que queda al costado del camino. Lo comprobé en el simulador de juguete de la versión web: el robot avanzaba con el frente libre y rozaba el canto de una caja. Por eso la máscara exige haber mirado a ±30° antes de avanzar. Eso cuesta pasos: en ese mismo simulador, una ruta de 32 pasos armada con una regla simple tuvo 16 giros para mirar, 5 giros para cambiar de rumbo y 11 avances. Es una sola ruta y sin ruido, no una medición. La tomo como indicio de que cerca de la mitad de los pasos van a ser giros para mirar.
- **Dependencia de la cámara.** El rumbo sale de la cámara cenital. Si la cámara pierde al robot, los giros vuelven a ser a ciegas. Como el robot está quieto cuando mide, puede esperar otro cuadro; igual, el simulador entrena con una fracción de pasos sin pose.

El experimento E3 compara en simulación el giro del chasis contra el servo, antes de comprar nada.

### Tres consecuencias que se desprenden

1. **El robot mide quieto.** Sin encoders no se sabe a qué ángulo apunta el sonar mientras el robot gira, y la pose de la cámara llega con retardo. Por eso cada decisión es un paso completo: mover, frenar, medir y decidir. Con el robot quieto, el sonar apunta a un rumbo conocido y el retardo de la cámara deja de importar. El repo de Sapienza también frenaba para medir, pero su simulador no. Acá el simulador usa el mismo paso que el robot.
2. **La cámara hace tres trabajos.** Localiza al robot durante la navegación, mide cada primitiva en la calibración y hace de árbitro en los ensayos. Eso ahorra trabajo manual. También obliga a comprobar la cámara contra una cinta métrica, porque el robot y el árbitro usan la misma medición.
3. **El robot no es autónomo.** Decide a bordo, pero necesita que la PC le mande su pose en cada paso, como un GPS de interior. Es el esquema del repo de Sapienza. El paper no resuelve este punto: toma la distancia y el ángulo al objetivo directamente del simulador.

### Supuestos de esta revisión

Cambiar cualquiera no rompe el plan; están como preguntas en la [sección 18](#18-próximos-pasos-y-preguntas-abiertas).

- Hay una cámara que se puede fijar sobre la arena y conectar a la PC. El robot no lleva cámara.
- Sobre el robot se puede pegar un marcador impreso de unos 8 cm, horizontal y a la vista de la cámara.
- La cámara localiza solo al robot y al objetivo. Los obstáculos los detecta el sonar, como en el paper. Si la cámara también informara los obstáculos, el sonar sobraría y el problema sería otro.
- El chasis gira sobre el punto medio entre las dos ruedas motrices.
- No hay encoders.
- La red corre primero en la PC y después en el ESP32.
- El simulador es propio y 2D, no Webots.

## Índice

- [Revisión 4: firmware con WiFi, OTA y política intercambiable](#revisión-4-firmware-con-wifi-ota-y-política-intercambiable)
- [Revisión 3: cámara cenital y giro del chasis en lugar del servo](#revisión-3-cámara-cenital-y-giro-del-chasis-en-lugar-del-servo)

1. [Objetivo, alcance y criterios de éxito](#1-objetivo-alcance-y-criterios-de-éxito)
2. [Punto de partida: el paper y el repo de Sapienza](#2-punto-de-partida-el-paper-y-el-repo-de-sapienza)
3. [Decisiones de diseño y supuestos](#3-decisiones-de-diseño-y-supuestos)
4. [Arquitectura general](#4-arquitectura-general)
5. [Hardware y arena](#5-hardware-y-arena)
6. [Simulador](#6-simulador)
7. [Formulación del problema de RL](#7-formulación-del-problema-de-rl)
8. [Modelo e hiperparámetros](#8-modelo-e-hiperparámetros)
9. [Arquitectura de entrenamiento y uso de la GPU](#9-arquitectura-de-entrenamiento-y-uso-de-la-gpu)
10. [La notebook auditable](#10-la-notebook-auditable)
11. [Experimentos](#11-experimentos)
12. [Sim2real](#12-sim2real)
13. [Firmware y herramientas de PC](#13-firmware-y-herramientas-de-pc)
14. [Flujo de trabajo y cronograma](#14-flujo-de-trabajo-y-cronograma)
15. [Complicaciones y riesgos](#15-complicaciones-y-riesgos)
16. [Propuestas propias respecto del paper y del repo](#16-propuestas-propias-respecto-del-paper-y-del-repo)
17. [Relación con la materia y con la consigna](#17-relación-con-la-materia-y-con-la-consigna)
18. [Próximos pasos y preguntas abiertas](#18-próximos-pasos-y-preguntas-abiertas)
19. [Apéndices](#19-apéndices)

---

## 1. Objetivo, alcance y criterios de éxito

**Objetivo.** Entrenar en simulación una política que lleve un robot diferencial de bajo costo hasta un objetivo esquivando obstáculos, demostrar con evidencia auditable que la máscara de acciones mejora el aprendizaje, y transferir esa política a un robot real con ESP32-S3, localizado por una cámara cenital.

**Qué se replica del paper.** El algoritmo (PPO con máscara de acciones inválidas), la idea de dos máscaras contra una línea de base sin máscara, el curriculum de dificultad creciente y el protocolo de evaluación sobre mapas no vistos con varias semillas.

**Qué se adapta.** El simulador, los sensores (un sonar fijo que el robot apunta girando, en lugar de 13 sonares), la localización (una cámara cenital en lugar de los datos del simulador), las acciones, la observación (una memoria por sectores en lugar de dos instantes), el tamaño de la red y todo el paso al robot real, que el paper no hace.

**Qué queda afuera.** Webots, la cámara a bordo, la detección de objetos con una red neuronal del caso de uso del paper, mapas grandes y navegación con memoria de largo plazo.

**Criterios de éxito**, fijados antes de entrenar (son propuestas mías; conviene acordarlas con el docente):

| Ámbito | Criterio | Umbral propuesto |
| --- | --- | --- |
| Simulación | Éxito de la máscara avanzada en los 600 mapas de evaluación, promedio de 5 semillas | ≥ 90 % |
| Simulación | Desvío entre semillas de ese éxito | ≤ 3 puntos |
| Simulación | La máscara avanzada supera a la línea de base sin máscara | Diferencia mayor que la suma de los desvíos |
| Exportación | Diferencia máxima de logits entre PC y ESP32 en los vectores dorados | < 1e-4 |
| Exportación | Estimador de pose, memoria y máscara: Python contra C en los vectores dorados | Mismas salidas |
| Localización | Error de la cámara cenital en puntos medidos con cinta | ≤ 2 cm y ≤ 5° |
| Robot | Tramo de medir y decidir de cada paso | ≤ 300 ms, con inferencia < 5 ms |
| Robot | Éxito en los 30 ensayos de la política final (3 disposiciones × 10 intentos) | ≥ 70 % (21 de 30) |
| Robot | Brecha entre el éxito simulado y el real, por disposición | Reportada con su intervalo; sin umbral |

Los umbrales de éxito vuelven a ser los de la revisión 1. La revisión 2 los había bajado a 85 % y 60 % porque el robot tenía que encontrar el objetivo con su propia cámara. Son estimaciones previas, no resultados.

Con 30 ensayos, un 70 % medido tiene un intervalo de confianza del 95 % de aproximadamente 52 % a 83 % (Wilson). Los resultados reales van a ser gruesos; por eso la comparación fina entre variantes se hace en simulación.

---

## 2. Punto de partida: el paper y el repo de Sapienza

Leí el paper completo y todo el código del repo, sin ejecutarlo. El repo no trae el código de entrenamiento; según el paper, ese código está en `deepworlds/examples/find_and_avoid_v2`, que no revisé.

### 2.1 Comparación

| Aspecto | Paper (Tsampazis et al., 2023) | Repo `RL_2024_Sapienza` | Este plan |
| --- | --- | --- | --- |
| Alcance | Solo simulación | Sim2real de la política del paper | Simulación propia + sim2real |
| Simulador | Webots + deepbots | No incluye; usa la política ya entrenada | 2D propio en PyTorch, en lote |
| Robot | 2 motores, 13 sonares de 1 m, 2 sensores de contacto | Raspberry Pi + Arduino, 13 HC-SR04, 2 sensores de contacto | ESP32-S3 y 1 sonar fijo; 2 microswitches opcionales |
| Distancia y ángulo al objetivo | Los da el simulador | Webcam cenital + AprilTags | Cámara cenital + marcadores, como el repo, medida con el robot quieto |
| Acciones | 5 discretas que acumulan velocidad | Las mismas, ejecutadas 0,5 s y con parada | 5 primitivas de desplazamiento fijo |
| Observación | 24 valores × 2 instantes = 48 | 48 | 36 valores de un instante, con memoria de 12 sectores |
| Ángulo al objetivo | Un valor normalizado | En grados, tratado como radianes | sen θ y cos θ, más `vigente` y antigüedad |
| Red del actor | 1024-512-256 | La misma, reimplementada a mano | 64-64 (6.853 parámetros) |
| Algoritmo | Maskable PPO (SB3) | Solo inferencia | MaskablePPO (sb3-contrib) |
| Hiperparámetros | γ = 0,999; entropía 0,001; lr 3e-4 con caída lineal; resto por defecto | — | Ver [sección 8](#8-modelo-e-hiperparámetros) |
| Pasos de entrenamiento | 3.407.872 | — | 10 millones de pasos de decisión (presupuesto inicial) |
| Curriculum | Mapa aleatorio fácil → pasillos de 1 a 5 filas → mapa con 25 obstáculos | — | 5 niveles, de arena vacía a pared con hueco |
| Semillas | 6 | — | 5 por variante |
| Evaluación | 600 mapas no vistos, 6 dificultades | Videos de éxitos y de fallas | 600 mapas fijos con hash + 30 ensayos reales |
| Dónde corre la red | PC | PC, por HTTP con Flask | PC por UDP primero; después en el ESP32 |
| Frecuencia de control | Paso del simulador | Un ciclo cada 2 s o más, con el robot detenido | Frena para medir, igual que su simulador: un paso cada 0,6 a 1,4 s |
| Aleatorización de dominio | Ruido en los sensores y mapas aleatorios | — | Pasos, giros, sonar, localización y geometría |
| Auditoría | Código publicado | — | Notebook ejecutada, config, hashes, manifiesto |

### 2.2 Resultados del paper que orientan el diseño

| Variante | Éxito (%) | Largo de episodio (miles de pasos) |
| --- | --- | --- |
| Sin máscara | 43,7 ± 20,9 | 8,6 |
| Máscara simple | 64,1 ± 23,1 | 10,8 |
| Máscara avanzada | 98,8 ± 0,2 | 2,5 |

| Ablación con la máscara avanzada | Éxito (%) |
| --- | --- |
| Completa | 98,6 |
| Con la mitad de los sonares | 95,5 |
| Sin sonares | 93,8 |
| Sin sensores de contacto | 84,5 |
| Solo la máscara, con política aleatoria | 69,3 |

Tres lecturas para este proyecto:

- **Los sensores de contacto pesan más que los sonares.** Sacar el contacto cuesta 14 puntos; sacar todos los sonares, 5. Tu hardware no tiene ninguno de los dos en la forma del paper, y la combinación "sin contacto y con un solo sonar" no está medida. Por eso el experimento E3 la mide en simulación.
- **La máscara sola resuelve mucho.** Una política aleatoria con máscara llega al 69,3 %. La máscara contiene conocimiento experto, así que la auditoría tiene que incluir esa línea de base para separar lo que aporta el aprendizaje.
- **La varianza entre semillas es el resultado más claro.** Sin máscara el desvío es de 21 puntos; con la avanzada, de 0,2. Vale la pena reproducir eso con 5 semillas.

### 2.3 Lecciones del repo

El repo es útil como lista de qué no hacer. Usa una webcam cenital con AprilTags, igual que este plan. Los autores escriben en su presentación que habría que mejorar "básicamente todo". Estas son las discrepancias que encontré leyendo `client_server/complete_server_V3_mask.py` y `develop_3/raspberry.py`:

| Qué pasa en el repo | Consecuencia | Cómo lo evita este plan |
| --- | --- | --- |
| Los umbrales de la máscara están en centímetros (8 a 14,7) y las lecturas se normalizan a 0–1 antes de compararlas | Todos los sensores quedan siempre "bajo el umbral"; la máscara no hace lo que hacía en simulación | Una sola función de máscara, con unidades declaradas, probada con vectores dorados en la PC y en el robot |
| El ángulo al objetivo llega en grados y se normaliza con el rango ±π | Se satura apenas el ángulo pasa de unos 3° | sen θ y cos θ; test de unidades en la notebook |
| La máscara se aplica multiplicando los logits por 0 o 1 | Una acción prohibida queda con logit 0 y puede ganar el argmax si las demás son negativas | Los logits prohibidos pasan a −∞, igual que en el entrenamiento |
| La red se reimplementa a mano con ReLU; SB3 usa tanh por defecto | Posible red distinta de la entrenada. No lo pude verificar sin el código de entrenamiento | Exportación automática + prueba de paridad de logits |
| La velocidad de motores que se informa es una constante (200/255) | La observación no coincide con la del simulador, donde las acciones acumulan velocidad | Primitivas sin estado: la acción previa ya está en la observación |
| 13 sonares leídos en serie con 50 ms de espera cada uno, 1 s de parada para la cámara y 0,5 s por acción | El robot real actúa a menos de 0,5 Hz y detenido; el simulador no | El mismo paso (mover, frenar, medir y decidir) en el simulador y en el robot |
| `policy.pth` se carga con `torch.load` | Un `.pth` ajeno puede ejecutar código al cargarse | No se carga ese archivo. Los pesos propios se exportan como arreglos |

---

## 3. Decisiones de diseño y supuestos

Cada decisión tiene una opción elegida y una alternativa a la que se puede volver sin rehacer el plan.

| # | Decisión | Elegido | Alternativa | Por qué | Costo de cambiar |
| --- | --- | --- | --- | --- | --- |
| D1 | Cómo se obtienen d y θ | **Cámara cenital** en la PC + marcadores | Cámara a bordo | Es lo que pediste. Da d, θ y el rumbo en cada paso, y sirve de árbitro y de instrumento de medición | Alto: la cámara a bordo cambia la observación, el simulador y el firmware (era la revisión 2) |
| D2 | Cómo se mira a los lados | **Giro del chasis**, con memoria por sectores | **HS:** servo que barre el sonar | Sin piezas ni ruido eléctrico; la cámara corrige el rumbo | Bajo en simulación: HS es una variante del config |
| D3 | Qué informa la cámara | Solo el robot y el objetivo | También los obstáculos | Es el planteo del paper: los obstáculos se detectan con sensores de distancia. Con los obstáculos dados por la cámara, el sonar sobra | Medio: sería otro problema |
| D4 | Ritmo de control | Paso de decisión, con el robot quieto al medir | Tick continuo de 100 ms | Sonar a un rumbo conocido, pose sin retardo y calibración por desplazamientos | Alto: cambia el simulador y el firmware |
| D5 | Giros | Hacia el rumbo vecino de una grilla de 30°, con la duración calculada desde el rumbo medido | Giro de duración fija | El error de un giro no pasa al siguiente | Bajo: variante del config; E2 la mide |
| D6 | Contacto | **H0:** sin sensores de contacto, y medir H1 en simulación | **H1:** 2 microswitches | H0 es lo que hay. E3 dice cuánto valen antes de comprarlos | Bajo: es un parámetro del config |
| D7 | Dónde corre la red | PC en el lazo primero, ESP32 después | Solo PC, o solo ESP32 | Separa dos fallas distintas: que la política no transfiera y que el porte a C esté mal | Ninguno |
| D8 | Simulador | 2D propio en PyTorch | Webots + deepbots | Velocidad, control de cada parámetro y auditoría en una notebook. Con un solo sonar, el entorno del paper no aplica igual | Alto: Webots no entra en una notebook simple |
| D9 | Acciones | 5 primitivas de desplazamiento fijo | Las 5 acumulativas del paper | Cada primitiva se calibra midiendo su desplazamiento con la cámara | Bajo: variante en el config |
| D10 | Biblioteca de PPO | SB3 + sb3-contrib | PPO propio en la notebook | Es la del paper y la de la materia; un auditor la conoce | Medio: ver plan B en la [sección 9](#9-arquitectura-de-entrenamiento-y-uso-de-la-gpu) |
| D11 | Tamaño de red | 64-64 | 1024-512-256 del paper | Entra holgada en el ESP32. E5 comprueba si alcanza | Bajo |
| D12 | Empaquetado del entrenamiento | Imagen Docker con versiones fijas, sin red al entrenar | venv + `pip freeze` | Reproducible, y sigue tu regla de correr código de terceros aislado | Bajo |
| D13 | Base del firmware (revisión 4) | Arduino-ESP32 2.0.17 en PlatformIO | ESP-IDF puro | El hardware ya se probó con esa base. WiFi, HTTP, OTA y LittleFS vienen en el núcleo, sin bibliotecas de terceros | Bajo: ESP-IDF está debajo |
| D14 | Actualización del firmware (revisión 4) | OTA por HTTP, con vuelta atrás | Solo USB; ArduinoOTA (`espota`) | El robot queda en la arena. La PC no necesita aceptar conexiones entrantes del robot para actualizarlo | Bajo |
| D15 | Cómo se cambia el modelo (revisión 4) | Paquete `.pol` cargado por WiFi, con su autoprueba | Pesos compilados en `policy_weights.h` | Cambiar de política sin recompilar. Cada paquete trae los parámetros del contrato con que se entrenó y sus vectores dorados | Bajo: el motor `mlp` lee lo mismo que tenía el `.h` |

**Supuestos sobre lo que no sé** (están como preguntas en la [sección 18](#18-próximos-pasos-y-preguntas-abiertas)):

- Hay una cámara que se puede conectar a la PC y fijar sobre la arena, a unos 2 m de altura. Si la única cámara es un módulo del ESP32-S3, hay que resolverlo antes de empezar: es la pregunta 1. **Respondido el 7/12/2026:** es una Logitech StreamCam por USB. Ese supuesto queda como setup 0 y el primer montaje real es el setup A ([sección 5.4](#54-montajes-de-la-cámara)).
- El driver de motores es un puente H común (L298N, TB6612FNG o DRV8833) y los motores no tienen encoders.
- La máquina de entrenamiento tiene GPU NVIDIA con soporte de Docker. Si no, se usa venv.
- Hay lugar para una arena de aproximadamente 1,6 × 1,2 m, con dónde fijar la cámara arriba.

---

## 4. Arquitectura general

![Del simulador al robot: cuatro etapas y un lazo de calibración](plan_robot_img/01_vision_general.svg)

El proyecto tiene cuatro etapas en línea y un lazo que las cierra. El simulador arranca con valores supuestos; cuando el robot está armado, se lo mide y esas mediciones reemplazan los supuestos. Todo lo que pasa en las tres primeras etapas deja evidencia verificable.

La interfaz entre el mundo simulado y el real es una sola: **la observación de 36 valores, la máscara de 5 bits y la acción entre 0 y 4, una vez por paso de decisión**. El simulador, la PC y el firmware implementan exactamente esa interfaz. Comparten además el código que arma la observación a partir de las lecturas crudas: el estimador de pose y la memoria por sectores. La mayoría de los problemas del repo de Sapienza vienen de que esa interfaz no era la misma en los dos lados.

---

## 5. Hardware y arena

### 5.1 Componentes

![Hardware: el robot lleva solo el sonar; la cámara va sobre la arena](plan_robot_img/04_hardware.svg)

El ESP32-S3 mueve el robot, mide con el sonar y decide. La cámara cenital va conectada a la PC, que en cada paso le manda al robot su pose y guarda la telemetría. En la primera etapa de pruebas la PC además corre la política, para separar las fallas de transferencia de las de porte.

| Nivel | Qué tiene | Contacto | Estado |
| --- | --- | --- | --- |
| **H0** | Sonar fijo al frente y un marcador para la cámara cenital | El robot no detecta un choque. El árbitro lo infiere cuando el robot no avanza | Lo que ya tenés. Base del plan |
| **H1** | H0 + 2 microswitches como paragolpes | Contacto izquierdo y derecho | Opcional; E3 dice si vale la pena |
| **HS** | H0 + servo que barre el sonar | Como H0 | Solo en simulación, como referencia para E3 |

**Lista de materiales** más allá de lo que ya tenés:

| Pieza | Para qué | Nivel |
| --- | --- | --- |
| 2 resistencias (por ejemplo 1 kΩ y 2 kΩ) | Divisor para bajar el eco del HC-SR04 de 5 V a 3,3 V | H0 |
| Capacitor electrolítico de 470 µF o más | Sostener la tensión del ESP32 cuando arrancan los motores | H0 |
| 6 marcadores impresos en papel mate: 4 para las esquinas, 1 para el robot (unos 8 cm) y 1 para el objetivo | Localización cenital | H0 |
| Soporte para fijar la cámara: sobre el centro de la arena (setup 0) o a un costado, inclinada (setup A) | Localización cenital | H0 |
| Cartón o madera para paredes y cajas | Arena y obstáculos | H0 |
| Cinta métrica y un transportador impreso | Comprobar la cámara | H0 |
| 2 microswitches con palanca + un paragolpes liviano | Contacto | H1 |
| 2 resistencias para un divisor de batería a un pin ADC | Registrar la tensión de batería | Opcional, recomendado |

### 5.2 Consideraciones eléctricas y mecánicas

- **Eco del sonar.** El HC-SR04 clásico se alimenta con 5 V y su salida de eco es de 5 V; los pines del ESP32-S3 son de 3,3 V. Hace falta el divisor, o un módulo que funcione a 3,3 V (HC-SR04P, RCWL-1601).
- **Alimentación.** Motores y lógica en ramas separadas con masa común. El WiFi suma picos de consumo, y el arranque de los motores puede bajar la tensión y reiniciar el ESP32. El capacitor va cerca del ESP32.
- **Driver.** Un L298N pierde entre 1,5 y 2 V y agranda la zona muerta de los motores. Con TB6612FNG o DRV8833 el problema es menor. No cambia el plan, sí los valores medidos.
- **Pines.** Hacen falta 4 para motores y 2 para el sonar (H0), 2 para paragolpes (H1) y 1 ADC opcional: de 6 a 9. Sin cámara a bordo, una placa ESP32-S3 común tiene pines de sobra. Si la placa es un modelo con cámara integrada, hay que verificar cuáles quedan libres.
- **Eje de giro y círculo de barrido.** El robot gira sobre el punto medio entre las ruedas motrices. En estos chasis ese punto no suele ser el centro: la rueda loca queda en un extremo. El simulador modela el robot como un círculo centrado en el eje de giro, con el radio del punto más alejado del chasis. Ese círculo es lo que garantiza que girar no choque. Un chasis largo da un círculo grande y pasillos más difíciles.
- **Posición del sonar.** Va al frente y centrado. Su distancia al eje de giro se mide y entra al config, porque al girar el sensor se mueve sobre un arco.
- **Marcador del robot.** Va horizontal, arriba de todo, centrado sobre el eje de giro y con un lado paralelo al frente del robot. Lo que quede desalineado se mide en el ensayo S7 y se corrige en el localizador. Si no puede ir sobre el eje, su desplazamiento entra al config.
- **Rueda loca.** Después de un giro queda cruzada y desvía el primer avance. Se mide en el ensayo S2 y el simulador lo modela.
- **Cámara cenital (setup 0, el supuesto original).** Fija, sobre el centro de la arena y a una altura desde la que vea las cuatro esquinas. Exposición fija y corta, para que los marcadores salgan nítidos. Con 1280 × 720 y la arena ocupando casi todo el cuadro, un marcador de 8 cm ocupa entre 50 y 60 píxeles de lado (estimación).
- **Paralaje (setup 0).** El marcador del robot está a unos 10 cm del piso y el del objetivo está en el piso. Con la cámara a 2 m, un marcador a 10 cm de altura y a 0,8 m del centro se ve corrido unos 4 cm hacia afuera. El localizador lo corrige con la altura del marcador, que se mide y entra al config.
- **Otros montajes de la cámara.** El setup A (la StreamCam, inclinada) y los que vengan están en la [sección 5.4](#54-montajes-de-la-cámara).
- **Altura de los obstáculos.** Paredes y cajas tienen que ser más altas que el sonar y rígidas. La tela y la goma espuma absorben el ultrasonido. No conviene que sean mucho más altas que el marcador del robot: un obstáculo alto lo tapa cuando el robot queda justo detrás, visto desde la cámara.

![Conexionado: un pack 2S, dos ramas de alimentación y el ESP32-S3 en el medio](plan_robot_img/12_conexionado.svg)

*Los dos rótulos violetas 3V3 son el mismo cable. El símbolo de tierra es una conexión a GND junto al componente. Los valores de resistencias y capacitores son de diseño; el divisor de batería se calibra contra el multímetro.*

### 5.3 Arena

![Arena vista desde arriba: lo que simula el entorno](plan_robot_img/05_arena_y_sensores.svg)

La arena es un rectángulo con paredes, cajas y cilindros como obstáculos, y un marcador en el piso como objetivo. Los cuatro marcadores de las esquinas le dan a la cámara la escala y la corrección de perspectiva. El objetivo es plano: el sonar no lo ve y el robot termina encima.

| Parámetro | Valor inicial | Se confirma con |
| --- | --- | --- |
| Tamaño de la arena | 1,6 × 1,2 m | El lugar disponible y el campo visual de la cámara |
| Altura de la cámara | Unos 2 m, vertical (setup 0); 1,78 m, inclinada 25° (setup A) | El lugar disponible; el ensayo S7 de cada setup |
| Radio de barrido del robot | 0,12 m | El chasis armado |
| Distancia del sonar al eje de giro | 0,08 m | El chasis armado |
| Llegada | La cámara mide 0,12 m o menos entre el eje de giro y el centro del objetivo | — |
| Éxito en simulación | Al declarar la llegada, la distancia verdadera es de 0,15 m o menos | — |
| Objetivo | A 0,30 m o más de paredes y obstáculos | — |
| Obstáculos | De 0 a 6, de 10 a 30 cm | — |
| Alcance útil del sonar | De 0,03 a 1,5 m | Caracterización del sonar |
| Duración máxima de un episodio | 150 pasos, unos 2 minutos | — |

Con 0,12 m de radio de llegada, el centro del objetivo queda debajo del robot. La cámara mide la posición del objetivo al inicio del episodio, antes de que el robot lo tape. Como el objetivo está a 0,30 m o más de cualquier pared, la regla de freno de la máscara (15 cm) no le impide llegar.

### 5.4 Montajes de la cámara

La política no depende de dónde esté la cámara. El simulador no modela su altura ni su inclinación, solo el error de la pose que entrega: de 0,5 a 1,5 cm de posición, de 1 a 3° de rumbo, ±2 % de escala y hasta 5 % de pasos sin pose ([sección 7.7](#77-aleatorización-de-dominio)). Por eso cada montaje se trata como un *setup* aparte:

- Tiene su calibración y su ensayo S7.
- Si S7 da errores dentro de esos rangos, sirve sin reentrenar.
- La telemetría de cada episodio guarda con qué setup se corrió.

| Setup | Cámara | Montaje | Estado |
| --- | --- | --- | --- |
| **0** | Supuesta: webcam de 78° de campo diagonal, tipo C920 | Vertical, sobre el centro de la arena, a unos 2 m | El supuesto original del plan ([sección 5.2](#52-consideraciones-eléctricas-y-mecánicas)). Queda como referencia |
| **A** | Logitech StreamCam, USB-C, 1920 × 1080 | A un costado de la arena: lente a 1,78 m del piso, inclinada unos 25° respecto de la vertical (nivel de burbuja), a unos 1,96 m del piso medidos sobre el eje de la lente | Montada el 7/12/2026. Es la que se prueba ahora. Falta S7 |

#### Setup A: StreamCam inclinada

**La cámara.**

- Según Logitech, el campo es de 67,5° × 41,2° en 16:9, 75° en diagonal. Su hoja de datos también dice 78°, que no cierra con los otros dos valores. Tiene foco automático de 10 cm a infinito.
- En la PC (7/12) entrega MJPEG a 1920 × 1080 hasta 60 cuadros por segundo, y sin comprimir (YUY2 o NV12) a 1080p hasta 30.
- **A 1,78 m, en vertical, no alcanza.** Cubriría 2,38 × 1,34 m, y la arena de 1,2 m de ancho quedaría con 7 cm por lado. Por eso va inclinada.

**Qué ve.** Cálculo con una cámara ideal, sin distorsión; lo confirma la calibración. El pie de la cámara es el punto del piso que queda justo debajo de la lente y se marca con una plomada.

| Borde de la imagen | Distancia horizontal desde el pie de la cámara | Ancho que se ve en el piso |
| --- | --- | --- |
| Abajo | 0,14 m | 2,23 m |
| Centro (eje de la lente) | 0,83 m | 2,62 m |
| Arriba | 1,82 m | 3,18 m |

**Dónde va la arena.**

- **El lado largo (1,6 m) va a lo ancho de la imagen, centrado.** Con el lado largo en la dirección de la inclinación no entra.
- **El borde cercano va a 0,33 m del pie de la cámara**, y el lejano queda a 1,53 m. Así, con 10 cm libres alrededor de la arena, quedan todavía 83 píxeles o más hasta el borde de la imagen.
- **Margen de error.** Con el borde cercano a 0,33 m, la arena entra con esos 10 cm aunque la inclinación real esté entre 22° y 28°. Con 25° exactos, el borde cercano puede ir entre 0,24 y 0,51 m.
- Antes de cada sesión se comprueba en la imagen en vivo que se vean los cuatro marcadores de las esquinas, con margen.

**Resolución y paralaje** (marcador de 8 cm a 10 cm del piso):

| Zona de la arena | Lado del marcador | 1 píxel en el piso | Paralaje |
| --- | --- | --- | --- |
| Lado cercano | 66 px | 1,2 mm | 2 a 5 cm |
| Centro | 54 px | 1,4 × 1,6 mm | 5,5 a 7 cm |
| Lado lejano | 45 px (40 px en profundidad) | 1,6 × 2,0 mm | 9 a 10 cm |

La resolución alcanza en toda la arena. El problema es el paralaje.

**Qué cambia en el localizador respecto del setup 0:**

1. **Paralaje.** Con la cámara inclinada, el corrimiento del marcador del robot llega a 10 cm en el lado lejano. Además no es radial desde el centro de la imagen sino desde el pie de la cámara, así que la corrección del setup 0 no sirve.
   - **Método:** se calibra la lente con un tablero de ajedrez (`calibrateCamera` de OpenCV). La pose de la cámara sale de los cuatro marcadores de las esquinas, con sus posiciones medidas (`solvePnP`). La pose del robot sale de cortar los rayos de las esquinas de su marcador con el plano a la altura del marcador; el objetivo se corta con el plano del piso.
   - **Variante más simple:** dos homografías, una para el piso y otra para el plano del marcador del robot. La segunda se calcula con marcadores de referencia sobre tacos de esa altura.
   - **Precisión:** con cualquiera de los dos, 1 cm de error en la altura medida del marcador da a lo sumo 1 cm de error de posición en el lado lejano.
   - El método sirve también para el setup 0, así que hay un solo localizador y cada setup tiene su archivo de datos.
2. **Lente.** La arena ocupa casi todo el cuadro, y la distorsión pesa más en los bordes. La calibración se hace a 1080p y con el foco ya fijo.
3. **Ajustes de la cámara.**
   - Foco automático apagado y foco fijo: si el foco cambia, la calibración deja de valer.
   - Exposición manual y corta, antiparpadeo en 50 Hz y MJPEG a 1080p.
   - Si G HUB o Logitech Capture tienen activado el seguimiento de cara o el encuadre automático, hay que apagarlo, porque recorta la imagen.
   - **Pendiente:** el 7/12, ffmpeg abrió la cámara pero el OpenCV del venv no, ni con DirectShow ni con Media Foundation. Falta comprobar desde el programa que se pueden fijar el foco y la exposición; se resuelve al escribir el localizador.
4. **Oclusiones.** Con la vista oblicua, cada objeto tapa una franja del piso detrás de él, del lado opuesto a la cámara.
   - **Obstáculos.** Con 17 cm de alto o menos, no tapan el marcador del robot en ningún lugar de la arena (el peor caso es la esquina lejana, con el robot pegado al obstáculo). Con hasta 21 cm se ve al menos el centro del marcador. Con hasta 26 cm no tapan el objetivo, que está a 0,30 m o más de ellos. Además tienen que ser más altos que el sonar.
   - **Pared del lado de la cámara.** Tapa una franja del piso detrás de ella. Con 20 cm de alto, la franja es de unos 4 cm en el centro y 11 cm en las esquinas. Los marcadores de las esquinas cercanas van fuera de esa franja o arriba de la pared.
   - **Personas.** Nadie dentro del cuadro durante los episodios. En la primera imagen (7/12) aparecen piernas y muebles en las esquinas.
5. **Piso.** La primera imagen muestra parquet plastificado, con reflejos de la luz en el centro. Los marcadores van en papel mate, sin plastificar. Si un reflejo cae sobre un marcador, hay que mover la luz o cubrir esa zona. S8 lo mide con luz de día y con luz artificial.
6. **S7 por zonas.** Los puntos de S7 se reparten entre el lado cercano, el centro y el lado lejano, que es donde el rumbo va a salir peor.
   - El criterio de la [sección 1](#1-objetivo-alcance-y-criterios-de-éxito) admite hasta 5° de error de rumbo, pero la política entrenó con 1 a 3°.
   - Si en alguna zona el rumbo da entre 3 y 5°, hay dos salidas: ampliar ese rango en la aleatorización y reentrenar, o probar otro montaje (setup B).

**Datos de cada setup en el config:**

- modelo de la cámara y resolución;
- altura e inclinación medidas, solo como referencia, porque la pose real sale de la calibración;
- parámetros internos de la cámara y coeficientes de distorsión;
- posiciones medidas de los cuatro marcadores de las esquinas;
- altura del marcador del robot.

---

## 6. Simulador

El simulador es el componente más delicado: una política entrenada en un simulador con un error aprende a explotar ese error. Por eso tiene tres resguardos: el mismo paso de decisión que el robot, una implementación de referencia para compararlo, y pruebas dentro de la notebook.

### 6.1 Qué modela

El simulador no modela el tiempo dentro de un paso. Modela el resultado: dónde quedó el robot después de la primitiva y qué midieron el sonar y la cámara con el robot quieto.

| Componente | Modelo | Parámetros que se aleatorizan |
| --- | --- | --- |
| Movimiento | Cada primitiva es un desplazamiento: un avance Δs o un giro Δψ, con una ganancia por episodio y ruido por paso. El giro apunta al rumbo vecino de la grilla de 30° | Ganancia de avance y de giro, asimetría, ruido, desvío de rumbo al avanzar, desvío del primer avance después de un giro |
| Colisión | El avance se recorre en 4 subpasos. Círculo de barrido contra segmentos y círculos; el robot se detiene en el contacto | Radio de barrido |
| Sonar | 7 rayos dentro de un cono, desde la posición del sensor. Devuelve el eco válido más cercano. Un eco es válido si el rayo llega a la superficie con un ángulo menor que un máximo | Semiángulo del cono, ángulo máximo de incidencia, ruido, lecturas perdidas, alcance mínimo |
| Cámara cenital | Posición y rumbo verdaderos más ruido, con un error de escala por episodio y pasos sin pose. No hay retardo: el robot está quieto cuando se lo mide | Ruido de posición y de rumbo, error de escala, desalineo del marcador, pasos sin pose |
| Estimador de pose | El mismo código que corre en el robot. Si hay pose de la cámara, la toma. Si no, mueve la última con el desplazamiento nominal de la primitiva | Ninguno: usa los valores nominales |
| Memoria por sectores | El mismo código que corre en el robot: 12 sectores de 30° fijos a la arena, con distancia y antigüedad | Ninguno |
| Paragolpes (H1) | Contacto en el semicírculo delantero, separado en izquierda y derecha | Zona muerta entre ambos |
| Servo (HS, solo referencia) | En cada parada el sonar mide a −30°, 0° y +30° sin girar el chasis | Error de ángulo del servo |
| Mapas | Paredes, cajas y cilindros tomados de un banco de mapas ya validados | Posición, tamaño y cantidad según el nivel |

Cada primitiva es un giro puro o un avance puro:

$$\psi_{t+1} = \psi_t + \Delta\psi,\qquad x_{t+1} = x_t + \Delta s\,\cos\psi_{t+1},\qquad y_{t+1} = y_t + \Delta s\,\sin\psi_{t+1}$$

En un giro, Δs = 0 y

$$\Delta\psi = g_\psi\,(\psi_g - \hat\psi_t)\,(1+\epsilon_\psi)$$

En un avance, Δψ = δ y

$$\Delta s = g_s\,\Delta s_{nom}\,(1+\epsilon_s)$$

ψ̂ es el rumbo que midió la cámara y ψ_g el rumbo de la grilla al que apunta el giro. Las ganancias g se sortean por episodio, los ruidos ε por paso, y δ es el desvío de rumbo de los avances. Como cada giro parte del rumbo medido, el error de un giro no se suma al del siguiente.

El estimador y la memoria no ven la pose verdadera. Ven la que mide la cámara simulada, con su ruido; en los pasos sin pose usan los valores nominales, igual que en el robot.

### 6.2 Banco de mapas

Los mapas no se generan durante el entrenamiento. Se generan una vez, se valida que cada uno tenga un camino libre entre el inicio y el objetivo, y se guardan en archivos con su hash.

- **Validación.** Búsqueda en anchura sobre una grilla de 2 cm con los obstáculos engrosados por el radio de barrido. Los mapas sin camino se descartan.
- **Banco de entrenamiento.** Unos 20.000 mapas por nivel, generados con una semilla.
- **Banco de validación.** 120 mapas con una tercera semilla. Se usa para seguir el entrenamiento y para elegir hiperparámetros.
- **Banco de evaluación.** 600 mapas (6 dificultades × 100), generados con otra semilla. No se usa para entrenar ni para elegir nada: solo se toca en la evaluación final. Es el equivalente a los 600 mapas del paper.
- **Disposiciones reales.** Tres mapas dibujados a mano que copian las disposiciones físicas de los ensayos. Se evalúan aparte.

Cada mapa incluye la pose inicial del robot, con un rumbo al azar, y la posición del objetivo, a 0,30 m o más de paredes y obstáculos.

Ventajas para la auditoría: el auditor ve exactamente con qué mapas se evaluó, ningún mapa imposible contamina la tasa de éxito, y el simulador se simplifica porque no tiene que generar mapas en lote.

### 6.3 Vectorización

Todo el estado vive en tensores con una primera dimensión de N entornos: poses verdaderas, poses estimadas, la memoria por sectores, y los obstáculos de cada entorno como una lista de segmentos de largo fijo. El cálculo más pesado es la intersección de rayos con segmentos: N entornos × 7 rayos del sonar × unos 30 segmentos. Con N = 1024 son unas 215.000 intersecciones por paso, una operación chica para una GPU y aceptable en CPU.

El mismo código corre en `cuda` y en `cpu` cambiando un parámetro. Eso le permite a un auditor sin GPU repetir la evaluación y el modo smoke.

### 6.4 Cómo se valida el simulador

| Prueba | Qué comprueba |
| --- | --- |
| Simulador de referencia | Una versión escalar, de unas 200 líneas con bucles simples y sin tensores, tiene que dar las mismas trayectorias y observaciones que la versión en lote para las mismas semillas y acciones |
| Casos geométricos conocidos | Sonar frente a una pared a 0,5 m lee 0,5 m; a 60° de incidencia no lee; dentro del alcance mínimo no lee |
| Estimador y memoria | Con ruido cero, d y θ coinciden con la geometría verdadera después de cualquier secuencia de primitivas, con y sin pasos sin pose. Después de una vuelta completa de giros, cada lectura está en el sector de la arena donde se tomó |
| Giros a la grilla | Con el error de giro al máximo, después de 100 giros seguidos el error de rumbo no creció: queda acotado por el de un solo giro |
| Invariantes | El robot nunca queda dentro de un obstáculo; la observación está siempre en [−1, 1]; la máscara nunca queda vacía |
| Determinismo | Misma semilla y mismas acciones dan la misma trayectoria, en CPU |
| Inspección visual | Figuras de episodios con la trayectoria, el cono del sonar, la memoria y la máscara de cada paso |
| Política heurística | Una regla simple (girar hacia el objetivo, mirar los costados, avanzar, rodear si el sonar ve algo) tiene que resolver los niveles fáciles; si no, el entorno tiene un problema |

---

## 7. Formulación del problema de RL

### 7.1 Observación

36 valores de un solo instante, todos normalizados a [−1, 1]. El paper concatena dos instantes para que la red vea movimiento. Acá ese papel lo cumple la memoria por sectores, que resume los últimos 8 pasos.

| Grupo | Valores | Detalle |
| --- | --- | --- |
| Objetivo | 5 | Distancia sobre la diagonal de la arena; sen θ; cos θ; `vigente` (hubo pose de la cámara en este paso); antigüedad de la última pose, en pasos |
| Sonar | 24 | 12 sectores de 30° alrededor del robot, contados desde su frente: distancia sobre el alcance máximo y antigüedad de cada lectura. El sector del frente siempre tiene antigüedad 0 |
| Paragolpes | 2 | Izquierdo y derecho |
| Acción previa | 5 | One-hot |

El formato es el mismo en H0, H1 y HS. Los canales que el hardware no tiene quedan en un valor constante ("sin dato"), así el código de exportación y el firmware no cambian entre niveles.

El ángulo va como seno y coseno porque un ángulo crudo salta de +π a −π justo cuando el objetivo queda detrás.

**Pose y objetivo.** La cámara mide la posición del eje de giro y el rumbo ψ del robot. Al inicio del episodio mide también la posición del objetivo, que es fija. Con eso el robot calcula la distancia d y el ángulo θ respecto de su frente. Si en un paso no llega la pose, el estimador mueve la última con el desplazamiento nominal de la primitiva que se acaba de ejecutar, pone `vigente` en 0 y suma un paso de antigüedad. Debería pasar poco: el robot está quieto y puede esperar otro cuadro.

**Memoria por sectores.** Son dos arreglos de 12 valores, distancia y antigüedad, referidos al eje de giro y fijos a la arena: el sector j mira hacia el rumbo 30° · j. Tres reglas:

- La lectura nueva se guarda, con antigüedad 0, en el sector que corresponde al rumbo medido por la cámara. Girar no mueve la memoria.
- Avanzar le resta a cada sector la proyección del desplazamiento medido sobre su dirección. Todas las antigüedades suman 1.
- Una lectura con más de 8 pasos pasa a "sin dato".

Para armar la observación y la máscara, los 12 sectores se rotan para que el primero sea el frente del robot.

Es una aproximación: al avanzar, los puntos laterales también cambian de ángulo y la memoria no lo corrige. Elegí la versión simple porque son 15 líneas iguales en Python y en C, y porque el simulador entrena con esa misma aproximación. El vencimiento a los 8 pasos acota el error. Como el sector sale del rumbo medido y no de contar giros, el error de rumbo no se acumula en la memoria. El pseudocódigo está en el [apéndice B](#b-pseudocódigo-de-la-máscara-el-estimador-y-la-memoria).

### 7.2 Acciones

Cinco primitivas. Cada una es un movimiento completo que termina con el robot quieto.

| Código | Acción | Desplazamiento nominal | Duración estimada del movimiento |
| --- | --- | --- | --- |
| 0 · AV | Avance corto | 8 cm | ~0,3 s |
| 1 · AL | Avance largo | 24 cm | ~1,0 s |
| 2 · GI | Giro en el lugar a la izquierda | +30°, hasta el rumbo vecino de la grilla | ~0,35 s |
| 3 · GD | Giro en el lugar a la derecha | −30°, hasta el rumbo vecino de la grilla | ~0,35 s |
| 4 · RE | Retroceso | −6 cm | ~0,4 s |

Detenerse no es una acción de la política: el firmware frena cuando declara la llegada, cuando se terminan los pasos o cuando salta una protección.

Por qué estos valores:

- **Giros de 30°.** Es el ancho del cono del sonar. Giros sucesivos cubren el contorno sin dejar huecos, y cada lectura cae en un sector de la memoria.
- **Giros a una grilla.** Los rumbos de trabajo son los 12 múltiplos de 30° en el marco de la arena. Cada giro apunta al rumbo vecino, y su duración sale de la diferencia entre ese rumbo y el que midió la cámara. El primer giro de un episodio puede ser de entre 15° y 45°, porque el robot arranca con cualquier rumbo; los siguientes son de unos 30°. Si en ese paso no hubo pose, el giro es de 30° nominales.
- **Sin arcos.** Un arco mueve al robot hacia un lado que el sonar no acaba de mirar. Con giro y avance separados, el robot siempre avanza hacia donde midió.
- **Avance largo.** En espacio libre, tres pasos cortos seguidos son tiempo perdido en frenar y medir. La máscara solo lo habilita con el frente y los costados despejados.
- **Desplazamientos y no velocidades.** Sin encoders, lo que se puede medir bien es cuánto se movió el robot después de una orden. La cámara mide ese desplazamiento para cada primitiva, y el simulador usa esos valores con su dispersión. Las acciones acumulativas del paper necesitan un modelo del motor en todo el rango de PWM, con zona muerta incluida.

Un avance es un PWM fijo durante un tiempo fijo. Un giro es un PWM fijo durante un tiempo proporcional al ángulo pedido; la recta que relaciona tiempo y ángulo se mide en el ensayo S3.

### 7.3 Máscara de acciones

![Máscara de acciones: reglas fijas que la red no puede violar](plan_robot_img/06_mascara.svg)

La máscara es una cascada de seis reglas que se evalúan en orden. Las cuatro primeras son de seguridad, la quinta poda acciones que no acercan al objetivo, y la sexta garantiza que siempre quede al menos una acción.

Se comparan tres variantes, como en el paper:

- **Sin máscara.** Todas las acciones siempre habilitadas.
- **Máscara simple.** Solo la regla 2 (no avanzar con algo muy cerca) y el retroceso bloqueado si el frente está libre.
- **Máscara avanzada.** Las seis reglas.

Puntos de diseño:

- **Mirar es siempre seguro.** Ninguna lectura del sonar bloquea un giro: al girar en el lugar el robot no sale de su círculo de barrido. Esto vale mientras ese círculo esté bien medido.
- **El frente siempre es fresco.** La regla 2 usa la lectura de este paso, tomada en la dirección en la que el robot avanzaría.
- **Los hombros se miran antes de avanzar.** El cono del sonar es más angosto que el robot a corta distancia, así que el frente libre no alcanza: una esquina al costado del camino queda fuera del cono. La regla 3 solo deja avanzar si los sectores de ±30° tienen una lectura vigente y despejada, y si no hay nada conocido cerca a ±60°. Al arrancar, el robot tiene que mirar a los dos lados antes de moverse.
- **El despeje sale de la geometría.** Al avanzar Δs, el círculo del robot barre una medialuna. Para el sector de ángulo φ, la distancia libre mínima desde el eje es el radio de barrido + Δs · cos φ + un margen de 3 cm. Con los valores iniciales: 22 cm a ±30° y 19 cm a ±60° para el avance corto, y 36 cm a ±30° para el largo.
- **No es una garantía.** La memoria es una aproximación, y una esquina puede caer entre dos conos. La máscara baja el riesgo de choque; no lo elimina.
- **La ventana de alineación es medio giro.** Con giros de 30° y una ventana de ±15°, un giro nunca saltea la ventana. Eso evita que el robot oscile alrededor del objetivo.
- **La poda no impide rodear ni mirar.** Solo actúa cuando el avance corto quedó permitido, y solo quita el giro que aleja del objetivo. Si el avance está bloqueado, por el frente o porque faltan mirar los hombros, los dos giros quedan habilitados.
- **Pose vencida.** Si pasaron más de 10 pasos sin pose de la cámara, la poda se apaga. En el robot ese caso no llega a darse: a los 5 pasos seguidos sin pose el firmware se detiene.
- **La regla 1 es de H1.** En H0 un choque termina el episodio en el simulador, así que esa regla nunca actúa. En el robot, sin paragolpes, el árbitro detecta el choque cuando el robot no avanza.
- **Una sola implementación.** La función se escribe en Python en la notebook y se porta a C una vez. Los vectores dorados comprueban que las dos den los mismos 5 bits.
- **Test de propiedad.** Para 100.000 estados al azar, la máscara tiene al menos un bit en 1.

### 7.4 Recompensa

Por paso de decisión:

$$r_t = w_p\,\frac{d_{t-1}-d_t}{\Delta s_{max}} \;-\; w_s\,\max\!\left(0,\,1-\frac{s_{frente}}{d_{seg}}\right) \;-\; c_t\,\tau(a_t) \;+\; R_{obj} \;-\; R_{col}$$

| Término | Qué premia o castiga | Valor inicial |
| --- | --- | --- |
| Progreso | Acercarse al objetivo, con la distancia verdadera del simulador; vale como máximo 1 por paso | w_p = 1; Δs_max = 0,24 m |
| Proximidad | Tener la lectura del frente por debajo de d_seg = 0,25 m | w_s = 0,1 |
| Tiempo | Cada paso, en proporción a su duración nominal τ: 1 para un paso corto, 2 para el avance largo | c_t = 0,02 |
| Llegada | Al declarar la llegada dentro del radio de éxito; se escala de 1 a 0,5 según los pasos usados, como en el paper | R_obj = 20 |
| Colisión | Contacto con pared u obstáculo | R_col = 10 |
| Llegada falsa | Declarar la llegada fuera del radio de éxito | Sin premio; termina el episodio |

El progreso usa la distancia verdadera, que solo existe en el simulador. Es información privilegiada para la recompensa, no para la política: la red nunca la ve.

No hay penalización por cambiar de acción, que sí estaba en la revisión 1. En este diseño girar es la forma de mirar y no conviene castigarlo.

Diferencias con el paper: el término de progreso es una diferencia de potencial, que no cambia la política óptima (Ng et al., 1999), en lugar de una penalización por distancia más un premio por cada nuevo mínimo. No hay término de ángulo: el progreso ya lo incluye.

Para comparar variantes no se usa esta recompensa sino métricas sin moldeado: éxito, colisión y cantidad de pasos.

### 7.5 Fin de episodio

La llegada la declara el robot cuando la pose de este paso es vigente y la distancia medida al objetivo es de 0,12 m o menos.

| Evento | Tipo | Cuenta como |
| --- | --- | --- |
| El robot declara la llegada y la distancia verdadera es de 0,15 m o menos | Terminal | Éxito |
| El robot declara la llegada y la distancia verdadera es mayor | Terminal | Llegada falsa (falla) |
| Colisión, en H0 | Terminal | Falla |
| Contacto de paragolpes, en H1 | No termina; penaliza. Termina si dura más de 5 pasos | Se registra |
| 150 pasos | Truncado, con bootstrap del valor | Falla por tiempo |

Una llegada falsa solo puede venir de un error de la cámara, así que debería ser rara. Se cuenta igual.

Se reportan dos tasas: **éxito** (llega a tiempo) y **éxito limpio** (llega sin ningún contacto). En H0 coinciden.

### 7.6 Curriculum

| Nivel | Contenido | Pasos (millones) |
| --- | --- | --- |
| N0 | Arena vacía, objetivo a 0,4–0,8 m | 0,5 |
| N1 | Arena vacía, objetivo en cualquier lugar y rumbo inicial al azar | 1 |
| N2 | 1 o 2 obstáculos | 2 |
| N3 | 3 o 4 obstáculos | 3 |
| N4 | 5 o 6 obstáculos, con pared con hueco entre el robot y el objetivo | 3,5 |

El cambio de nivel ocurre en pasos fijados de antemano, como en el paper, para que la corrida sea reproducible. En cada nivel, el 20 % de los entornos sigue tomando mapas de niveles anteriores para no olvidarlos. Los pasos son un presupuesto inicial: se ajustan mirando las curvas del primer entrenamiento y se congelan antes de los experimentos.

### 7.7 Aleatorización de dominio

Es el primer paso del sim-to-real que dio la materia [C01 p. 41]. Los rangos de la tabla son iniciales; después de la identificación del sistema se centran en lo medido.

| Parámetro | Rango inicial | Cuándo se sortea |
| --- | --- | --- |
| Ganancia del avance (AV, AL, RE) | ±20 % | Por episodio |
| Ganancia del giro | ±20 % | Por episodio |
| Asimetría entre el giro izquierdo y el derecho | ±10 % | Por episodio |
| Ruido del avance y del giro | 10 % | Por paso |
| Desvío de rumbo en cada avance | ±3° | Por paso |
| Desvío del primer avance después de un giro (rueda loca) | 0–6°, hacia el lado del giro | Por episodio |
| Caída de ganancia por batería | 0–15 % a lo largo del episodio | Por episodio |
| Ruido del sonar | 1 cm + 1 % de la distancia | Por lectura |
| Lecturas perdidas del sonar (devuelve el máximo) | 2–10 % | Por lectura |
| Semiángulo del cono | 10–20° | Por episodio |
| Ángulo máximo de incidencia | 25–45° | Por episodio |
| Ruido de posición de la cámara | 0,5–1,5 cm | Por pose |
| Ruido de rumbo de la cámara | 1–3° | Por pose |
| Error de escala de la cámara (paralaje y homografía) | ±2 % de la distancia al centro de la arena | Por episodio |
| Desalineo entre el marcador y el frente del robot | ±3° | Por episodio |
| Pasos sin pose | 0–5 % | Por paso |
| Distancia del sonar al eje de giro | ±1 cm | Por episodio |
| Radio de barrido | ±1 cm | Por episodio |

---

## 8. Modelo e hiperparámetros

![Modelo: 36 entradas, dos capas de 64 y una máscara antes de elegir](plan_robot_img/03_modelo.svg)

El actor es un perceptrón de dos capas ocultas de 64 neuronas que recibe 36 valores y devuelve 5 logits. La máscara pone en −∞ los logits de las acciones prohibidas. En el entrenamiento se muestrea de esa distribución; en el robot se toma el máximo. El crítico es una red aparte que solo existe durante el entrenamiento.

| | Actor | Crítico |
| --- | --- | --- |
| Capas | 36 → 64 → 64 → 5 | 36 → 64 → 64 → 1 |
| Activación | tanh (por defecto en SB3) | tanh |
| Parámetros | 6.853 | 6.593 |
| Va al robot | Sí, ~27 KB en float32 | No |

La pérdida es la de PPO vista en la materia, con el objetivo recortado, la pérdida del crítico y la entropía [C01 p. 31–32]. La máscara no cambia la pérdida: cambia la distribución de la que se muestrea y con la que se calculan las probabilidades.

| Hiperparámetro | Paper | Este plan (inicial) | Comentario |
| --- | --- | --- | --- |
| Entornos en paralelo | No lo informa | 1024 | Depende del rendimiento medido |
| `n_steps` | 2048 (defecto) | 64 | 1024 × 64 = 65.536 transiciones por actualización |
| `batch_size` | 64 (defecto) | 8192 | Lotes grandes para la GPU |
| `n_epochs` | 10 (defecto) | 4 | Menos pasadas con lotes grandes |
| `learning_rate` | 3e-4 con caída lineal | 3e-4 con caída lineal | Igual |
| `gamma` | 0,999 | 0,99 | Horizonte efectivo de unos 100 pasos de decisión |
| `gae_lambda` | 0,95 | 0,95 | Igual |
| `clip_range` | 0,2 | 0,2 | Igual |
| `ent_coef` | 0,001 | 0,005 | Algo más de exploración: hay que aprender cuándo conviene girar a mirar |
| `vf_coef`, `max_grad_norm` | 0,5 y 0,5 | 0,5 y 0,5 | Igual |
| Pasos totales | 3,4 millones | 10 millones | Presupuesto inicial. Cada paso es una decisión completa, no un tick del simulador |

Estos valores se fijan con una búsqueda corta sobre una sola semilla en el nivel N2, medida en el banco de validación, y después se congelan. La búsqueda queda registrada en la notebook: qué se probó y por qué se eligió.

**Alternativas consideradas:**

- **Política recurrente (RecurrentPPO).** Serviría para recordar lo que el sonar ya midió, pero hasta donde sé sb3-contrib no trae una variante que combine recurrencia con máscara, y una LSTM en el ESP32 complica la exportación. La memoria por sectores cumple esa función.
- **SAC o TD3 con acciones continuas.** Están en el programa de la materia. Controlarían el avance y el giro de cada paso directamente, pero la máscara no se aplica a acciones continuas. Queda como experimento opcional E6.
- **DQN con máscara.** Posible, pero se aleja del paper y de los temas de AR2.

---

## 9. Arquitectura de entrenamiento y uso de la GPU

![Arquitectura de entrenamiento: el simulador corre en lote y SB3 hace el PPO](plan_robot_img/02_arquitectura_entrenamiento.svg)

El simulador vive en tensores de PyTorch. Un adaptador lo presenta a SB3 como un entorno vectorizado y expone las máscaras. SB3 hace el PPO sin modificaciones. Los callbacks evalúan, guardan y registran.

### 9.1 Para qué sirve la GPU en este problema

La red es chica y no necesita la GPU: SB3 mismo indica que PPO con perceptrones suele rendir igual o mejor en CPU. El cuello de botella de PPO es simular. La GPU sirve para tres cosas:

- **Simular muchos entornos a la vez.** Es la razón de escribir el simulador en PyTorch.
- **Lotes grandes** en la actualización.
- **Varias corridas en paralelo.** Cada corrida debería usar menos de 2 GB de VRAM (estimación mía), así que en 16 GB entran varias semillas a la vez.

No hace falta nada cercano a 16 GB. Si los 16 GB están repartidos en dos placas, cada una corre semillas distintas.

### 9.2 Presupuesto de cómputo

Son objetivos, no mediciones. La primera tarea del hito M1 es medir el rendimiento real.

| Concepto | Objetivo |
| --- | --- |
| Rendimiento del lazo completo | ≥ 50.000 pasos por segundo |
| Una corrida de 10 millones de pasos | ~3,5 minutos |
| E1 completo (3 variantes × 5 semillas) | ~1 hora en serie |
| Todos los experimentos de simulación | Menos de medio día de GPU |

Si el rendimiento medido es 10 veces menor, el plan sigue siendo viable: una corrida tarda unos 35 minutos y E1 completo, unas 9 horas.

### 9.3 Integración con SB3 y plan B

`MaskablePPO` obtiene las máscaras llamando al método `action_masks` del entorno. Con un entorno vectorizado propio hay que implementar esa llamada para que devuelva las N máscaras de una vez, y respetar el contrato de SB3 sobre reinicios automáticos y episodios truncados (la observación terminal en `infos` y la marca de truncado). Hay que verificarlo contra la versión instalada de sb3-contrib; no lo probé.

Si la integración da problemas, hay dos salidas:

- **Plan B1.** Simulador en numpy con entornos en subprocesos y la envoltura `ActionMasker` estándar. Más lento, sin sorpresas.
- **Plan B2.** PPO con máscara escrito en la propia notebook, en unas 250 líneas al estilo CleanRL. Es más rápido y todo el algoritmo queda a la vista, pero el auditor tiene que confiar en una implementación propia. En ese caso se valida contra SB3 en un entorno chico.

### 9.4 Callbacks

- **Evaluación periódica.** Cada 500.000 pasos, la política determinista corre sobre los 120 mapas del banco de validación. El banco de evaluación no se toca durante el entrenamiento.
- **Checkpoints.** Cada 2 millones de pasos y al final, con su hash.
- **Curriculum.** Cambia el nivel en los pasos fijados y lo deja en el log.
- **Registro.** CSV y TensorBoard por semilla: recompensa, largo de episodio, tasas de éxito, colisión, llegada falsa y tiempo agotado, fracción de pasos que son giros, fracción de acciones bloqueadas, entropía, pérdidas, KL aproximada.

---

## 10. La notebook auditable

**Sí, el entrenamiento se puede resolver en una sola notebook**, y conviene. El simulador, el entorno, el entrenamiento, la evaluación y la exportación suman entre 1.000 y 1.300 líneas (estimación mía). Un auditor lee un solo documento, de arriba hacia abajo, con el código y sus resultados juntos.

El detalle de cómo armarla, las métricas y lo que va al informe está en `plan_notebook_entrenamiento.md`, en la raíz del proyecto. Ese documento suma el experimento E0 y vale si difiere de esta sección.

Lo que queda afuera de esa notebook: el firmware, el localizador de la cámara cenital, las demás herramientas de PC que hablan con el robot, y una segunda notebook para analizar los ensayos reales.

### 10.1 Qué significa auditable acá

![Qué queda registrado en cada corrida y cómo lo verifica un tercero](plan_robot_img/08_auditoria.svg)

Un tercero tiene que poder responder cuatro preguntas sin confiar en mi palabra: qué código se corrió, con qué parámetros, qué resultados dio, y si puede repetirlo. Cada corrida fija sus entradas, se ejecuta de punta a punta sin intervención, y deja un conjunto cerrado de artefactos con hashes.

### 10.2 Estructura de la notebook

| # | Sección | Qué hace | Qué deja |
| --- | --- | --- | --- |
| 0 | Portada | Propósito, cómo auditar, modos `SMOKE` y `FULL` | — |
| 1 | Entorno | Versiones, GPU, commit de git, banderas de determinismo, identificador de la corrida | `entorno.json`, `pip_freeze.txt` |
| 2 | Configuración | Un solo objeto con todos los parámetros | `config.json` + hash |
| 3 | Simulador | Código del simulador en lote y del de referencia | — |
| 4 | Pruebas del simulador | Las de la [sección 6.4](#64-cómo-se-valida-el-simulador) | Tabla de pruebas, figuras |
| 5 | Entorno de RL | Estimador, memoria, observación, recompensa, fin de episodio, máscaras, adaptador | — |
| 6 | Pruebas del entorno | Rangos, máscara nunca vacía, contrato con SB3 | Tabla de pruebas |
| 7 | Mapas | Carga los bancos y verifica sus hashes | Muestra de mapas en figuras |
| 8 | Líneas de base sin aprendizaje | Aleatoria, aleatoria con máscara, heurística | Tabla |
| 9 | Entrenamiento | Bucle sobre variantes y semillas | Logs y checkpoints |
| 10 | Curvas | Éxito, recompensa y largo contra pasos, con media y desvío | Figuras SVG |
| 11 | Evaluación final | Los 600 mapas, por variante y semilla | Tabla tipo Tabla 1 del paper, con intervalos |
| 12 | Ablaciones | Sensores, niveles de hardware, aleatorización | Tabla tipo Tabla 2 del paper |
| 13 | Episodios de muestra | Trayectorias sobre mapas fijos | Figuras |
| 14 | Exportación | Pesos a C, vectores dorados, prueba de paridad | `policy_weights.h`, `golden_vectors.json` |
| 15 | Cierre | Manifiesto de hashes e informe de la corrida | `MANIFEST.sha256`, `RUN_REPORT.md` |

### 10.3 Reglas para que sea auditable

1. **Se ejecuta de punta a punta sin intervención.** Se corre con `papermill`, que recibe los parámetros de la corrida y guarda una copia ejecutada. Esa copia, en `.ipynb` y en HTML, es el documento de auditoría.
2. **Una sola fuente de configuración.** Ningún número suelto en las celdas: todo sale de `config.json`.
3. **Semillas declaradas.** Lista fija, por ejemplo [0, 1, 2, 3, 4]. Se siembran Python, numpy, PyTorch y el entorno. Todas las semillas se reportan; no se descarta ninguna.
4. **Métricas y umbrales definidos antes.** Los de la [sección 1](#1-objetivo-alcance-y-criterios-de-éxito), escritos en la portada.
5. **Evaluación separada del entrenamiento.** El banco de evaluación tiene otra semilla y su propio hash, y los hiperparámetros se eligen con el banco de validación.
6. **Sin elegir el mejor checkpoint mirando la evaluación final.** Se reporta el último checkpoint de cada semilla.
7. **Versiones fijas.** Imagen Docker con su digest, o `pip freeze` completo. El entrenamiento corre sin red.
8. **Código versionado.** La notebook imprime el commit de git y avisa si hay cambios sin confirmar. Con `jupytext` se guarda además una copia `.py`, que permite ver diferencias entre versiones.
9. **Todo artefacto con hash.** El manifiesto lista cada archivo de la corrida con su SHA-256.
10. **Trazabilidad de los parámetros medidos.** Los rangos de aleatorización salen de `sysid/sysid.json`, que a su vez sale de los logs crudos guardados.

### 10.4 Tres niveles de auditoría

| Nivel | Qué hace el auditor | Tiempo | Necesita |
| --- | --- | --- | --- |
| 1 · Lectura | Lee el HTML ejecutado y comprueba los hashes del manifiesto | ~30 min | Nada |
| 2 · Re-evaluación | Carga los checkpoints y repite la evaluación sobre los 600 mapas | Minutos | CPU y el entorno |
| 3 · Re-entrenamiento | Corre el modo `SMOKE` (pocos pasos, 1 semilla) o el `FULL` | Minutos u horas | GPU para el `FULL` |

### 10.5 Límite de la reproducibilidad

En GPU los resultados no son idénticos bit a bit entre máquinas, ni siempre entre corridas, aunque se fijen las semillas. Hay que decirlo en la portada. El criterio de reproducción es estadístico:

- **Nivel 2, en CPU y con las mismas versiones:** mismos números, con tolerancia de redondeo.
- **Nivel 3:** la tasa de éxito reentrenada cae dentro del intervalo reportado y el orden entre variantes se mantiene.

### 10.6 Modo smoke y Colab

La consigna pide que el script funcione, en lo posible en Colab. El modo `SMOKE` entrena dos agentes (sin máscara y con máscara avanzada) con 1 semilla, 256 entornos y 300.000 pasos cada uno sobre los niveles N0 a N2, en CPU o en la GPU gratuita, en unos minutos (estimación). No reproduce los resultados; demuestra que todo el recorrido funciona. Un tercer modo, `INFORME`, rehace las figuras y tablas desde los registros publicados, sin entrenar.

---

## 11. Experimentos

Cada experimento tiene su hipótesis escrita antes de correrlo. E1 es el mínimo para la entrega.

| # | Pregunta | Variantes | Semillas | Prioridad |
| --- | --- | --- | --- | --- |
| **E0** | ¿Pesan los hiperparámetros que cambié respecto del paper? | Máscara avanzada con γ = 0,99 y entropía 0,005 (este plan) y con γ = 0,999 y entropía 0,001 (el paper) | 3 | Obligatorio: es la comparación de hiperparámetros que da como ejemplo la consigna |
| **E1** | ¿La máscara mejora el aprendizaje? Replica la Tabla 1 del paper | Sin máscara, simple, avanzada; en H0 | 5 | Obligatorio |
| **E2** | ¿Cuánto aporta cada parte? Replica la Tabla 2 | Política entrenada con máscara avanzada, evaluada sin la regla de los hombros, sin sonar (sin lecturas y sin las reglas 2 a 4) y sin el rumbo de la cámara en los giros y en la memoria; máscara sola con política aleatoria | 5 | Obligatorio |
| **E3** | ¿Alcanza con girar el chasis? ¿Qué pieza conviene sumar? | Máscara avanzada entrenada en H0, H1 (paragolpes) y HS (servo) | 3 | Obligatorio; define la compra |
| **E4** | ¿La aleatorización ayuda a transferir? | Entrenada con y sin aleatorización; evaluada con valores nominales y con rangos al doble | 3 | Recomendado |
| **E5** | ¿Las adaptaciones cambian las conclusiones? | Giros de 45°; memoria que vence a los 16 pasos; red 1024-512-256 | 3 | Opcional |
| **E6** | ¿Y un algoritmo de control continuo de la materia? | SAC o TD3 con acciones (Δs, Δψ), sin máscara | 3 | Opcional |
| **E7** | ¿Cuánto se pierde en el robot real? | La política del nivel de hardware que se arme, en 3 disposiciones reales | 30 ensayos por política | Sujeto al corte G2 |

**Hipótesis:**

- **E1.** Éxito: avanzada > simple > sin máscara. Desvío entre semillas: en el orden inverso.
- **E2.** La máscara sola con política aleatoria queda por debajo de la política entrenada, como en el paper (69,3 % allá). Sin la regla de los hombros aumentan los choques al rodear esquinas, y en la arena vacía los episodios se acortan. Sin el rumbo de la cámara, la memoria se corre a medida que se acumulan giros y aumentan los choques. Sin sonar, el éxito se mantiene en la arena vacía y cae en los mapas con obstáculos.
- **E3.** HS mide los costados en cada parada sin gastar pasos: espero que llegue en bastante menos pasos que H0 y con un éxito parecido. Si la diferencia de éxito entre H0 y HS es menor que 3 puntos, el servo no se justifica. H1 sube el éxito, porque un contacto deja de terminar el episodio; el éxito limpio dice si además choca menos.
- **E4.** Sin aleatorización el éxito nominal es igual o mayor, pero cae más con los rangos al doble.

**Métricas** de todas las evaluaciones: éxito, éxito limpio, colisión, llegada falsa, tiempo agotado, cantidad media de pasos, fracción de pasos que son giros, eficiencia del camino (largo recorrido sobre el camino más corto), y fracción de pasos con cada acción bloqueada. Los porcentajes llevan intervalo de Wilson al 95 %; los promedios entre semillas, media y desvío.

---

## 12. Sim2real

![Sim2real como lazo: cada ensayo real corrige el simulador](plan_robot_img/09_sim2real.svg)

Son ocho pasos en lazo. La materia dio cuatro para el Go2: aleatorización de dominio, exportar la red, adaptar las observaciones y controlar la frecuencia [C01 p. 41; V04 02:28–07:07]. Este plan los mantiene y agrega medir el robot antes, probar con la PC en el lazo y cuantificar la brecha después.

### 12.1 Identificación del sistema

La cámara cenital es el instrumento de medición: registra la pose del robot antes y después de cada primitiva. Antes de usarla para medir hay que medirla a ella (ensayos S7 y S8). El firmware tiene un modo `SYSID` que ejecuta las secuencias sin intervención.

| # | Ensayo | Qué se mide | Para qué se usa |
| --- | --- | --- | --- |
| S1 | Cada avance y el retroceso, 30 veces, con batería llena y a media carga | Desplazamiento medio y dispersión entre ejecuciones | Valores nominales y rangos de las primitivas |
| S2 | Avance corto después de un giro, contra avance corto después de otro avance | Desvío lateral y de rumbo por la rueda loca | Desvío del primer avance |
| S3 | Giros de 15°, 30° y 45° hacia cada lado, 20 de cada uno | Recta entre duración y ángulo; dispersión; asimetría | Duración de los giros; ganancia y ruido del giro |
| S4 | Sonar frente a pared a 10, 20, 40, 80 y 120 cm, con incidencias de 0°, 15°, 30°, 45° y 60°; 200 muestras por punto | Error, ruido, lecturas perdidas, ángulo máximo útil, alcance mínimo | Modelo del sonar |
| S5 | Sonar frente a una caja de canto, un cilindro y una esquina | Qué objetos no ve | Qué obstáculos usar en la arena |
| S6 | Sonar y pose a distintos tiempos después de frenar | Tiempo de asentado | Duración del tramo de freno |
| S7 | Marcador del robot quieto en 12 puntos medidos con cinta y a 4 rumbos medidos con el transportador. Se repite para cada setup de cámara ([sección 5.4](#54-montajes-de-la-cámara)) | Error de posición y de rumbo por zona (lado cercano, centro y lado lejano de la cámara), después de corregir el paralaje | Ruido y error de escala de la cámara; criterio de la [sección 1](#1-objetivo-alcance-y-criterios-de-éxito) |
| S8 | Pedidos de pose con el robot en distintas zonas, con luz de día y con luz artificial | Fracción de pedidos sin respuesta; tiempo entre el pedido y la respuesta | Pasos sin pose; tiempo límite del pedido |
| S9 | Paso completo con los motores desconectados | Duración de cada tramo: sonar, pedido de pose e inferencia | Verificar el presupuesto de tiempo |

Cada ensayo guarda sus datos crudos (poses, logs y la planilla de S7) y agrega una entrada a `sysid/sysid.json`. La notebook lee ese archivo.

**Medición previa del sonar (7/12/2026).** Con el firmware de prueba de hardware (`firmware/prueba_hw/`) y distancias tomadas con cinta de forma aproximada, el HC-SR04 dio 48,6 cm a unos 50 cm y 132,5 cm a unos 136 cm. El error es de escala y no un corrimiento: medido ≈ 0,976 × real − 0,2 cm, unos 2,5 % de menos en todo el rango, con un desvío de 0,01 a 0,4 cm. La causa probable es la temperatura: la conversión usa la velocidad del sonido a 20 °C (343 m/s), y un 2,5 % de más corresponde a unos 32 °C.

El simulador del entrenamiento modela el ruido del sonar (1 cm + 1 % por lectura), pero no un error de escala fijo, así que la política no lo vio. Antes de los ensayos con el modelo entrenado (secciones 12.3 y 12.5):

- El firmware multiplica cada lectura por un factor del config, `sonar.factor_escala` (1,025 como valor inicial), antes de la memoria, la observación y la máscara. La alternativa es calcular la velocidad del sonido con la temperatura de la sala.
- S4 fija el factor con cinta precisa y anota la temperatura del día.
- Si la temperatura cambia mucho entre sesiones, se vuelve a medir un punto antes de cada tanda de ensayos.

El sesgo va hacia el lado seguro (el robot ve los obstáculos más cerca de lo que están) y en el umbral de freno de 15 cm son unos 4 mm. Igual hay que corregirlo para que la observación real coincida con la simulada.

### 12.2 Exportación y paridad

1. **Exportar.** La notebook saca del modelo de SB3 las tres matrices y los tres vectores de sesgo del actor y los escribe en `policy_weights.h` como arreglos `const float`. No se usa ONNX ni TFLite: para un perceptrón de este tamaño, 30 líneas de C son más fáciles de auditar. **Revisión 4:** el firmware ya no compila ese archivo, que queda para revisar a ojo. Carga un paquete `.pol` con los mismos pesos, los parámetros del contrato y los vectores dorados ([sección 13.5](#135-la-política-como-módulo-intercambiable)).
2. **Vectores dorados.** 1.000 pasos tomados de episodios de evaluación. Cada uno tiene las entradas crudas (lectura del sonar, pose recibida y acción previa) y lo que tiene que salir: pose estimada, memoria, observación, máscara, logits y acción.
3. **Paridad en la PC.** Una función en numpy con float32 que hace la misma cuenta que el C tiene que dar los logits de SB3.
4. **Paridad en el robot.** El firmware corre los vectores dorados al cargar un paquete y en cada arranque. No habilita los modos que usan la observación si la diferencia máxima de logits pasa de 1e-4, o si alguna observación, máscara o acción difiere.
5. **Localizador.** No va al robot, así que no tiene paridad que probar. Se comprueba contra la cinta métrica en el ensayo S7.

### 12.3 PC en el lazo

Antes de llevar la red al ESP32, el firmware tiene un modo remoto en el que la política corre en la PC.

**Cambio del 7/12/2026.** En la revisión 3, en este modo el robot mandaba la lectura del sonar, y la PC corría el estimador, la memoria, la máscara y la política. Ahora el robot arma siempre la observación y la máscara, y solo la decisión se toma en la PC: el robot manda los 36 valores y los 5 bits, y recibe los logits.
- Entre `REMOTO` y `A_BORDO` cambia un solo módulo: la política.
- El porte a C del estimador, la memoria y la máscara se comprueba antes con los vectores dorados.
- En cada paso, la PC recalcula todo en Python a partir de los datos crudos de la telemetría.

Como el robot está quieto mientras espera, el retardo del WiFi no cambia el comportamiento: solo alarga el paso. Si el robot navega en este modo y falla con la red a bordo, el problema está en el porte de la red. Si falla en los dos, está en la transferencia. Además, en este modo se pueden probar políticas nuevas sin cargar nada en el robot.

### 12.4 Control de frecuencia

La materia pide medir el tiempo entre la entrada de sensores y la acción [C01 p. 41; S1 02:02:25]. Para el Go2 el límite era 20 ms porque tiene que mantener el equilibrio. Este robot está quieto mientras decide, así que el tiempo de decisión no afecta la estabilidad: afecta cuánto dura el ensayo. Igual se mide. La telemetría registra en cada paso la duración de cada tramo, el tiempo del pedido de pose y el tiempo de inferencia.

### 12.5 Protocolo de ensayos reales

- **Disposiciones.** A: arena vacía. B: tres obstáculos. C: pared con hueco. Cada una con 10 pares de pose inicial y posición del objetivo, definidos de antemano y marcados en el piso.
- **Ensayos.** 30 por política (3 × 10). Se anotan batería, hora, luz y observaciones.
- **Árbitro automático.** La PC decide el resultado con la cámara cenital:
  - Éxito: el robot declara la llegada y la cámara mide 0,12 m o menos. **Cambio del 8/12/2026:** el árbitro usa 0,15 m, el mismo umbral que el éxito en simulación (`episodio.d_exito_m`, tabla de la sección 5.3), para que el éxito real y el simulado se cuenten igual. El robot sigue declarando la llegada a 0,12 m.
  - Colisión: paragolpes activo (H1), o un avance en el que el robot se movió menos del 30 % del paso nominal. Los roces que no frenan al robot los anota quien opera, con el video como respaldo. **Cambio del 8/12/2026, en la serie de dos cajas:**
    - **Contactos.** Se usa la regla del entrenamiento de H1: los contactos sueltos no terminan el episodio, y se cuentan aparte la llegada y la llegada sin contacto.
    - **Pasos bloqueados.** Un giro que gira menos del 30 % de lo pedido también cuenta como contacto, igual que un avance corto.
    - **Atascado.** Con más de 5 pasos seguidos con contacto, la PC para al robot y el resultado es colisión.
  - Tiempo agotado: 150 pasos.
- **Control del árbitro.** En 6 de los 30 ensayos, elegidos de antemano, se mide además con cinta la distancia final. Si difiere de la cámara en más de 2 cm, se recalibra la cámara y se repite la tanda.
- **Registro.** Telemetría completa por paso, la pose de cada cuadro y el video cenital de cada ensayo.
- **Sin descartes.** Todo ensayo iniciado cuenta. Si se anula por una causa externa, se anota el motivo y se repite; el anulado queda en el registro.

### 12.6 Medir la brecha

Las tres disposiciones reales existen también como mapas del simulador. La notebook de análisis compara, para cada una:

- la tasa de éxito simulada (1.000 episodios con aleatorización) contra la real, con sus intervalos;
- las trayectorias reales superpuestas con las simuladas desde el mismo inicio;
- la cantidad de pasos por episodio y la fracción de giros;
- la distribución de acciones y de bloqueos de la máscara;
- repetición en simulación: se alimenta el simulador con las acciones reales de un ensayo y se comparan, paso a paso, la trayectoria y las lecturas del sonar. Si divergen rápido, el modelo de movimiento o el del sonar está mal.

Con eso se ajustan los rangos, se reentrena y se repite. Cada vuelta del lazo es una corrida nueva con su identificador.

### 12.7 Resultados en la arena real (8/12)

Primera vuelta del lazo, con la política de la simulación sin reentrenar: E3/H1 s0, en `REMOTO`. Las primitivas del robot se calibraron con la cámara para que coincidieran con las del simulador. En vez de las disposiciones B y C, después de la A se corrieron series de dificultad creciente. Detalle: `sim2real/reales/LEEME.md` e `informe/reporte_2026-12-08.md`.

| Serie | Llegadas | Sin ningún contacto | En simulación |
| --- | --- | --- | --- |
| A: arena vacía | 8 de 8 | 8 de 8 | 99,7 % |
| Objetivo con el ID 5, sin obstáculos | 5 de 5 | 5 de 5 | — |
| Una caja en el camino | 10 de 10 | 10 de 10 | — |
| Dos cajas en el camino | 7 de 10 [40; 89] | 3 de 10 [11; 60] | B, tres cajas: 99,5 % y 78,5 % |

Los intervalos son de Wilson al 95 %. En todos los episodios, el recálculo en la PC coincidió con el robot (logits con diferencias de 1e-6 o menos).

**Lo que se aprendió.** Con dos cajas, tres supuestos del simulador no se cumplen:
- **El sonar ve las esquinas.** El real no las ve en diagonal: una cara lisa refleja como un espejo, y desde la diagonal de una esquina ninguna cara queda de frente. Pasó en el 5,2 % de los pasos con dos cajas, contra el 0,7 % con una, y así empezaron 3 de los choques.
- **El robot es un círculo y los giros no chocan.** El chasis real se traba de costado contra una caja, y la política repite el mismo giro. Las tres fallas terminaron así.
- **El paragolpes detecta de costado.** Los finales de carrera reales no detectan los roces de costado.

La próxima vuelta del lazo: correr en simulación las disposiciones reales; sumar al simulador el sonar especular, el chasis con choques en los giros y el paragolpes solo adelante; corregir la posición del sonar (11 cm, no 8) y el desvío de los avances; reentrenar y repetir la serie de dos cajas.

---

## 13. Firmware y herramientas de PC

### 13.1 El paso de decisión

![Un paso de decisión: mover, frenar, medir y decidir](plan_robot_img/07_lazo_control.svg)

Cada paso tiene cuatro tramos. Primero se ejecuta la primitiva. Después el robot frena y espera a quedar quieto. Recién entonces mide: tres disparos del sonar y, en paralelo, un pedido de pose a la PC. Con eso actualiza el estimador y la memoria, arma la observación, calcula la máscara, corre la red y arranca la primitiva siguiente.

La pose se pide; no se recibe en continuo. La PC contesta con un cuadro capturado después de recibir el pedido, así que la pose es posterior al frenado sin necesidad de sincronizar relojes.

Un paso con avance corto dura unos 0,65 s (estimación; se mide en el ensayo S9). El simulador no modela esos tiempos: modela el resultado de cada paso.

### 13.2 Firmware: base y organización

**Cambio del 7/12/2026.** La revisión 3 preveía ESP-IDF. El firmware va en **Arduino-ESP32 2.0.17 sobre PlatformIO** (`espressif32@6.9.0`), la misma base que `firmware/prueba_hw/`:

- el código de motores, sonar y entradas ya se probó en el robot con esa base;
- WiFi, servidor HTTP, actualización por WiFi, LittleFS y mDNS vienen en el núcleo, sin bibliotecas de terceros;
- ESP-IDF sigue debajo (FreeRTOS, `esp_timer`, `esp_ota_*`) y se usa directo donde hace falta.

El proyecto nuevo es `firmware/robot/`. `firmware/prueba_hw/` queda como herramienta de diagnóstico.

**Tareas.** El control corre en una tarea propia en el núcleo 1, con prioridad alta. La red corre en el núcleo 0: WiFi, UDP, HTTP y actualización. Los cortes de seguridad no dependen de ninguna de las dos: el temporizador de hardware corta el PWM aunque una tarea se cuelgue.

**Módulos:**

| Grupo | Módulo | Responsabilidad | Origen |
| --- | --- | --- | --- |
| Hardware | `hw.h`, `motores`, `sonar`, `entradas` | Pines; PWM con rampa y corte por temporizador; sonar con mediana de 3; paragolpes; tensión del pack | `prueba_hw`, sin el pulsador de parada |
| Hardware | `primitivas` | Ejecuta AV, AL, GI, GD y RE con la tabla de PWM y duraciones de la identificación del sistema. En los giros, la duración sale del ángulo pedido. El ciclo útil sale de la tensión del pack medida en ese paso, con un techo de 6 V en los motores | Nuevo |
| Contrato | `estimador`, `memoria`, `observacion`, `mascara` | Arman los 36 valores y los 5 bits a partir de las lecturas crudas | Porte de la notebook (apéndice B y sección 7) |
| Política | `politica.h` y sus motores `mlp`, `remota` y `fija` | De los 36 valores y la máscara, a los logits | Intercambiable ([sección 13.5](#135-la-política-como-módulo-intercambiable)) |
| Sistema | `control` | Máquina de estados del paso y del episodio; arma el registro del paso | Nuevo |
| Sistema | `seguridad` | Las protecciones de la [sección 13.7](#137-modos-estados-y-protecciones) | Nuevo |
| Sistema | `red`, `udp`, `http` | Conexión WiFi, protocolo del lazo y administración | Nuevo |
| Sistema | `ota` | Actualización del firmware por WiFi, con vuelta atrás | Nuevo |
| Sistema | `almacen`, `config` | Paquetes de política y configuración del robot, en LittleFS | Nuevo |
| Sistema | `autoprueba`, `telemetria`, `version` | Vectores dorados al arrancar, registro por paso y versión del firmware | Nuevo |
| Diagnóstico | `consola` | Comandos por el USB | `prueba_hw` |

**Configuración del robot.** Lo que es propio de este robot y se mide va en un archivo `clave=valor` en LittleFS: PWM y duración de cada primitiva, recta del giro, `sonar.factor_escala`, calibración del pack. Se lee y se cambia por HTTP, sin recompilar. `sysid.py` lo genera a partir de `sysid/sysid.json` (ejemplo en el [apéndice A](#a-ejemplo-de-configuración)). No uso JSON en el firmware para no sumar una biblioteca: leer `clave=valor` son unas 40 líneas de C.

### 13.3 WiFi y credenciales

- **Dónde están.** En el `.env` de la raíz del repo: `WIFI_SSID`, `WIFI_PASSWORD` y `OTA_PASSWORD`, que falta agregar. El `.gitignore` ya lo excluye (regla `.env`) y nunca se commiteó; lo verifiqué el 7/12/2026.
- **Cómo llegan al firmware.** `scripts/secretos.py` corre antes de compilar: lee el `.env` y genera `include/secretos.h`, que también está ignorado. Si falta una variable, la compilación se detiene y dice cuál, sin mostrar ningún valor. El script nunca imprime los valores.
- **El binario las contiene.** `firmware.bin` y `.pio/` no se suben ni se comparten. Ya están ignorados.
- **Conexión.** Modo estación, con el ahorro de energía del WiFi apagado (`WiFi.setSleep(false)`) para no sumar retardo. El robot se llama `robot-rl2` y también responde por mDNS como `robot-rl2.local`. Si la conexión se cae, reintenta con espera creciente.
- **Banda.** El ESP32-S3 solo usa 2,4 GHz: la red tiene que tener esa banda.
- **Sin IP fijas.** Mientras no tiene una PC asignada, el robot anuncia su presencia por difusión UDP cada 2 s. La PC contesta, y desde ahí el robot trabaja con esa dirección.
- **Sin WiFi, quieto.** Si la conexión se pierde en un episodio, el robot termina la primitiva en curso, no arranca otra y queda en pausa hasta que la PC lo retome. La consola USB sigue andando.

### 13.4 Actualización por WiFi (OTA)

**Particiones.** Se mantiene `default_16MB.csv`, la que ya usa `prueba_hw`:
- dos ranuras de aplicación de 6,25 MB cada una (`app0` y `app1`);
- los datos de OTA;
- 3,4 MB para LittleFS;
- una partición para el volcado de fallas.

Una actualización escribe la ranura que no está en uso y la marca para el próximo arranque.

**Cómo se carga.** La PC le manda el binario al robot por HTTP (`POST /ota`, con `OTA_PASSWORD`). En PlatformIO es un entorno más: `pio run -e ota -t upload` llama a `scripts/ota_http.py`. El entorno `usb` queda para la primera carga y para recuperar el robot.

**Por qué HTTP y no `espota`.** El ArduinoOTA clásico (`espota`) necesita que el robot abra una conexión hacia la PC, y el firewall de Windows o el de Norton suelen bloquearla. Por HTTP, solo la PC se conecta al robot. ArduinoOTA queda como alternativa.

**Reglas:**

- **Solo en `REPOSO`:** sin episodio y con los motores apagados. Al empezar, el robot baja STBY y suspende la tarea de control.
- **Integridad.** El binario viaja con su SHA-256. El robot lo calcula mientras escribe y descarta la ranura si no coincide.
- **Vuelta atrás.** El firmware nuevo arranca a prueba y se confirma solo después de tres cosas: inicializar el hardware, pasar la autoprueba y hablar con la PC dentro de los 60 s. Si se reinicia antes, vuelve el anterior.
  - Hay que comprobar en F0 si el gestor de arranque precompilado de Arduino tiene la vuelta atrás habilitada.
  - Si no la tiene, se hace por software: un contador en NVS de arranques sin confirmar, y al tercero, `esp_ota_set_boot_partition` a la ranura anterior.
- **Versión.** `scripts/version.py` graba `git describe --always --dirty` y la fecha de compilación. El robot la informa al anunciarse, en `/estado` y al inicio de cada episodio. Los ensayos de la entrega se corren con un firmware sin `-dirty`.
- **La política no viaja por acá.** Cambiar de modelo no reescribe el firmware: es un archivo en LittleFS ([sección 13.5](#135-la-política-como-módulo-intercambiable)).

### 13.5 La política como módulo intercambiable

El firmware se separa en dos partes: lo que fija el **contrato** y la **política**, que se puede cambiar.

- **Contrato.** Es la interfaz de la [sección 4](#4-arquitectura-general): 36 valores de observación, una máscara de 5 bits y una acción entre 0 y 4. Incluye también cómo se arman esos 36 valores: el estimador, la memoria, la normalización y la máscara.
  - Tiene número de versión. El actual es el **contrato 1**: la observación de la [sección 7.1](#71-observación), en el orden de `armar_observacion`, y las acciones AV, AL, GI, GD y RE.
  - Si un cambio toca la observación o las acciones, pasa a ser el contrato 2: firmware nuevo por OTA y entrenamiento nuevo.
- **Política.** Es cualquier función que recibe los 36 valores y la máscara y devuelve 5 logits. Un modelo entrenado con el contrato 1 se cambia sin tocar el código del firmware.

**Paquete de política (`.pol`).** Lo genera `pc/exportar_paquete.py` a partir de una corrida, o la sección 14 de la notebook.

| Parte | Contenido |
| --- | --- |
| Encabezado | Marca `RLPOL`, versión del formato, versión del contrato, motor (`mlp`), cantidad de capas, y tamaño y activación de cada una |
| Parámetros del contrato | Los valores del config de entrenamiento que usan el estimador, la memoria, la observación y la máscara: alcance del sonar, diagonal de la arena, edades máximas, grilla, umbrales de la máscara, desplazamientos nominales, radio de barrido y distancia del sonar al eje |
| Pesos | float32, capa por capa, en el orden de `actor.npz` |
| Vectores dorados | Los de `golden_vectors.json`, en binario: las entradas crudas de cada paso y lo que tiene que salir |
| Identidad | Corrida, agente, semilla, hash del config y SHA-256 de `actor.npz` |
| Cierre | SHA-256 de todo lo anterior |

Al lado va un `.json` con la identidad, para leerla sin herramientas. Una red de 64-64 con unos 1.000 pasos dorados ocupa unos 330 KB, así que en LittleFS entran unos diez paquetes.

**Por qué los parámetros del contrato viajan con la política.** Así el robot usa exactamente los valores con los que se entrenó ese modelo. Lo que se mide del robot (PWM, duraciones, factor del sonar) queda en la configuración del robot. Son dos cosas distintas y no se mezclan.

**Cómo se carga** (solo en `REPOSO`):

1. `POST /politica` sube el archivo a LittleFS como `pol/nueva.pol`.
2. El robot verifica:
   - el SHA-256;
   - la versión del formato y la del contrato;
   - que las dimensiones sean 36 de entrada y 5 de salida;
   - que conozca el motor y que la red entre en memoria.
3. Corre los vectores dorados por toda la cadena, con los parámetros del paquete: estimador, memoria, observación, máscara y red. Tolera 1e-4 en los logits; la máscara y la acción tienen que ser idénticas.
4. Si todo pasa, `nueva` pasa a ser `activa`, y la que estaba queda guardada como `anterior`. Si algo falla, el robot la rechaza, conserva la que tenía y dice qué verificación falló.
5. Al arrancar, repite la autoprueba con la `activa`. Si falla, no habilita ningún modo que use la observación: ni `A_BORDO` ni `REMOTO`.

El robot identifica cada paquete por los primeros 8 caracteres de su SHA-256, y lo informa al anunciarse, en `/estado` y al inicio de cada episodio.

**Interfaz en el firmware:**

```cpp
// politica.h: lo único que cambia entre modelos
constexpr int CONTRATO = 1, OBS_N = 36, ACC_N = 5;

struct Decision { bool ok; float logits[ACC_N]; uint32_t t_us; };

class Politica {
 public:
  virtual ~Politica() = default;
  virtual const char *motor() const = 0;          // "mlp", "remota", "fija"
  virtual bool lista() const = 0;
  virtual Decision decidir(const float obs[OBS_N], uint8_t mascara) = 0;
};

// Común a todos los motores: ninguno puede elegir una acción prohibida.
int elegir(const float logits[ACC_N], uint8_t mascara);
```

- **`mlp`.** Capas densas en cualquier cantidad, con el tamaño y la activación de cada una (tanh, ReLU o lineal) leídos del paquete. Los pesos van en la PSRAM, que tiene 8 MB. Una red de 128-128, como la del experimento E5, es solo otro paquete.
- **`remota`.** Manda los 36 valores y la máscara a la PC y espera los logits. La acción la elige igual el robot, con `elegir`.
- **`fija`.** Elige siempre la primera acción permitida. Sirve para probar el lazo sin ninguna red.
- **Otro tipo de modelo**, por ejemplo recurrente o cuantizado a int8, es una clase nueva con la misma interfaz y un código de motor nuevo en el encabezado del paquete. El resto del firmware no cambia.

**Del lado de la PC** (`pc/politicas/`):

```python
class Politica(Protocol):
    contrato: int          # 1
    params_hash: str       # hash de los parámetros del contrato con que se entrenó
    def decidir(self, obs: np.ndarray, mascara: int) -> np.ndarray: ...   # 5 logits
```

- **Implementaciones:**
  - `PaquetePol`: lee el `.pol` y hace la misma cuenta que el firmware, en numpy float32.
  - `CheckpointSB3`: el `MaskablePPO` guardado, para comparar.
  - `Heuristica`: la línea de base de la notebook.
- **Cómo se elige:** `pc_en_el_lazo.py --politica pol:<archivo>` o `--politica sb3:<archivo>`.
- **La prueba común:** `pc/tests/test_contrato.py`. Cualquier política tiene que pasarla:
  - recibe 36 valores;
  - nunca elige una acción prohibida;
  - es determinista;
  - si trae vectores dorados, los reproduce.

**Cadena de paridad:** SB3 → `actor.npz` → `.pol` → numpy en la PC → C en el robot. Cada salto se comprueba con los mismos vectores dorados. El código C del contrato corre además en la PC con `pio test -e native`, sin el robot.

**Compatibilidad en `REMOTO`.** Al iniciar, la PC compara el `params_hash` de su política con el del paquete activo en el robot. Si no coinciden, no arranca: el robot armaría la observación con parámetros distintos de los del entrenamiento.

### 13.6 Comunicación

| Canal | Para qué | Puerto |
| --- | --- | --- |
| UDP, binario | Lazo de control: anuncio, latido, pedido y respuesta de pose, decisión remota, telemetría por paso y comandos (iniciar episodio, parar, cambiar de modo, primitiva manual) | 4210 en el robot; 4211 en la PC |
| HTTP | Administración: `GET /estado`, `GET` y `PUT /config`, `GET` y `POST /politica`, `POST /ota`, `GET /log` (los últimos pasos) y `POST /parar`. Los cambios se aceptan solo en `REPOSO`; `/parar` se atiende siempre | 80 |

- **Mensajes UDP.** Todos empiezan con un encabezado de 8 bytes: marca `RL`, versión del protocolo, tipo de mensaje y número de secuencia.
  - Las estructuras están en un solo archivo, `include/protocolo.h`.
  - `pc/protocolo.py` las replica con `struct`, y una prueba compara tamaños y campos con un mensaje real del robot.
- **Pose.**
  - El pedido lleva el número de paso.
  - La respuesta lleva la pose, el número de cuadro de la cámara y si el marcador se detectó.
  - Con la pose del primer paso viaja también la posición del objetivo.
- **Duplicados y orden.** Cada mensaje lleva su número de secuencia; el robot ignora los repetidos y los viejos.
- **Autenticación.**
  - Los cambios por HTTP (`/config`, `/politica` y `/ota`) piden `OTA_PASSWORD`.
  - Por UDP, el robot solo acepta comandos de la PC con la que hizo el apretón de manos.
  - Alcanza para una red de laboratorio. No protege contra alguien con acceso a la misma red.
- **Firewall de la PC.** Tiene que aceptar UDP entrante en el puerto 4211, en el perfil de red privada.

### 13.7 Modos, estados y protecciones

**Estados.** El robot arranca en `ARRANQUE`, corre la autoprueba y pasa a `REPOSO`. Desde `REPOSO` puede ir a:
- `MANUAL` o `SYSID`;
- `EPISODIO`, con la política `A_BORDO` o `REMOTO`;
- `ACTUALIZANDO`, para cargar un firmware o una política.

`FALLA` bloquea los motores hasta un comando explícito o un reinicio.

**Protecciones:**

- **Temporizador de hardware.** Corta el PWM al vencer la duración de la primitiva, aunque la tarea de control se cuelgue. Ya está en `prueba_hw`.
- **Pasos por episodio:** 150 como máximo.
- **Parada.** Un comando de la PC, por UDP o por HTTP, corta el PWM en el acto. **El pulsador físico no se usa** (decisión del 7/12/2026); en su lugar está el latido.
- **Latido.** Mientras el robot se mueve, la PC manda un latido cada 250 ms. Si pasa 1 s sin latido, el robot no arranca otra primitiva y queda en pausa.
- **Pose.** Hasta 3 pedidos, con 300 ms de espera cada uno. Si no llega, el paso sigue con la pose estimada. A los 5 pasos seguidos sin pose, el robot queda detenido.
- **PC en `REMOTO`.** Sin respuesta de la PC en 2 s, el robot queda detenido.
- **WiFi caído.** El robot termina la primitiva en curso y queda en pausa.
- **Arranque.** Un pull-down de 10 kΩ mantiene STBY en 0 mientras la placa arranca, así que los motores no se mueven antes de que el firmware tome el control.
- **Autoprueba fallida.** No se habilitan `REMOTO` ni `A_BORDO`. `MANUAL` y `SYSID` siguen disponibles, porque no usan la observación.
- **Batería.** Con el pack por debajo de 6,6 V, no se habilitan los motores. Ya está en `prueba_hw`.
- **Reinicios.** Si el robot se reinició con los motores en marcha o por baja tensión, lo informa al anunciarse. Ya está en `prueba_hw`.
- **Actualizaciones.** De firmware y de política, solo en `REPOSO`.

### 13.8 Telemetría

Un registro por paso, con número de secuencia y marca de tiempo. El formato está en el [apéndice C](#c-registro-de-telemetría-por-paso). Lleva todo lo necesario para reconstruir la decisión: lecturas crudas, pose recibida, pose estimada, observación, máscara, logits, acción, PWM y tiempos de cada tramo. Son unos 250 bytes por paso.

Al inicio de cada episodio va un registro de cabecera con:
- la versión del firmware;
- el paquete de política activo y su `params_hash`;
- la configuración del robot.

La PC recalcula cada paso en Python a partir de los datos crudos y marca cualquier diferencia con lo que calculó el robot. La PC guarda además la pose de cada cuadro y el video cenital de cada ensayo.

### 13.9 Herramientas de PC

| Herramienta | Qué hace |
| --- | --- |
| `robot.py` | Cliente del robot: lo descubre, muestra el estado, lo detiene, cambia la configuración, sube políticas y firmware |
| `localizador.py` | Captura la cámara, detecta los marcadores con el detector ajustado y contesta los pedidos de pose. Usa la lente calibrada, la pose de la cámara que dan los cuatro marcadores de las esquinas, y la intersección del rayo con el plano a la altura de cada marcador |
| `calibrar_camara.py` | Calibra la lente con el tablero de ajedrez (una vez por foco) y calcula la pose de la cámara con las esquinas (al inicio de cada sesión). Guarda los dos resultados con su hash |
| `exportar_paquete.py` | Arma el `.pol` y su `.json` a partir de una corrida |
| `politicas/` | La interfaz `Politica` y sus implementaciones ([sección 13.5](#135-la-política-como-módulo-intercambiable)) |
| `protocolo.py` | Los mensajes UDP, iguales a los de `protocolo.h` |
| `registrador.py` | Recibe la telemetría, recalcula cada paso en Python y guarda todo por ensayo, junto con las poses y el video |
| `arbitro.py` | Inicia y cierra cada ensayo y aplica las reglas de éxito, colisión y tiempo |
| `pc_en_el_lazo.py` | Responde las decisiones en modo `REMOTO` con la política que se le pase |
| `sysid.py` | Dispara las secuencias de medición, calcula los parámetros a partir de las poses y genera la configuración del robot |
| `analisis_sim2real.ipynb` | Compara simulación contra real |

**Detector y calibración.** Para detectar los marcadores alcanza con el módulo ArUco de OpenCV, que incluye la familia AprilTag 36h11. Se evita así una dependencia más.
- La calibración de la lente del setup A y el ajuste del detector para el marcador del robot se hicieron el 7/12/2026, con prototipos que hoy están en `capturas_camara/`, una carpeta ignorada por git. Pasan a `pc/` solo como código; las imágenes no se suben.
- La calibración guardada son solo números, sin imágenes.

El localizador usa OpenCV, que es código de terceros, y necesita dos accesos que el entrenamiento no necesita: la cámara y la red local para hablar con el robot. Cómo aislarlo es una decisión tuya: está como pregunta en la [sección 18](#18-próximos-pasos-y-preguntas-abiertas).

### 13.10 Orden de implementación

Al 7/12/2026 quedan 6 días para la entrega. El orden pone primero lo que destraba todo lo demás. Con `REMOTO` andando, el robot ya entra en la entrega; `A_BORDO` es un extra.

| Etapa | Contenido | Cómo se da por cumplida | Día |
| --- | --- | --- | --- |
| F0 | `firmware/robot/`: secretos, versión, WiFi y mDNS, `GET /estado`, OTA por HTTP con vuelta atrás | Una carga por USB; después dos por WiFi seguidas; y una versión que no se confirma vuelve sola a la anterior | 8/12 |
| F1 | Protocolo UDP y `robot.py`: anuncio, latido, parada y primitivas manuales | Con las ruedas en el aire: si se corta el WiFi o se cierra la PC, el robot se detiene | 8/12 |
| F2 | `localizador.py` contestando pedidos de pose; modo `SYSID`; ensayos S1 a S3 y S6 a S8 | Pose en menos de 300 ms; tabla de primitivas medida y cargada en la configuración del robot | 9/12 |
| F3 | Contrato en C, paquete `.pol` y autoprueba | Los 1.015 pasos dorados en verde con `pio test -e native` y en el robot | 9 y 10/12 |
| F4 | `REMOTO` con `pc/politicas/`: hito M5 | 8 de 10 llegadas en arena vacía | 10/12 |
| F5 | `A_BORDO` con el motor `mlp`: hito M6 | Mismas decisiones que en `REMOTO` sobre los dorados; ensayos de la sección 12.5 | 11/12 |
| F6 | Ensayos e informe | Hito M7 | 11 y 12/12 |

Si F2 se demora, F3 puede avanzar en paralelo, porque solo necesita la PC. La política del robot se reentrena con lo que mida F2: una corrida lleva unos 4 minutos en la GPU (`LISTO.json` de `FULL_c9d1c8d2`).

---

## 14. Flujo de trabajo y cronograma

![Cuatro semanas: la simulación asegura la entrega; el robot tiene un corte el 30/11](plan_robot_img/10_cronograma.svg)

Hay 30 días. La simulación y el hardware avanzan en paralelo durante las dos primeras semanas y se encuentran en la tercera. El 30/11 se decide si el robot real entra en la entrega.

### 14.1 Hitos

Los hitos se numeran M0 a M7 para no confundirlos con los niveles de hardware H0 y H1.

| Hito | Fecha | Entregable | Criterio para darlo por cumplido |
| --- | --- | --- | --- |
| M0 · Decisiones | 15/11 | Respuestas a las preguntas abiertas; mail al docente; prueba de la cámara sobre la arena | El docente valida el tema [S1 00:20:29] |
| M1 · Línea de base en simulación | 20/11 (G1) | Simulador con sus pruebas; notebook que entrena la máscara avanzada hasta N2; rendimiento medido | Pruebas en verde; éxito ≥ 90 % en N0–N2 con 1 semilla |
| M2 · Experimentos | 27/11 | E1, E2 y E3 completos; curvas y tablas | Corrida `FULL` reproducible, con manifiesto |
| M3 · Robot armado | 27/11 | Motores, sonar, localizador cenital y telemetría funcionando | El robot ejecuta las cinco primitivas y recibe su pose de la PC |
| M4 · Corte | 30/11 (G2) | Identificación del sistema hecha, o decisión de entregar solo simulación | Ver la regla de corte |
| M5 · PC en el lazo | 4/12 | Política reentrenada con lo medido, navegando en modo `REMOTO` | Llega al objetivo en arena vacía, 8 de 10. **Cumplido el 8/12/2026:** 8 de 8, con la política sin reentrenar y las primitivas calibradas ([sección 12.7](#127-resultados-en-la-arena-real-812)) |
| M6 · Red a bordo | 7/12 (G3) | Autoprueba en verde; ensayos reales completos | 30 ensayos registrados de la política final |
| M7 · Informe | 11/12 | PDF con resultados, comparación sim-real y dificultades | Cumple la consigna |
| Entrega | 13/12 | PDF en el campus y repositorio | — |

**Regla de corte en G2.** Si el 30/11 el robot no ejecuta las primitivas con telemetría o la cámara no lo localiza, se entrega solo la simulación. E1 a E4 ya cumplen la consigna; el robot pasa a un anexo de trabajo en curso.

**Camino mínimo.** Los hitos M1 y M2 más el informe. Todo lo demás suma, pero no condiciona la entrega.

### 14.2 Estructura de carpetas propuesta

```
desafio_robot/
├── README.md
├── entrenamiento_auditable.ipynb      # la notebook principal (+ copia .py con jupytext)
├── analisis_sim2real.ipynb
├── Dockerfile  ·  requirements.lock.txt
├── configs/                            # base_H0.json, H1, HS, smoke…
├── maps/                               # bancos de mapas + .sha256
├── runs/<run_id>/                      # config, logs, checkpoints, figuras, manifiesto
├── export/                             # policy_weights.h, golden_vectors.json, paquetes .pol
├── firmware/
│   ├── prueba_hw/                      # diagnóstico del hardware (7/12/2026)
│   └── robot/                          # navegación: PlatformIO + Arduino-ESP32 (revisión 4)
│       ├── platformio.ini              # entornos usb, ota y native
│       ├── scripts/                    # secretos.py, version.py, ota_http.py
│       ├── src/hw/                     # motores, sonar, entradas, primitivas
│       ├── src/contrato/               # estimador, memoria, observacion, mascara
│       ├── src/politica/               # politica.h, mlp, remota, fija
│       ├── src/sistema/                # control, seguridad, red, udp, http, ota, almacen, config,
│       │                               # autoprueba, telemetria, version
│       └── test/                       # el contrato contra los vectores dorados, corriendo en la PC
├── pc/                                 # robot, localizador, calibrar_camara, exportar_paquete,
│                                       # politicas/, protocolo, registrador, arbitro,
│                                       # pc_en_el_lazo, sysid, tests/
├── sysid/                              # poses, planillas y logs crudos + sysid.json
├── ensayos/<fecha>/                    # telemetría, poses y video por ensayo
└── informe/
```

### 14.3 Orden de trabajo dentro de la simulación

1. Simulador de referencia de un entorno, con figuras.
2. Simulador en lote y prueba cruzada contra el de referencia.
3. Entorno de RL, máscara y sus pruebas.
4. Líneas de base sin aprendizaje. Si la heurística no resuelve N1, hay un error antes de entrenar.
5. Banco de mapas.
6. Primer entrenamiento en N0–N1. Medir el rendimiento.
7. Curriculum completo con una semilla; ajustar y congelar hiperparámetros.
8. Corrida `FULL` de E1 a E3.
9. Exportación y vectores dorados.

---

## 15. Complicaciones y riesgos

| # | Complicación | Prob. | Impacto | Mitigación | Plan B |
| --- | --- | --- | --- | --- | --- |
| 1 | Un solo sonar no ve superficies oblicuas, cantos ni lo que queda al costado del camino | Alta | Alto | La máscara exige mirar a ±30° antes de avanzar; obstáculos anchos y de caras planas; ensayo S5. **Confirmado el 8/12/2026:** las esquinas vistas en diagonal no devuelven eco, y el simulador sí las ve. Fue el 5,2 % de los pasos con dos cajas, y así empezaron 3 choques ([sección 12.7](#127-resultados-en-la-arena-real-812)) | Arena con obstáculos elegidos; paragolpes |
| 2 | Girar para mirar hace los episodios lentos: en la ruta de prueba del simulador de juguete, la mitad de los pasos fueron giros para mirar | Alta | Medio | Avance largo en espacio libre; costo de tiempo en la recompensa; E3 lo mide contra el servo | Memoria que vence más tarde (E5); aceptarlo y reportarlo |
| 3 | No hay una cámara apta para ir sobre la arena (por ejemplo, la única es un módulo del ESP32-S3) | Media | Alto | Resolverlo esta semana: es la pregunta 1. **Resuelto el 7/12/2026:** Logitech StreamCam, setup A | Teléfono como webcam; webcam USB |
| 4 | Paralaje: el marcador del robot está a unos 10 cm del piso y el del objetivo en el piso | Alta | Medio | Corrección con la altura medida del marcador; ensayo S7. En el setup A (inclinada) llega a 10 cm y se corrige con el modelo de la cámara ([sección 5.4](#54-montajes-de-la-cámara)) | Cámara más alta y más centrada: otro setup |
| 5 | Luz, reflejos o desenfoque: la cámara no detecta el marcador | Media | Medio | Marcadores grandes y mate; exposición fija y corta; el robot espera otro cuadro; pasos sin pose en la aleatorización | Luz difusa propia; marcador más grande |
| 6 | Un obstáculo alto tapa el marcador del robot | Media | Medio | Obstáculos apenas más altos que el sonar; cámara centrada | Marcador sobre un soporte más alto, con su altura en el config |
| 7 | El robot y el árbitro usan la misma cámara: un error de calibración no se nota en los resultados | Media | Alto | Ensayo S7 contra cinta; control con cinta en 6 de cada 30 ensayos; homografía por sesión, con hash | Medir todos los ensayos con cinta |
| 8 | El robot depende de la PC y del WiFi en cada paso | Media | Medio | Pedido y respuesta con reintentos; el robot espera quieto; parada a los 5 pasos sin pose. **8/12/2026:** una pausa de 134 s por WiFi, con RSSI −68 dBm, que se reanudó a mano. El episodio siguió | Red dedicada: un router aparte o el punto de acceso del propio ESP32 |
| 9 | Sin sensores de contacto, el robot no detecta un choque | Alta | Medio | Márgenes de la máscara; el árbitro detecta el avance que no avanza; video | Microswitches (H1) |
| 10 | Los pasos no salen iguales: zona muerta, batería, piso | Alta | Medio | Primitivas medidas con la cámara; aleatorización; rampa de arranque; registrar la tensión de batería | Compensar el PWM con la tensión medida; recalibrar por sesión |
| 11 | Los giros cortos (15°) son poco repetibles por la zona muerta de los motores | Media | Bajo | El ensayo S3 mide 15°, 30° y 45°; el giro siguiente corrige | Duración mínima de giro; alinear a la grilla al inicio del episodio |
| 12 | La rueda loca desvía el primer avance después de un giro | Alta | Medio | Ensayo S2; el simulador lo modela; la acción previa está en la observación | Rueda loca de bolilla |
| 13 | El círculo de barrido de un chasis largo es grande: huecos por los que no pasa, o giros que rozan | Media | Medio | Medir el círculo; huecos de la arena más anchos que el diámetro más un margen. **Confirmado el 8/12/2026:** el chasis se traba de costado contra una caja al girar, y el simulador no lo modela. La PC para al robot si queda atascado | Recortar el chasis o mover el eje hacia el centro |
| 14 | WiFi y motores juntos: caídas de tensión y reinicios | Media | Alto | Ramas separadas, capacitor, masa común, rampa de arranque | Batería aparte para la lógica |
| 15 | Eco de 5 V directo a un pin del ESP32 | — | Alto | Divisor resistivo desde el primer día | Módulo de 3,3 V |
| 16 | Error en el simulador en lote que la política aprende a explotar | Media | Alto | Simulador de referencia, invariantes, inspección visual, línea de base heurística | Plan B1 con simulador en numpy |
| 17 | La integración del entorno propio con MaskablePPO no funciona como espero | Media | Medio | Probarla el primer día con un entorno mínimo | Planes B1 o B2 |
| 18 | La máscara hace casi todo el trabajo y el aprendizaje aporta poco | Media | Bajo | La línea de base de máscara con política aleatoria lo mide; es un resultado válido | Reportarlo tal cual |
| 19 | La política oscila entre girar a un lado y al otro | Media | Medio | Acción previa en la observación; ventana de alineación de medio giro; costo de tiempo. **Visto el 8/12/2026:** frente a dos cajas en línea alternó giros durante 100 a 110 pasos | Regla que impida deshacer el giro anterior |
| 20 | La recompensa moldeada produce conductas no deseadas, como rondar cerca del objetivo | Media | Medio | Progreso como diferencia de potencial; costo por tiempo; métricas sin moldeado | Simplificar a progreso + llegada + colisión |
| 21 | La brecha sim-real es grande aunque la simulación dé bien | Alta | Alto | Lazo de la [sección 12](#12-sim2real); PC en el lazo; repetición en simulación para ubicar la causa | Reportar la brecha y su análisis; es un resultado legítimo según el docente [S4 02:07:40] |
| 22 | Resultados no idénticos entre corridas en GPU | Alta | Bajo | Criterio estadístico declarado; nivel 2 en CPU | — |
| 23 | El plazo: 30 días para simulación, hardware, firmware e informe | Alta | Alto | Camino mínimo; corte G2; los experimentos opcionales al final | Entregar solo la simulación |
| 24 | Ejecutar código o pesos de terceros | — | Medio | No cargar `policy.pth`; entrenar en un contenedor sin red; versiones fijas, también para OpenCV en el localizador | — |
| 25 | Alcance que crece: paragolpes, servo, más algoritmos | Media | Alto | H1, E5 y E6 marcados como opcionales | No hacerlos |
| 26 | Motores de hasta 6 V con el pack lleno a 8,4 V | Alta | Medio | Ciclo útil limitado a 6 V sobre la tensión medida del pack | Regulador aparte para los motores |
| 27 | LM2596S desajustado: más de 5 V en la placa y el sonar | Media | Alto | Ajustarlo a 5,3 V sin carga antes de conectar nada, y medir otra vez si se toca el preset | — |
| 28 | Una actualización por WiFi deja al robot sin arrancar | Baja | Alto | Vuelta atrás automática; la ranura anterior queda intacta; solo en `REPOSO` | Carga por USB (entorno `usb`) |
| 29 | El firewall de la PC (Windows o Norton) bloquea el UDP del robot | Alta | Medio | OTA empujada por HTTP; regla para UDP entrante en el puerto 4211, en red privada | Punto de acceso del propio ESP32 |
| 30 | Las credenciales del WiFi terminan en el repo o en un binario compartido | Baja | Alto | `.env` y `secretos.h` ignorados; el script no imprime valores; `.pio/` ignorado | Cambiar la contraseña del WiFi |
| 31 | Una política corre con una observación armada con parámetros distintos de los de su entrenamiento | Media | Alto | Los parámetros del contrato viajan en el paquete; `params_hash` en `REMOTO`; autoprueba con los dorados | — |
| 32 | Al 7/12 quedan 6 días y falta todo el firmware de navegación | Alta | Alto | Orden de la [sección 13.10](#1310-orden-de-implementación): `REMOTO` primero; `A_BORDO` es un extra | Entregar la simulación, con el robot en `REMOTO` o como trabajo en curso |

**Lo que más me preocupa**, en orden:

1. **La percepción con un solo sonar fijo.** Es la diferencia más grande con el paper y la que más puede bajar el éxito real. E3 la cuantifica en simulación, pero el modelo del sonar es una aproximación: los ensayos S4 y S5 dicen cuánto confiar en él.
2. **La cámara cenital, que hace tres trabajos.** Localiza, calibra y arbitra. Si está mal calibrada, todo queda corrido y los resultados no lo muestran. Por eso el ensayo S7 y el control con cinta. Antes que eso hay que confirmar, esta semana, que hay una cámara que se puede fijar sobre la arena.
3. **El plazo.** El plan completo es ambicioso para un mes. La regla de corte existe para no arriesgar la entrega.

---

## 16. Propuestas propias respecto del paper y del repo

| # | Propuesta | Qué resuelve |
| --- | --- | --- |
| P1 | Simulador 2D propio en lote, en lugar de Webots | Velocidad, control de parámetros y auditoría en una notebook |
| P2 | Primitivas de desplazamiento fijo, en lugar de velocidades acumulativas | Sim2real sin encoders: cada primitiva se mide con la cámara |
| P3 | Girar el chasis para mirar, con una memoria por sectores que guarda cada lectura con su antigüedad | Lecturas laterales sin servo; lo que el robot recuerda tiene vencimiento |
| P4 | Memoria fija a la arena y giros a una grilla, con el rumbo que mide la cámara | El error de un giro no se acumula |
| P5 | Medir con el robot quieto, con el mismo paso en el simulador | Sonar a un rumbo conocido, pose sin retardo, y sin la diferencia de ritmo del repo de Sapienza |
| P6 | Pose pedida por el robot y contestada por la PC | El cuadro es posterior al frenado, sin sincronizar relojes |
| P7 | Ángulo como seno y coseno, más `vigente` y antigüedad | Sin salto en ±π; la red sabe si la pose es de este paso |
| P8 | Red de 64-64 | Inferencia a bordo; exportación trivial de auditar |
| P9 | Progreso como diferencia de potencial; métricas de comparación sin moldeado | Recompensa que no altera la política óptima; comparaciones limpias |
| P10 | Banco de mapas validado y con hash | Sin mapas imposibles; evaluación verificable |
| P11 | Ablación por niveles de hardware en simulación antes de comprar | Decidir servo y microswitches con datos |
| P12 | PC en el lazo antes de llevar la red a bordo | Separar fallas de transferencia de fallas de porte |
| P13 | Vectores dorados y autoprueba al arrancar, para la red, la máscara, el estimador y la memoria | Evita la clase entera de errores del repo de Sapienza |
| P14 | Simulador de referencia para probar el simulador en lote | Confianza en el componente más riesgoso |
| P15 | Métricas, umbrales, semillas y mapas fijados de antemano; líneas de base sin aprendizaje | Resultados que no se pueden acomodar después |
| P16 | Tres niveles de auditoría y manifiesto de hashes | Un tercero verifica según el tiempo que tenga |
| P17 | Árbitro automático con la cámara, controlado con cinta en una muestra fijada de antemano | Ensayos objetivos, con el error del árbitro medido |
| P18 | Registrar la tensión de batería | Explicar y compensar la deriva de los motores |
| P19 | Protecciones en el firmware | Ensayos seguros y repetibles |
| P20 | Regla de corte el 30/11 | La entrega no depende del hardware |
| P21 | Repetición en simulación de las acciones reales | Ubicar la causa de la brecha |
| P22 | Firmware con un contrato fijo y una política enchufable, que se carga como paquete con sus parámetros y sus vectores dorados | Cambiar de modelo sin recompilar y sin mezclar parámetros de entrenamientos distintos |
| P23 | Actualización por WiFi con vuelta atrás automática | Iterar con el robot en la arena, sin cable y sin riesgo de dejarlo inutilizable |

---

## 17. Relación con la materia y con la consigna

Los códigos entre corchetes son los de `resumen_materia_AR2.md`.

| Contenido de la materia | Dónde aparece en el proyecto |
| --- | --- |
| PPO: objetivo recortado, GAE, pérdida total [C01 p. 26–32] | Algoritmo central |
| Stable-Baselines3 y sus parámetros [C01 p. 34–35; V03] | Entrenamiento |
| Sim-to-real en cuatro pasos [C01 p. 41; V04 02:28–07:07] | Sección 12 |
| Control de frecuencia [S1 02:02:25] | Duración de cada tramo del paso, medida en la telemetría |
| Variar la semilla para comprobar robustez [V03 01:40] | 5 semillas por variante |
| SAC y TD3 para control continuo [D09; D10] | Experimento opcional E6 |
| Documentar con honestidad, líneas de base, semillas, resultados negativos [S4 02:07:40–02:09:17] | Protocolo de auditoría |

Lo que el proyecto usa y la materia no dio: máscara de acciones inválidas, curriculum y moldeado de recompensa por potencial. Conviene explicarlos brevemente en el informe.

**Cumplimiento de la consigna** [DP]:

| Requisito | Cómo se cumple |
| --- | --- |
| Script en Python que resuelva un problema real con una técnica del cursado | Notebook con PPO |
| Bibliotecas de entornos o entorno propio | Entorno propio |
| PDF de al menos 3 carillas con lo relevante del código | Informe (hito M7) |
| Explicar el problema, la solución y los inconvenientes | Secciones 2, 15 y resultados |
| Al menos 2 gráficos de convergencia | Curvas de E1: recompensa por episodio contra pasos, en entrenamiento y en validación |
| Comparar al menos 2 agentes | E1 compara 3 variantes; E0 compara dos juegos de hiperparámetros; E6 agrega otro algoritmo |
| El script funciona, en lo posible en Colab | Modo `SMOKE` |
| URL del repositorio | En el informe |
| Fecha límite 13/12/2026 | Cronograma |

El docente pidió validar el desafío por correo antes de avanzar [S1 00:20:29] y mencionó como válido un proyecto con robot real [S1 02:15:59].

---

## 18. Próximos pasos y preguntas abiertas

**Al 8/12/2026**, después de los ensayos reales ([sección 12.7](#127-resultados-en-la-arena-real-812)):

1. Correr en simulación las 10 disposiciones reales de dos cajas (`sim2real/reales/2026-12-08_dos_cajas.csv`) con la política actual, para separar la dificultad de la disposición de la brecha del modelo.
2. Sumar al simulador el sonar especular: una cara devuelve eco solo si el pie de la perpendicular desde el sonar cae sobre ella, a 50° o menos del eje.
3. Sumar al simulador el chasis real, con choques en los giros, y el paragolpes solo adelante.
4. Corregir la posición del sonar (11 cm del eje) y el desvío de los avances, que es hacia los dos lados.
5. Reentrenar E3/H1 y repetir la serie de dos cajas.
6. Escribir el informe (M7) con estos resultados.

**Al 7/12/2026** (revisión 4):

1. Agregar `OTA_PASSWORD` al `.env`. Se usa al compilar; nunca se muestra ni se sube.
2. Confirmar tres cosas de la red del `.env`: que tiene 2,4 GHz, que la PC está en la misma red y que el router no aísla a los clientes entre sí.
3. Medir con regla el lado del negro de un tag de esquina: fija la escala de la cámara.
4. Empezar por la etapa F0 del firmware ([sección 13.10](#1310-orden-de-implementación)).

**Primera semana (14/11/2026):**

1. Responder las preguntas de abajo.
2. Mandar el mail al docente con el tema y este plan resumido.
3. Fijar la cámara sobre la arena, o sobre una mesa para probar, y comprobar que ve las cuatro esquinas. Imprimir dos marcadores y ver desde qué altura se detectan. Es la prueba más barata de si la localización va a andar.
4. Conseguir las resistencias y el capacitor, e imprimir los seis marcadores.
5. Arrancar el simulador de referencia y la notebook.
6. Probar el primer día la integración de un entorno vectorizado mínimo con MaskablePPO.

**Preguntas que cambian detalles del plan:**

| # | Pregunta | Qué cambia |
| --- | --- | --- |
| 1 | ¿Qué cámara es: una webcam USB, un teléfono o un módulo del ESP32-S3? ¿Se puede fijar a unos 2 m sobre la arena? **Respondida el 7/12/2026:** Logitech StreamCam por USB. El primer montaje es el setup A: lente a 1,78 m, inclinada 25°. El setup 0 (vertical a 2 m) queda como referencia ([sección 5.4](#54-montajes-de-la-cámara)) | Si es un módulo del ESP32-S3, hace falta otra cámara para la PC (un teléfono como webcam alcanza) u otro microcontrolador para el robot. Con la StreamCam (67,5° × 41,2°) a 1,78 m, vertical no alcanza: por eso va inclinada |
| 2 | ¿Qué placa ESP32-S3 es exactamente? | Pines libres |
| 3 | ¿El eje de las ruedas motrices está en el centro del chasis o en un extremo? ¿Qué medidas tiene el chasis? ¿Hay lugar arriba para un marcador de 8 cm? | Radio de barrido, ancho de los huecos y posición del marcador |
| 4 | ¿Qué driver de motores y qué motores son? ¿Qué batería? | Zona muerta, tamaño de los pasos, alimentación |
| 5 | ¿Podés sumar dos microswitches? | Nivel H0 o H1 |
| 6 | ¿Qué sistema operativo y qué GPU tiene la máquina de entrenamiento? ¿Tiene Docker con soporte de GPU? | Empaquetado del entorno |
| 7 | ¿Cuánto lugar hay para la arena, a qué altura puede ir la cámara y cómo es la luz del lugar? | Tamaño de la arena y de los marcadores |
| 8 | El localizador usa OpenCV y necesita la cámara y la red local. ¿Lo corrés en un contenedor con solo esos dos accesos, o en un venv con versiones fijas? | Cómo se empaqueta esa herramienta |
| 9 | ¿El desafío es individual o en grupo? | Reparto de tareas y plazo |
| 10 | ¿El auditor es el docente o alguien más? ¿Tiene GPU? | Cuánto pesa el modo `SMOKE` |
| 11 | ¿La red WiFi tiene 2,4 GHz? ¿La PC y el robot pueden estar en la misma red, sin aislamiento de clientes? | Si no, la red pasa a ser el punto de acceso del propio ESP32 o un router aparte |
| 12 | ¿Aceptás una regla del firewall de Windows (y de Norton, si filtra) para UDP entrante en el puerto 4211, en red privada? | Sin ella, el robot no puede pedir la pose ni mandar la telemetría |

---

## 19. Apéndices

### A. Ejemplo de configuración

```json
{
  "run": {"modo": "FULL", "semillas": [0, 1, 2, 3, 4], "device": "cuda"},
  "hardware": {"nivel": "H0"},
  "arena": {"ancho_m": 1.6, "alto_m": 1.2, "radio_barrido_m": 0.12, "sonar_al_eje_m": 0.08},
  "episodio": {"pasos_max": 150, "d_llegada_m": 0.12, "d_exito_m": 0.15},
  "primitivas": {
    "AV": {"ds_m": 0.08, "dpsi_deg": 0, "tau": 1},  "AL": {"ds_m": 0.24, "dpsi_deg": 0, "tau": 2},
    "GI": {"ds_m": 0.0, "dpsi_deg": 30, "tau": 1},  "GD": {"ds_m": 0.0, "dpsi_deg": -30, "tau": 1},
    "RE": {"ds_m": -0.06, "dpsi_deg": 0, "tau": 1}
  },
  "giro": {"grilla_deg": 30, "a_grilla": true},
  "sonar": {"alcance_m": [0.03, 1.5], "semiangulo_deg": 15, "rayos": 7},
  "camara": {"setup": "A", "altura_marcador_m": 0.10, "pasos_sin_pose_max": 5,
             "setups": {"0": {"modelo": "webcam 78° (supuesta)", "altura_m": 2.0, "inclinacion_deg": 0},
                        "A": {"modelo": "Logitech StreamCam", "resolucion": [1920, 1080],
                              "altura_m": 1.78, "inclinacion_deg": 25, "borde_cercano_arena_m": 0.33}}},
  "memoria": {"sectores": 12, "edad_max_pasos": 8},
  "objetivo": {"edad_max_pasos": 10, "dist_min_a_obstaculo_m": 0.30},
  "mascara": {"variante": "avanzada", "d_freno_m": 0.15, "d_largo_m": 0.45, "margen_m": 0.03,
              "theta_alineado_deg": 15, "re_max": 2},
  "recompensa": {"w_p": 1.0, "w_s": 0.1, "d_seg_m": 0.25, "c_t": 0.02,
                 "R_obj": 20.0, "R_col": 10.0},
  "curriculum": {"pasos_M": [0.5, 1, 2, 3, 3.5], "repaso": 0.2},
  "ppo": {"n_envs": 1024, "n_steps": 64, "batch_size": 8192, "n_epochs": 4, "lr": 3e-4,
          "lr_lineal": true, "gamma": 0.99, "gae_lambda": 0.95, "clip_range": 0.2,
          "ent_coef": 0.005, "vf_coef": 0.5, "max_grad_norm": 0.5, "red": [64, 64]},
  "aleatorizacion": {"activa": true, "fuente": "sysid/sysid.json"},
  "mapas": {"entrenamiento": "maps/train_v3.npz", "validacion": "maps/val_120_v3.npz",
            "evaluacion": "maps/eval_600_v3.npz"}
}
```

**Configuración del robot** (revisión 4). Va en LittleFS, en formato `clave=valor`, y la genera `sysid.py`. El PWM es una fracción del techo de 6 V, como en `prueba_hw`. Los valores de abajo son de ejemplo, no medidos:

```
# config_robot.txt
primitiva.AV.pwm=0.45
primitiva.AV.ms=300
primitiva.AL.pwm=0.45
primitiva.AL.ms=1000
primitiva.RE.pwm=0.40
primitiva.RE.ms=400
giro.pwm=0.45
giro.ms_por_grado=11.5
giro.ms_min=120
freno.ms=150
sonar.factor_escala=1.025
pack.cal=1.000
pack.corte_v=6.6
```

El config de entrenamiento y la configuración del robot no se pisan: los parámetros del contrato viajan en el paquete `.pol`, y lo que se mide del robot queda en este archivo.

### B. Pseudocódigo de la máscara, el estimador y la memoria

Estas funciones se escriben una vez en la notebook y se portan a C. El simulador y el robot usan las mismas.

```python
from math import atan2, cos, degrees, hypot, radians, sin

AV, AL, GI, GD, RE = range(5)

def despeje(k, ds, cfg):
    """Distancia libre mínima en el sector k, desde el eje de giro, para avanzar ds."""
    return cfg.radio_barrido + ds * cos(radians(30 * k)) + cfg.margen

def mascara_avanzada(s_frente, dist, edad, bump_izq, bump_der, theta, edad_pose, re_seguidos, cfg):
    """s_frente: lectura del sonar de este paso, en metros.
    dist, edad: memoria por sectores vista desde el robot (12 valores; el sector 0 es el frente).
    theta: ángulo al objetivo, en radianes (positivo = a la izquierda).
    Devuelve 5 booleanos: True = acción permitida."""
    m = [True] * 5
    m[RE] = False                                   # retroceder es ir a ciegas
    obj_conocido = edad_pose <= cfg.edad_obj_max
    lado_objetivo = GD if (obj_conocido and theta < 0) else GI

    # 1. Contacto (solo H1)
    if bump_izq or bump_der:
        m[AV] = m[AL] = False
        m[RE] = re_seguidos < cfg.re_max
        if bump_izq and not bump_der: m[GI] = False
        if bump_der and not bump_izq: m[GD] = False
        return asegurar(m, lado_objetivo)

    # 2. Freno
    if s_frente < cfg.d_freno:
        m[AV] = m[AL] = False
        m[RE] = re_seguidos < cfg.re_max

    # 3. Hombros: no avanzar sin haber mirado a ±30°, ni con algo conocido al costado
    for k in (1, 11):                               # sectores de +30° y −30°
        if edad[k] >= cfg.edad_max or dist[k] < despeje(k, cfg.ds[AV], cfg):
            m[AV] = m[AL] = False
        elif dist[k] < despeje(k, cfg.ds[AL], cfg):
            m[AL] = False
    for k in (2, 10):                               # sectores de +60° y −60°
        if edad[k] < cfg.edad_max and dist[k] < despeje(k, cfg.ds[AV], cfg):
            m[AV] = m[AL] = False

    # 4. Paso largo
    if s_frente < cfg.d_largo:
        m[AL] = False

    # 5. Poda por objetivo: solo si se puede avanzar y la pose no está vencida
    if m[AV] and obj_conocido:
        if abs(theta) <= cfg.theta_alineado:
            m[GI] = m[GD] = False
        elif theta > 0:
            m[GD] = False
        else:
            m[GI] = False

    return asegurar(m, lado_objetivo)

def asegurar(m, lado_objetivo):
    # 6. Nunca vacía
    if not any(m):
        m[lado_objetivo] = True
    return m


def envolver(a):
    return atan2(sin(a), cos(a))

def giro_pedido(psi, accion, cfg):
    """Ángulo a girar para llegar al rumbo vecino de la grilla. Vale entre 15° y 45°, con signo."""
    paso = radians(cfg.grilla)                      # 30°
    h = round(psi / paso)                           # rumbo de grilla más cercano
    destino = (h + (1 if accion == GI else -1)) * paso
    return destino - psi

def actualizar_pose(x, y, psi, edad, accion, pose_medida, cfg):
    """Pose del eje de giro en el marco de la arena, en metros y radianes.
    (x, y, psi) es la pose con la que se decidió `accion`.
    pose_medida = (x, y, psi) de la cámara, o None si no llegó."""
    if pose_medida is not None:
        return pose_medida[0], pose_medida[1], pose_medida[2], 0
    if accion in (GI, GD):                          # sin pose: se supone el movimiento nominal
        psi = envolver(psi + giro_pedido(psi, accion, cfg))
    else:
        x, y = x + cfg.ds[accion] * cos(psi), y + cfg.ds[accion] * sin(psi)
    return x, y, psi, edad + 1

def objetivo(x, y, psi, x_obj, y_obj):
    """Distancia y ángulo al objetivo, respecto del frente del robot."""
    return hypot(x_obj - x, y_obj - y), envolver(atan2(y_obj - y, x_obj - x) - psi)


def actualizar_memoria(dist, edad, dx, dy, psi, lectura, cfg):
    """dist y edad: 12 sectores fijos a la arena; el sector j mira hacia el rumbo 30°·j.
    dx, dy: desplazamiento del eje de giro en este paso (pose nueva menos pose anterior).
    psi: rumbo actual. lectura: distancia del sonar de este paso, referida al eje de giro."""
    dist = [max(0.0, x - (dx * cos(radians(30 * j)) + dy * sin(radians(30 * j)))) if e < cfg.edad_max else x
            for j, (x, e) in enumerate(zip(dist, edad))]
    edad = [min(e + 1, cfg.edad_max) for e in edad]
    dist = [x if e < cfg.edad_max else cfg.alcance for x, e in zip(dist, edad)]   # vencidas: "sin dato"
    h = round(degrees(psi) / 30) % 12               # sector al que apunta el sonar
    dist[h], edad[h] = lectura, 0
    return dist, edad, h

def vista_del_robot(dist, edad, h):
    """Rota los sectores para que el 0 sea el frente. Es lo que usan la observación y la máscara."""
    return dist[h:] + dist[:h], edad[h:] + edad[:h]
```

### C. Registro de telemetría por paso

| Campo | Tipo | Contenido |
| --- | --- | --- |
| `seq` | uint32 | Número de paso |
| `t_ms` | uint32 | Reloj del ESP32 |
| `modo` | uint8 | REMOTO, A_BORDO, SYSID o MANUAL |
| `obs` | float32 × 36 | Observación que vio la red |
| `mask` | uint8 | 5 bits |
| `logits` | float32 × 5 | Salida de la red antes de la máscara |
| `accion` | uint8 | 0 a 4 |
| `pwm_izq`, `pwm_der`, `dur_ms` | int16 × 2, uint16 | PWM y duración de la primitiva ejecutada |
| `giro_pedido_mdeg` | int32 | Ángulo pedido en un giro; 0 en un avance |
| `eco_us` | uint16 × 3 | Los tres tiempos de eco crudos |
| `pose_rx` | float32 × 3, uint8 | Pose recibida de la PC (x, y, ψ) y cantidad de pedidos que hicieron falta; 0 si no llegó |
| `cuadro` | uint32 | Número de cuadro de la cámara con el que la PC contestó |
| `pose_est` | float32 × 3, uint8 | Pose que usó el robot y su antigüedad en pasos |
| `obj` | float32 × 2 | Distancia y ángulo al objetivo |
| `bumpers` | uint8 | 2 bits (H1) |
| `t_mover_ms`, `t_frenar_ms`, `t_medir_ms` | uint16 × 3 | Duración de cada tramo |
| `t_pose_ms` | uint16 | Tiempo entre el pedido de pose y la respuesta |
| `t_inferencia_us` | uint16 | Estimador + memoria + máscara + red |
| `v_bat_mv` | uint16 | Tensión de batería, si está el divisor |

Al inicio de cada episodio va además un registro de cabecera (revisión 4) con:
- la versión del firmware;
- el identificador del paquete de política y su `params_hash`;
- la configuración del robot.

### D. Inferencia en C

```c
// policy_weights.h lo genera la notebook: W1[64][36], b1[64], W2[64][64], b2[64], W3[5][64], b3[5]
static void capa(const float *W, const float *b, const float *x, float *y, int n_out, int n_in, int usar_tanh) {
    for (int i = 0; i < n_out; i++) {
        float s = b[i];
        for (int j = 0; j < n_in; j++) s += W[i * n_in + j] * x[j];
        y[i] = usar_tanh ? tanhf(s) : s;
    }
}

int elegir_accion(const float obs[36], uint8_t mask, float logits[5]) {
    float h1[64], h2[64];
    capa(&W1[0][0], b1, obs, h1, 64, 36, 1);
    capa(&W2[0][0], b2, h1, h2, 64, 64, 1);
    capa(&W3[0][0], b3, h2, logits, 5, 64, 0);
    int mejor = -1;
    for (int a = 0; a < 5; a++)
        if ((mask >> a) & 1)
            if (mejor < 0 || logits[a] > logits[mejor]) mejor = a;
    return mejor;   // la máscara nunca es 0: lo garantiza la regla 6
}
```

Son unas 6.700 multiplicaciones por inferencia. En un ESP32-S3 a 240 MHz debería tardar bastante menos que 5 ms (estimación; se mide con `t_inferencia_us`).

En la revisión 4, esta cuenta la hace el motor `mlp` con los tamaños y las activaciones que trae el paquete. Es el mismo código, con las dimensiones como variables y los pesos en la PSRAM en vez de en la flash.

### E. Referencias

- Tsampazis, K., Kirtas, M., Tosidis, P., Passalis, N. y Tefas, A. (2023). *Deep Reinforcement Learning With Action Masking for Differential-Drive Robot Navigation Using Low-Cost Sensors*. IEEE MLSP 2023. PDF en la raíz de este directorio.
- Repositorio `manu-kick/RL_2024_Sapienza` (Comito y Rucci, 2024), commit `82710a6` del 31/01/2024. Leído, no ejecutado.
- Schulman, J. et al. (2017). *Proximal Policy Optimization Algorithms*.
- Huang, S. y Ontañón, S. (2022). *A Closer Look at Invalid Action Masking in Policy Gradient Algorithms*. FLAIRS. Es la referencia [13] del paper.
- Ng, A., Harada, D. y Russell, S. (1999). *Policy Invariance Under Reward Transformations*.
- Material de la materia: `resumen_materia_AR2.md`, diapositivas en `cursada/` y `docs/`.

Diagramas: `plan_robot_img/*.svg`.
