# Ensayos en la arena real

## 8/12/2026: disposición A (arena vacía), hito M5

Se pide que el robot llegue al objetivo en 8 de 10 pares. Se corrieron A1 a A8, y **llegó en los 8**. Con eso se dio por cumplido el hito y no se corrieron A9 ni A10.

Detalle por episodio: `2026-12-08_disposicion_A.csv`. Los registros crudos (telemetría, poses y resultado de cada episodio) quedan en `pc/ensayos/2026-12-08/`, que git ignora.

### Condiciones

- **Arena.** 1,58 × 1,26 m con paredes. El marco es el de `pc/calibracion/arena_setup_A.json`.
- **Cámara.** StreamCam en el setup A.
- **Robot.**
  - Política `f82d285c` (E3/H1 s0) en modo `REMOTO`: la PC calcula los logits y el robot hace todo lo demás (contrato, máscara, primitivas).
  - Firmware: `20c5481` en el A1 y `0b12bdd-dirty` desde el A2. La versión nueva tiene el disparo descartado del sonar, que se describe más abajo.
- **Inicio.** El robot se puso a mano. La cámara medía la pose y el robot se arrancaba cuando quedaba a 5 cm o menos y a 5° o menos del inicio del par (en el A4, a 5,3°). Las poses reales están en el CSV.
- **Objetivo.** El punto del par, dado por coordenadas (`o x,y`), sin el ID 5.
- **Llegada.** El robot declara la llegada con su distancia estimada ≤ 0,12 m. El árbitro, con la cámara, pide ≤ 0,15 m.

### Resultados

| Par | Pasos (real) | Pasos (simulación, mediana) | Distancia final con la cámara |
| --- | --- | --- | --- |
| A1 | 10 | 10,5 | 9,8 cm |
| A2 | 8 | 12 | 11,4 cm |
| A3 | 11 | 11 | 7,1 cm |
| A4 | 5 | 8 | 11,6 cm |
| A5 | 10 | 9 | 9,1 cm |
| A6 | 7 | 7 | 8,0 cm |
| A7 | 8 | 12 | 1,8 cm |
| A8 | 16 | 15 | 7,9 cm |

La columna de simulación sale de `../disposiciones_FULL_c9d1c8d2/episodios.csv`: E3/H1 s0, condición estándar, 100 repeticiones por par. En simulación esta política llega en el 99,7 % de los episodios de la disposición A.

En todos los episodios:
- **Recálculo.** Rehacer en la PC el contrato y la política con los datos crudos dio lo mismo que calculó el robot: logits con diferencias ≤ 1e-6.
- **Poses al día.** En los episodios que valen, la pose del último paso y la pose final, tomada con el robot quieto, difieren 1 cm o menos. Son la misma posición, porque después del último paso el robot no se mueve. Esto se controla por lo que pasó en el A3: ver abajo.

### Episodios que no cuentan

- **Primer episodio, objetivo con el ID 5.**
  - Fue la prueba de humo: llegó, en 26 pasos.
  - El objetivo estaba a 23 cm de la pared del fondo, y en el entrenamiento siempre estuvo a 30 cm o más. A 13 cm del objetivo, el robot estuvo 18 pasos girando y probando avances hasta entrar.
- **A2, primer intento: anulado.**
  - **Qué pasó.** En el paso 1 el robot se pausó por el sonar.
  - **Causa.** El primer disparo de cada medición casi nunca respondía: 150 de 151 pasos en el banco. Mirando en diagonal a un rincón, los otros dos disparos daban «sin eco», y el firmware tomaba esa combinación como falla del módulo.
  - **Arreglo.** En `firmware/robot/src/hw/sonar.cpp`:
    - se hace un disparo que se descarta antes de los tres que cuentan;
    - si ninguno da eco pero alguno respondió, la lectura vale «sin eco».

    Ahora falla menos de 1 disparo de cada 10, y la medición tarda unos 225 ms en vez de 150.
- **A3, primer intento: no vale.**
  - **Qué pasó.** El árbitro lo marcó como colisión por un avance corto, pero no hubo choque. Desde el paso 1, la cámara pasó poses atrasadas medio segundo, alrededor de un paso.
  - **Prueba.** La pose del último paso era (1,05; 0,58) y la final, (0,99; 0,43): 16 cm de diferencia. La final coincide con dos avances largos completos.
  - **Arreglo.** En `pc/localizador.py`:
    - ffmpeg marca cada cuadro con la hora de la PC (`-use_video_device_timestamps 0`, filtro `showinfo`). Las marcas de la propia cámara se adelantan 2,8 ms por segundo respecto del reloj de la PC, así que no sirven;
    - con esas marcas, `Camara` estima cuándo se capturó cada cuadro y cuánto esperó en la cola;
    - `pedir_pose` descarta los cuadros capturados antes del pedido;
    - el servidor (`pc/pc_en_el_lazo.py`) reinicia la cámara si la cola pasa de 150 ms al iniciar un episodio, y al cerrar cada uno compara la pose del último paso con la final.

    La causa de la cola no se encontró. Con el arreglo, la cola se mantuvo entre 3 y 44 ms en todos los episodios siguientes.

### Otros cambios durante los ensayos

- **Cámara a 1080p MJPEG y 60 cuadros/s** (antes, 30). La pose se contesta en 30 ms de mediana, contra 55 ms antes.
- **Detector con `errorCorrectionRate` = 1.0.**
  - Con el foco blando (nitidez ~38, contra ~200 a la mañana), el marcador del robot aparecía como candidato, pero con bits mal leídos.
  - Con este valor el detector corrige hasta 5 bits: el robot se detectó en todos los cuadros, la pose es la misma cuando ambos detectores lo ven y no apareció ningún ID falso en 27 imágenes.
- **Rueda loca.** En el A5, los dos primeros giros salieron cortos (14° y 10° de 29° y 15°). Pudo ser la rueda loca, que queda torcida al acomodar el robot a mano.

## 8/12/2026: objetivo con el ID 5, sin obstáculos

Cinco episodios con las posiciones de inicio y objetivo elegidas a mano, para variar los casos: el objetivo a la espalda, de costado, de frente y una diagonal larga. **Llegó en los 5.**

Detalle por episodio: `2026-12-08_id5_sin_obstaculos.csv`.

### Condiciones

- **Robot, política y firmware.** Los mismos que en la disposición A, desde el A2.
- **Objetivo.** Es el centro del ID 5 sobre el piso. La cámara lo mide al iniciar cada episodio, con la mediana de 5 cuadros.
- **Reglas del banco de mapas.** Antes de arrancar se comprobaba que se cumplieran:
  - el objetivo a 30 cm o más de las paredes;
  - el robot a 17 cm o más;
  - 40 cm o más entre los dos.

  Un primer intento con el papel a 24 cm de una pared no se corrió.
- **Video.** Cada episodio se grabó en color con la cámara (`pc/video.py`). Al cerrar el episodio, el servidor arma un GIF con el círculo de llegada, el recorrido según la cámara, el paso, la acción y la distancia. Los GIF de esta serie están en `../../gifs_0_obstaculos/`. Los números de archivo van al revés que los de la tabla: `episodio5.gif` es el n.º 1 y `episodio1.gif`, el n.º 5. El CSV tiene la correspondencia en la columna `gif`.

### Resultados

| # | Inicio (m, rumbo) | Objetivo (m) | Objetivo a la pared | Distancia inicial | Ángulo al objetivo | Pasos | Distancia final con la cámara | GIF |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | (0,38; 0,29), 207° | (1,24; 0,96) | 30 cm | 1,09 m | −169° | 22 | 10,0 cm | `episodio5.gif` |
| 2 | (1,29; 0,57), 270° | (0,35; 0,83) | 35 cm | 0,97 m | −105° | 12 | 3,6 cm | `episodio4.gif` |
| 3 | (0,28; 1,00), 328° | (1,27; 0,37) | 31 cm | 1,17 m | −1° | 20 | 11,1 cm | `episodio3.gif` |
| 4 | (0,32; 0,34), 214° | (0,95; 0,72) | 54 cm | 0,73 m | +177° | 19 | 11,0 cm | `episodio2.gif` |
| 5 | (0,37; 0,70), 0° | (0,95; 0,72) | 54 cm | 0,58 m | +3° | 11 | 2,5 cm | `episodio1.gif` |

En todos:
- el recálculo en la PC coincide con el robot;
- la pose del último paso y la final difieren 0,3 cm o menos.

### Lo que se vio

- **Primero mira alrededor.** Aun con el objetivo de frente (#5), la política gira primero hacia los costados y después avanza. Lo mismo se ve en los pares de la disposición A.
- **Llegadas de costado.** En los episodios 1 y 4, el robot quedó a 14–16 cm del objetivo con un ángulo grande. Con ese ángulo, la máscara solo deja girar. Después de alinearse eligió el avance largo (24 cm), que lo llevó al otro lado del objetivo; terminó igual a 12 cm o menos, pero con 5 o 6 pasos de más. Falta ver si en simulación pasa con la misma frecuencia.

## 8/12/2026: una caja

Diez corridas con una caja entre el robot y el objetivo (ID 5), en una posición distinta en casi todas. **Llegó en las 10, sin ningún choque.**

Detalle por episodio: `2026-12-08_una_caja.csv`. GIF: `../../gifs_1_obstaculos/`. Como en la serie anterior, los números de los GIF van al revés: `episodio10.gif` es la corrida 1 y `episodio1.gif`, la 10. El CSV tiene la correspondencia en la columna `gif`.

### Condiciones

- **Robot, política y firmware.** Los mismos que en las series sin obstáculos.
- **La caja.** Tiene la tapa blanca, 22 × 12,5 cm de base y unos 9 cm de alto, más que el sonar: la vio en todas las corridas. Está dentro de los tamaños del entrenamiento: lados de 10 a 30 cm.
- **Medición de la caja.** El marcador que se le pegó arriba (ID 6) salió impreso de unos 3,5 cm en lugar de 8, y la cámara no lo lee. Por eso la caja se midió así:
  - **Corridas 1 y 2:** con una foto, antes de empezar. La posición se cargó fija en el servidor.
  - **Corridas 3 a 5:** la caja se movió entre corridas y el servidor siguió usando la posición de la corrida 1. Se midió después con el video de cada episodio. El registro guarda las dos posiciones: `obstaculo`, la real, y `obstaculo_cargado`, la que usó el servidor.
  - **Desde la corrida 6:** el servidor la mide sola al iniciar cada episodio, por la tapa blanca (`localizador.caja_blanca`), con la altura conocida. Contra la foto, la medición difiere 1 cm o menos.
- **Reglas.** Antes de cada corrida se controlaron:
  - las del banco de mapas: el objetivo a 30 cm o más de las paredes y de la caja, el inicio a 17 cm o más, y 40 cm o más entre los dos;
  - que la caja quedara en el camino: a 15 cm o menos de la recta entre el inicio y el objetivo. En 8 de las 10 corridas quedó a 4 cm o menos; en la 5, a 11 cm, y en la 6, a 14 cm.
  - **Pasos angostos.** Al principio también se pedía que cada paso entre la caja y una pared fuera cerrado o de 27 cm o más, como en la disposición B. Pero el entrenamiento sí tiene pasos angostos: solo exige que exista algún camino. Por eso esa regla quedó como aviso. Dos corridas tuvieron un paso más angosto: la 5, de 23 cm, y la 7, de 26 cm.
- **Arbitraje.** El primer contacto del paragolpes termina el episodio como choque. No hubo ninguno.

### Resultados

| # | Inicio (m, rumbo) | Objetivo (m) | Caja: centro (m), giro | Caja a la recta | Pasos | Distancia final |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | (0,26; 0,62), 1° | (1,24; 0,65) | (0,75; 0,63), 90° | 0 cm | 19 | 7,4 cm |
| 2 | (1,15; 0,64), 182° | (0,34; 0,61) | (0,75; 0,63), 90° | 0 cm | 64 | 4,0 cm |
| 3 | (1,22; 0,22), 134° | (0,39; 0,88) | (0,89; 0,52), 54° | 0 cm | 34 | 7,7 cm |
| 4 | (0,35; 0,42), 180° | (1,17; 0,41) | (0,71; 0,42), −88° | 0 cm | 48 | 10,2 cm |
| 5 | (1,23; 0,94), 173° | (0,38; 0,33) | (0,79; 0,92), −90° | 11 cm | 14 | 11,1 cm |
| 6 | (1,19; 0,91), 271° | (0,38; 0,33) | (1,16; 0,57), 0° | 14 cm | 21 | 10,2 cm |
| 7 | (0,25; 0,27), 31° | (1,00; 0,76) | (0,69; 0,38), −51° | 3 cm | 11 | 8,2 cm |
| 8 | (0,26; 0,29), 39° | (1,00; 0,76) | (0,56; 0,64), −47° | 2 cm | 14 | 8,4 cm |
| 9 | (0,28; 0,77), 177° | (1,00; 0,76) | (0,59; 0,78), −87° | 0 cm | 32 | 6,7 cm |
| 10 | (0,34; 0,89), 90° | (1,23; 0,38) | (0,77; 0,83), −89° | 4 cm | 21 | 11,1 cm |

En todas:
- el recálculo en la PC coincide con el robot;
- la pose del último paso y la final difieren 0,1 cm o menos.

El giro de la caja es la dirección de su lado largo.

**Un intento anulado (corrida 6, episodio 1796775387).** El robot pidió la pose inicial y la PC no la contestó, así que terminó en el paso 0 sin moverse. El servidor tampoco recibió el fin del episodio. La causa no se confirmó. Lo más probable es que el hilo de recepción UDP del servidor (`enlace._rx`) haya terminado por un error de red, que entonces cortaba la recepción sin avisar. Ahora avisa y sigue, y el comando `hilos` del servidor muestra en qué está cada hilo. La misma disposición se repitió y llegó. El intento queda en el CSV como `anulado`.

### Lo que se vio

- **Giros alternados frente a la caja.** Cuando el robot queda de frente a la caja y muy cerca (sonar a 4–7 cm), la máscara no deja avanzar. Si gira 30°, el sonar ve libre, y la política vuelve a girar hacia el objetivo, que está detrás de la caja. Así alterna giros durante muchos pasos: unos 45 en la corrida 2 y 11 en la 9. Siempre terminó saliendo con un avance largo hacia un costado. Falta ver si en simulación pasa lo mismo con la misma caja.
- **Rodeos.** Rodeó la caja por los dos lados, según la disposición. Nunca la tocó.
- **Pasarse del objetivo.** Igual que en la serie anterior, en la corrida 4 quedó a 12 cm sin declarar la llegada, y el avance largo siguiente lo pasó del objetivo: 14 pasos de más.
- **El sonar contra la caja.** En las corridas 1 y 2, el sonar midió las caras de la caja donde las ubicó la cámara, con 1–2 cm de diferencia. En la 4, lo que parecía un eco sin explicación era la caja, que se había movido.
