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
- **La caja.** Tiene la tapa blanca, 22 × 12,5 cm de base y 10,5 cm de alto, más que el sonar, que tiene el centro a 7,5 cm: la vio en todas las corridas. Está dentro de los tamaños del entrenamiento: lados de 10 a 30 cm.
- **Medición de la caja.** El marcador que se le pegó arriba (ID 6) mide unos 7 cm de lado, no los 8 del PDF. A esa distancia de la cámara y con el foco blando de la tarde, la cámara no lo lee. Por eso la caja se midió así:
  - **Corridas 1 y 2:** con una foto, antes de empezar. La posición se cargó fija en el servidor.
  - **Corridas 3 a 5:** la caja se movió entre corridas y el servidor siguió usando la posición de la corrida 1. Se midió después con el video de cada episodio. El registro guarda las dos posiciones: `obstaculo`, la real, y `obstaculo_cargado`, la que usó el servidor.
  - **Desde la corrida 6:** el servidor la mide sola al iniciar cada episodio, por la tapa blanca (`localizador.caja_blanca`), con la altura conocida. Contra la foto, la medición difiere 1 cm o menos.
  - **Altura.** En toda la serie se cargaron 9 cm de alto (columna `caja_alto_m` del CSV); la caja mide 10,5. Con la tapa 1,5 cm más alta de lo supuesto, la posición medida queda corrida unos 8 mm, alejándose de la cámara. Las cifras de la serie no cambian.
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

## 8/12/2026: dos cajas

Diez corridas, de la 4 a la 13, con dos cajas entre el robot y el objetivo (ID 5). **Llegó en 7 de 10; en 3, sin ningún contacto.** Las 3 fallas fueron choques: el robot quedó trabado contra una caja.

En simulación, en la disposición B (tres cajas), las políticas E3/H1 llegan en el 99,5 % de los episodios y sin ningún contacto en el 78,5 % (3 semillas, una de ellas la usada aquí; `../LEEME.md`). Las disposiciones no son las mismas, pero la diferencia es grande. Se explica sobre todo por tres diferencias con el simulador, que están en «Lo que se vio»: esquinas que el sonar no ve, giros que chocan y roces que el paragolpes no detecta.

Antes de la serie hubo tres corridas con otros objetos (1 a 3). Después de cerrarla se hicieron dos extras para juntar GIF (14 y 15). Ninguna de esas cinco entra en las cifras.

Detalle por episodio: `2026-12-08_dos_cajas.csv`, con las 15 corridas; la columna `grupo` dice cuáles son de la serie. GIF: `../../gifs_2_obstaculos/`, de 10 de las 12 corridas de la 4 a la 15. La columna `gif` del CSV dice cuál es cuál. Los de las corridas 5 y 9 no se publican.

### Condiciones

- **Robot, política y firmware.** Los mismos que en las series anteriores.
- **Las cajas.**
  - **Blanca:** la de la serie de una caja, de 22 × 12,5 cm de base y 10,5 cm de alto, ahora con lastre. El servidor la mide sola por la tapa blanca.
  - **Azul:** de cartón, de 32 × 14 cm de base y unos 18 cm de alto (estimado), con el ID 7 arriba. Se mide por el marcador. Hasta la corrida 8 se registró con 14,6 cm de ancho, lo que dio la cámara; desde la 9, con 14, medido a mano. Su largo pasa 2 cm el máximo del entrenamiento (30 cm).
  - **El ID 7.** En el centro de la arena el detector no lo lee a la escala normal. Por eso `Localizador.medir_obstaculo` prueba también con la imagen al doble. Con el foco de la tarde (nitidez de 30 a 38, contra unos 200 a la mañana) queda al límite: a veces hubo que repetir la medición.
  - **Cajas que se tapan.** Si la azul, que es más alta, queda entre la cámara y la blanca, le tapa parte de la tapa. En la corrida 14 la blanca se midió de 15 cm de largo, y su posición en el registro está corrida. Para la 15 se reacomodaron.
- **Reglas.** Las mismas que en la serie de una caja: las del banco de mapas, y al menos una caja en el camino, a 15 cm o menos de la recta entre el inicio y el objetivo. En 7 de las 10 corridas las cajas quedaron a 6 cm o menos una de la otra: juntas forman una pared que el robot tiene que rodear.
- **Arbitraje.** Cambió respecto de la serie de una caja:
  - **Los contactos no terminan el episodio** (`--contacto-termina 0`), como en el entrenamiento de H1. Lo termina tener más de 5 pasos seguidos con contacto. Por eso se dan dos cifras: llegadas, y llegadas sin ningún contacto (éxito limpio).
  - **Pasos bloqueados.** También cuenta como contacto que la cámara mida que el avance anterior movió menos del 30 % de lo nominal, o que el giro anterior giró menos del 30 % de lo pedido (solo en giros de 5° o más). Así se detecta a un robot trabado de costado, que el paragolpes no ve.
  - **Atascado.** Con más de 5 pasos seguidos con paragolpes o bloqueados, la PC para al robot y el resultado es choque. Esta regla se agregó después de la corrida 5 (`pc/arbitro.py`, `pc/pc_en_el_lazo.py`). Se probó contra los 711 giros y 142 avances de todos los episodios del día en modo `REMOTO`. Marca la corrida 5 y el final de la previa 1, y además episodios en los que la pose de la cámara estaba fija o atrasada, que no son choques. Por eso sin cámara (en el banco) no se aplica.
  - **Roces.** Los que no frenan ni bloquean al robot los anota quien opera (corridas 7 y 13).

### Resultados

| # | Inicio (m, rumbo) | Objetivo (m) | Caja blanca: centro (m), giro | Caja azul: centro (m), giro | Cajas a la recta (blanca / azul) | Entre las cajas | Resultado | Pasos | Distancia final | Contactos (pasos) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4 | (0,22; 0,46), 1° | (1,23; 0,38) | (0,72; 0,46), −89° | (0,52; 0,21), 0° | 0 / 14 cm | 6 cm | Éxito limpio | 52 | 6,0 cm | — |
| 5 | (0,27; 0,95), 330° | (1,23; 0,38) | (0,83; 0,73), 90° | (0,60; 0,53), 3° | 0 / 5 cm | 2 cm | Choque, atascado | 23 | — | Paragolpes en 12 y 13; bloqueado de 18 a 44 |
| 6 | (0,25; 0,94), 316° | (1,23; 0,38) | (0,81; 0,67), −90° | (0,55; 0,46), −2° | 0 / 12 cm | 4 cm | Éxito limpio | 25 | 11,2 cm | — |
| 7 | (0,61; 1,05), 264° | (1,23; 0,38) | (0,33; 0,86), −88° | (0,93; 0,80), −89° | 24 / 0 cm | 46 cm | Éxito | 18 | 5,6 cm | 5 |
| 8 | (1,26; 0,94), 210° | (0,34; 0,35) | (0,64; 0,77), −53° | (0,79; 0,52), −53° | 8 / 0 cm | 2 cm | Choque, atascado | 34 | — | 13 a 17, 29 a 34 |
| 9 | (1,19; 0,97), 210° | (0,34; 0,35) | (0,78; 0,50), −59° | (0,62; 0,77), −60° | 2 / 1 cm | 4 cm | Choque, atascado | 137 | — | 118, 122, 132 a 137 |
| 10 | (1,26; 0,93), 209° | (0,34; 0,35) | (0,87; 0,56), 51° | (0,72; 0,78), −38° | 1 / 0 cm | 3 cm | Éxito | 81 | 5,6 cm | 14, 16, 48, 49 |
| 11 | (0,98; 1,05), 270° | (0,34; 0,35) | (0,78; 0,56), 0° | (1,11; 0,55), −90° | 6 / 26 cm | 14 cm | Éxito limpio | 25 | 2,0 cm | — |
| 12 | (0,25; 0,94), 359° | (1,20; 0,34) | (0,60; 0,63), −88° | (0,87; 0,73), −1° | 0 / 0 cm | 4 cm | Éxito | 53 | 6,9 cm | 6, 7 |
| 13 | (1,25; 0,97), 178° | (0,32; 0,91) | (0,79; 0,99), −90° | (0,38; 0,49), 1° | 0 / 35 cm | 37 cm | Éxito | 27 | 8,4 cm | Roces de 15 a 26, vistos por el operador |

| Serie (4 a 13) | Llegadas | Sin ningún contacto |
| --- | --- | --- |
| Total | 7 de 10 | 3 de 10 |

El giro de cada caja es la dirección de su lado largo. La distancia a la recta es la del borde de la caja; 0 cm quiere decir que la recta la cruza.

**Corrida 5.** Es la única que se corrió sin la regla de atascado. En el paso 10 avanzó hacia una esquina de la caja blanca que el sonar no vio. La empujó y la giró, aun con lastre, y quedó trabado de costado pidiendo el mismo giro. En el paso 44 el operador lo sacó a mano; lo que sigue, que incluye una llegada en el paso 87, no cuenta. Con la regla, que se aplicó después sobre el registro, la PC lo habría parado en el paso 23. Eso dice la tabla.

En todas las corridas:
- el recálculo en la PC coincide con el robot;
- la pose del último paso y la final difieren 0,1 cm o menos.

### Corridas que no cuentan

- **Previas (1 a 3).**
  - **Condiciones.** Se corrieron con la caja blanca y otro objeto, y con la regla de la serie de una caja: el primer contacto termina el episodio. Las tres terminaron con el paragolpes.
  - **Corrida 1.** El segundo objeto era una caja oscura de 25,5 × 8,8 × 15,5 cm, más angosta que las del entrenamiento. El sonar no vio sus esquinas; el robot la empujó y el paragolpes saltó en el paso 54.
  - **Corridas 2 y 3.** El segundo objeto era un estuche de unos 23 × 10,7 × 15 cm, de otro material y abombado. En los barridos devuelve peor el eco en oblicuo que la caja blanca (`../../sysid/crudos/sonar_barrido_*.txt`). En la 2, el robot avanzó contra la caja blanca, que el sonar no vio. En la 3, tocó el estuche al girar a 1 cm de él.
  - **Después.** El estuche se cambió por la caja azul, de cartón como la blanca, y se pasó a la regla de contacto del entrenamiento. La serie empieza en la corrida 4, la primera con los dos cambios.
- **Extras (14 y 15).** Se hicieron después de cerrar la serie, para tener 10 GIF publicables.
  - **Corrida 14.** Choque: quedó atascado contra la cara de la caja azul y la PC lo paró en el paso 39.
  - **Corrida 15.** Llegó sin contactos, en 128 pasos y a 5,1 cm, después de vacilar unos 100 pasos frente a las dos cajas en línea.
  - **Con las extras**, las llegadas serían 8 de 12, y 4 de 12 sin contacto.

### Lo que se vio

- **Esquinas que el sonar no ve.**
  - **Por qué.** Una cara lisa refleja el sonido como un espejo: el eco vuelve solo si el sonar la tiene más o menos de frente. Desde la diagonal de una esquina, ninguna de las dos caras queda de frente, y la arista devuelve muy poco. El simulador, en cambio, da eco con cualquier rayo que toque una superficie con 35° de incidencia o menos, así que casi siempre ve la esquina.
  - **Cuánto.** Se contaron los pasos en que el simulador vería una caja a 40 cm o menos y el sonar real no la vio. Con una caja fue el 0,7 %; con dos, el 5,2 %, en las 9 corridas de la 4 a la 12. En 18 de esos 23 pasos, el robot estaba en diagonal a la esquina.
  - **Efecto.** Así empezó el choque de las corridas 5, 8 y 10.
  - **Por qué casi no pasó con una caja.** En esa serie, la caja quedó siempre atravesada en el camino, con una cara hacia el robot.
  - **Fuentes.** Script: `sonar_esquinas.py`. Barridos del sonar en el lugar: `../../sysid/crudos/sonar_barrido_*.txt`. Detalle: `../../informe/bitacora.md`.
- **Giros que chocan.** En el simulador el robot es un círculo y los giros nunca chocan. El chasis real, en cambio, se traba de costado contra una caja, y la política, que es determinista, repite el mismo giro. Pasó en las tres fallas (5, 8 y 9) y en la extra 14. La regla de atascado corta estos casos, pero no los evita.
- **Vacilación frente a dos cajas en línea.** El robot alterna giros frente a la pared que forman las cajas: unos 110 pasos en la corrida 9, que terminó trabada, y unos 100 en la extra 15, que llegó. Con una caja, esas vacilaciones duraban de 11 a 45 pasos.
- **Roces que el paragolpes no ve.** Los dos finales de carrera están adelante. En las corridas 7 y 13, el operador vio roces de costado que no registraron. El simulador detecta los contactos de la mitad delantera durante los avances, fuera de la zona muerta frontal, pero ninguno durante los giros. Esto responde la duda de `../LEEME.md`: de costado, los finales de carrera reales no detectan.
- **Contacto con una cara vista en diagonal (corrida 12).** El sonar vio la caja: leyó 0,39, 0,31 y 0,23 m. Pero la máscara solo dejaba avanzar, porque el robot estaba alineado con el objetivo y la lectura pasaba los 15 cm de freno. Con la cara en diagonal, el tercer avance la tocó con la esquina delantera.
- **Llegó sin cámara durante 4 pasos (corrida 13).**
  - **Qué pasó.** Al rozar la caja blanca se dobló el papel del marcador del robot, y la cámara lo perdió en los pasos 15 a 18.
  - **Resultado.** El robot siguió con su propia estimación, a partir de los pasos que dio (la distancia pasó de 0,47 a 0,40 m), y llegó a 8,4 cm.
  - **El entrenamiento.** Pierde entre el 0 y el 5 % de las poses y da el objetivo por conocido hasta 10 pasos sin pose.
  - **El firmware.** Pausa el episodio a los 5 pasos seguidos sin pose (`pose.sin_pose_max`): quedó a uno del límite.
- **Pausa por WiFi (corrida 9).** En el paso 29 no llegó la decisión de la PC (RSSI −68 dBm), y el robot se pausó 134 s (`SIN_PC`) hasta que se reanudó a mano. El GIF local está rearmado sin esos cuadros (`episodio.gif`); el original es `episodio_con_pausa.gif`.
- **GIF retocado (corrida 6).** Se veían los pies del operador, fuera de la arena, a la izquierda de la pared de los ID 0 y 3. En todos los cuadros se taparon con ese mismo pedazo de piso, tomado de la corrida 7 con la misma cámara (la mediana de 10 cuadros). La arena no se tocó. El original queda en `pc/ensayos/2026-12-08/214048_ep1796787648/episodio.gif`.

## 10/12/2026: la red en la PC (REMOTO) contra la red en el ESP32 (A_BORDO)

Tres pares de episodios con las dos cajas. En cada par, el robot sale del mismo inicio hacia el mismo objetivo, una vez con la red de 64-64 en la PC y otra en el ESP32. Es la primera vez que la red corre a bordo en episodios: hasta acá solo había corrido en la autoprueba del paquete.

**La decisión tarda 0,80 ms en el ESP32 y 9,9 ms de mediana en `REMOTO` (p95 42 ms, máximo 111 ms), pero el paso solo baja de 747 a 738 ms de mediana.** Llegadas: 2 de 3 en `REMOTO` y 3 de 3 en `A_BORDO`, una de ellas con una continuación (ver abajo).

Detalle por tramo: `2026-12-10_remoto_vs_a_bordo.csv`, generado por `remoto_vs_a_bordo.py` desde `pc/ensayos/2026-12-10/`, que git ignora. GIF: `../../gifs_remoto_vs_a_bordo/`.

### Condiciones

- **Robot, política y firmware.** Los mismos de las series del 8/12: paquete `f82d285c` (E3/H1 s0), firmware `0b12bdd-dirty`. Cambia solo el módulo de la política: `PoliticaRemota` o `PoliticaMLP` (`firmware/robot/src/sistema/control.cpp`, `correrEpisodio`).
- **Cajas.** La blanca (22 × 12,5 × 10,5 cm), ahora con el ID 6 arriba y medida por el marcador (`ob marcador 6 0.22,0.125,0.105`), y la azul con el ID 7 (`ob marcador 7 0.32,0.14,0.18`).
- **Reglas.** Las del banco de mapas, como en la serie de dos cajas, con `--contacto-termina 0` y la regla de atascado.
- **El mismo inicio.** Después del primer episodio de cada par, el operador volvió a poner el robot a mano. El segundo episodio se arrancaba si la cámara lo medía a 2 cm o menos y a 3° o menos del inicio del primero, con las cajas a 1 cm o menos de donde estaban. Quedó a 0,7 cm y 3,1°, a 0,9 cm y 2,4°, y a 1,1 cm y 0,8°.
- **Orden alternado.** `REMOTO` primero en los pares 1 y 3, y `A_BORDO` primero en el 2, para que la descarga del pack no favorezca a un modo. El pack midió de 7,74 a 7,71 V al empezar cada episodio.
- **Tiempo de la red en la PC.** Desde este día, el servidor anota en `decisiones.jsonl` cuánto tarda `politica.logits` en cada decisión de `REMOTO`. Así se separa la cuenta de la red del viaje por WiFi, que el robot mide junto (`t_inferencia_us`).
- **Foco.** Nitidez de 150 a 153 durante los tres pares. Al reiniciar el servidor para el tramo 2 del par 3, bajó a 32 (ver abajo).

### Resultados

| Par | Modo | Resultado | Pasos | Duración | Distancia final | Decisión: mediana / p95 / máx. | Paso (mediana) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | REMOTO | Éxito limpio | 19 | 15,7 s | 6,4 cm | 13,3 / 51 / 53 ms | 758 ms |
| 1 | A_BORDO | Éxito limpio | 20 | 16,7 s | 7,8 cm | 0,80 / 1,03 / 1,10 ms | 739 ms |
| 2 | A_BORDO | Éxito limpio | 25 | 20,4 s | 5,3 cm | 0,80 / 0,90 / 1,17 ms | 740 ms |
| 2 | REMOTO | Éxito limpio | 22 | 19,0 s | 8,2 cm | 9,0 / 36 / 107 ms | 758 ms |
| 3 | REMOTO | Tiempo agotado | 150 | 114,7 s | 76,4 cm | 9,7 / 36 / 111 ms | 746 ms |
| 3 | A_BORDO | Parado en el paso 62; con el tramo 2, éxito en el 67 | 62 + 5 | 47,4 + 4,7 s | 6,2 cm | 0,80 / 0,84 / 1,23 ms | 734 ms |

| Modo | Decisiones | Mediana | p95 | Máx. | Desvío | Más de 20 ms | Decidir, del tiempo del episodio | Paso (mediana) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| REMOTO | 191 | 9,9 ms | 42 ms | 111 ms | 16,7 ms | 23 % | 2,1 % | 747 ms |
| A_BORDO | 113 | 0,80 ms | 0,90 ms | 1,23 ms | 0,07 ms | 0 % | 0,1 % | 738 ms |

- **La red en la PC tarda 46 µs** de mediana (p95 66 µs, máximo 135 µs). Fuera del lazo, en un banco de 2.000 llamadas, tarda 5 µs. El resto de los 9,9 ms es el viaje por WiFi y las esperas entre hilos.
- **En qué se va un paso** (medias de todos los pasos): mover, 322 ms en `REMOTO` y 350 ms en `A_BORDO` (depende de la mezcla de acciones); frenar y asentar, 250 ms; medir sonar y pose, 190 ms; decidir, 16,5 y 0,8 ms; el resto (telemetría y controles), 4 ms.
- **El recálculo en la PC coincide con el robot** en los 7 tramos, con logits a 1,9e-6 o menos. Las acciones de cada par son iguales hasta el paso 4 a 8, y después se separan por las lecturas del sonar y por el inicio, que no es idéntico. La red da lo mismo con la misma entrada.

### El tramo 2 del par 3 (`A_BORDO`)

- **Qué pasó.** En los pasos 57 a 62 la política pidió giros a la izquierda de 16° a 39°, y la cámara midió de 0° a 10° (12° en total), con el sonar fijo en 0,81 m y sin paragolpes. Con 6 pasos seguidos de «giro bloqueado», la PC paró al robot: atascado, a 56 cm del objetivo. El operador vio que no estaba trabado contra nada.
- **Cómo se siguió.** El firmware no puede retomar un episodio. El servidor tiene ahora `continuar EPISODIO`: el robot arranca un episodio nuevo desde donde está, con los pasos que le faltaban hasta 150 (88), y el registro anota de qué episodio sigue y desde qué paso (`continua` en `meta.json`). El tramo nuevo empieza con la memoria del contrato vacía: las 12 distancias y la pose estimada salen de la primera medición. Se corrió con `bloqueos no`, que sigue anotando los pasos bloqueados pero no los cuenta para parar al robot; el paragolpes sí cuenta.
- **Resultado.** Al arrancar el tramo 2, el robot estaba 4° más girado que al pararse; algo lo movió en la pausa. El primer giro bajó el rumbo de −162° a −179°, y en 5 pasos llegó a 6,2 cm, sin contactos. Con las reglas de las series anteriores, este episodio cuenta como choque (atascado).
- **Foco.** Para agregar `continuar` hubo que reiniciar el servidor, y al reabrir la cámara la nitidez bajó de 153 a 32. Con ese foco no se detectaron los ID 6 y 7. Las cajas del tramo 1, dibujadas sobre un cuadro de ese momento, caían sobre las cajas: no se habían movido. Por eso el tramo 2 se corrió sin medir cajas, y el GIF de los dos tramos usa las del tramo 1 (`python pc/video.py <carpeta> --completo`).

### Lo que se vio

- **Decidir no es el cuello de botella.** Un paso dura unos 740 ms y casi todo es mover, frenar, asentar y medir. Llevar la red al ESP32 le saca al paso unos 15 ms en promedio (2 %).
- **Lo que sí cambia es la variación.** En `REMOTO`, el 23 % de las decisiones pasó de 20 ms y hubo picos de más de 100 ms; si una respuesta no llega en 2 s, el robot se pausa (pasó el 8/12, en la corrida 9). A bordo, la decisión tarda siempre lo mismo y no depende del WiFi.
- **El robot sigue necesitando a la PC,** pero solo para la pose de la cámara y el latido. Si el WiFi falla, sigue hasta 5 pasos sin pose y se pausa si pasa 1 s sin latido.
- **El par 3 falló en `REMOTO` igual que en las corridas del 8/12.** Las dos cajas casi pegadas (1 cm), en diagonal sobre la recta, forman una pared. En `REMOTO` el robot no la cruzó: pasó los 150 pasos del lado del inicio, alternando giros y avances cortos, primero frente a la caja azul y desde el paso 65 frente a la blanca. En `A_BORDO` la rodeó por la punta de la caja blanca, del lado de la pared del fondo, y ahí lo paró la regla de atascado. Como las acciones de los dos modos se separan desde el paso 8, no se puede atribuir esa diferencia al modo.

## 10/12/2026: los 33 episodios del 8/12, repetidos en el simulador

Cada episodio real que cuenta se repitió en el simulador del entrenamiento, con el mismo escenario. Sirve para comparar uno a uno las llegadas y los recorridos.

```
python sim2real/reales/replica_simulador.py        # unos 10 s sin GIF, unos 3 min con los 33 GIF
```

Detalle por episodio: `2026-12-08_replica_simulador.csv`. GIF: `../../gifs_sim_vs_real/`, uno por episodio (`vacia_A1.gif`, `id5_1.gif`, `una_caja_01.gif`, `dos_cajas_04.gif`…). Los GIF salen de los registros de `pc/ensayos/2026-12-08/`, que git ignora: se arman solo en la PC de los ensayos. Con `--sin-gif`, el script corre con lo que está en el repositorio.

### Cómo se hizo

- **Escenario.** El simulador recibe, para cada episodio:
  - la arena real, de 1,58 × 1,26 m;
  - las cajas donde las midió la cámara (las de los CSV de cada serie);
  - la pose inicial medida por la cámara y el mismo objetivo.
- **Política.** E3/H1 s0, la misma del robot: el paquete `f82d285c` tiene exactamente sus pesos, y los mismos parámetros del entrenamiento.
- **Configuración.** La del entrenamiento, sin cambios. La observación se sigue normalizando con la arena de 1,6 × 1,2 m, igual que en el firmware; solo cambian las paredes.
- **Comprobación.** Antes de correr, el script repite la evaluación publicada de E3/H1 s0: los 600 episodios coinciden en resultado y en pasos.
- **Dos corridas por episodio.**
  - **Sin ruido** (aleatorización en 0): una sola trayectoria. Es la de los GIF.
  - **Con la aleatorización del entrenamiento, 100 veces.** Da la probabilidad de llegar en el simulador, con su intervalo de Wilson.
- **Reglas de fin.** Las del ensayo real.
  - Sin obstáculos y con una caja, el primer contacto termina el episodio como choque. El simulador corre con la regla de H1 y se corta en el primer contacto: hasta ese paso, las dos reglas dan la misma trayectoria.
  - Con dos cajas, la regla del entrenamiento con paragolpes: más de 5 pasos seguidos con contacto es choque.
  - En el simulador, contacto es que el círculo de 12 cm del robot toque algo durante un avance; los giros nunca chocan.
- **Las probabilidades de la tabla.** Con la probabilidad de cada episodio en el simulador, se calcula cuán probable es obtener las llegadas reales o menos (P(sim ≤ real)), o las reales o más (P(sim ≥ real)). Un valor chico en una de las dos dice que el robot real anduvo peor o mejor de lo que el simulador espera.

### GIF

Cada GIF pone lado a lado el simulador sin ruido (azul) y el robot real (naranja), paso a paso. El recorrido real son las poses de la cámara antes de cada decisión. En violeta, la lectura del sonar en ese paso; el robot se pone rojo en los pasos con contacto (en el real: paragolpes o paso bloqueado). Arriba, la probabilidad de llegar del simulador con ruido. Son dibujos hechos con las poses, sin imágenes de la cámara.

En la corrida 5 de dos cajas, el registro real sigue hasta el paso 87, pero el episodio terminó por atascado en el 23 (la regla se agregó después de esa corrida): el GIF llega hasta el 23.

### Resultados por serie

| Serie | Real | Simulador sin ruido | Simulador con ruido: llegadas esperadas | P(sim ≤ real) | P(sim ≥ real) |
| --- | --- | --- | --- | --- | --- |
| Arena vacía (8) | 8 | 8 | 7,95 (99,4 %) | 1 | 0,95 |
| Objetivo marcado (5) | 5 | 5 | 4,98 (99,6 %) | 1 | 0,98 |
| Una caja (10) | 10 | 8 | 6,9 (69,0 %) | 1 | 0,018 |
| Dos cajas (10) | 7 | 7 | 8,5 (84,9 %) | 0,16 | 0,97 |
| Dos cajas, sin ningún contacto | 3 | 5 | 3,5 (35,1 %) | 0,51 | 0,78 |
| Total (33) | 30 | 28 | 28,3 (85,8 %) | 0,90 | 0,25 |

Con la regla de H1 en todas las series (un contacto suelto no termina), el simulador con ruido llega en el 95,8 % de los episodios de una caja, y sin ningún contacto en el 69,0 %.

### Una caja, episodio por episodio

El robot real llegó en las 10, sin ningún contacto.

| # | Real | Simulador sin ruido | Simulador con ruido: llega sin contacto | Con la regla de H1: llega |
| --- | --- | --- | --- | --- |
| 1 | Llegó, 19 pasos | Choque en el paso 16 | 56 % [46; 65] | 97 % |
| 2 | Llegó, 64 pasos | Llegó, 27 pasos | 48 % [38; 58] | 96 % |
| 3 | Llegó, 34 pasos | Llegó, 31 pasos | 62 % [52; 71] | 97 % |
| 4 | Llegó, 48 pasos | Llegó, 35 pasos | 48 % [38; 58] | 85 % |
| 5 | Llegó, 14 pasos | Llegó, 19 pasos | 89 % [81; 94] | 98 % |
| 6 | Llegó, 21 pasos | Llegó, 18 pasos | 98 % [93; 99] | 99 % |
| 7 | Llegó, 11 pasos | Llegó, 13 pasos | 69 % [59; 77] | 100 % |
| 8 | Llegó, 14 pasos | Llegó, 22 pasos | 78 % [69; 85] | 95 % |
| 9 | Llegó, 32 pasos | Choque en el paso 31 | 56 % [46; 65] | 91 % |
| 10 | Llegó, 21 pasos | Llegó, 18 pasos | 86 % [78; 91] | 100 % |

### Dos cajas, episodio por episodio

| # | Real | Simulador sin ruido | Simulador con ruido: llega | Sin ningún contacto | Choque | Tiempo agotado |
| --- | --- | --- | --- | --- | --- | --- |
| 4 | Éxito limpio, 52 pasos | Tiempo agotado | 93 % [86; 97] | 30 % | 0 % | 6 % |
| 5 | **Choque, atascado en el paso 23** | Llegó, 56 pasos, con contactos | 72 % [63; 80] | 15 % | 0 % | 26 % |
| 6 | Éxito limpio, 25 pasos | Llegó, 29 pasos | 83 % [74; 89] | 39 % | 0 % | 17 % |
| 7 | Éxito con contacto, 18 pasos | Llegó, 37 pasos | 100 % [96; 100] | 58 % | 0 % | 0 % |
| 8 | **Choque, atascado en el paso 34** | Llegó, 49 pasos, con contactos | 48 % [38; 58] | 7 % | 0 % | 51 % |
| 9 | **Choque, atascado en el paso 137** | Tiempo agotado | 67 % [57; 75] | 12 % | 0 % | 33 % |
| 10 | Éxito con contactos, 81 pasos | Llegó, 65 pasos | 90 % [83; 94] | 42 % | 0 % | 10 % |
| 11 | Éxito limpio, 25 pasos | Llegó, 19 pasos | 99 % [95; 100] | 94 % | 0 % | 0 % |
| 12 | Éxito con contactos, 53 pasos | Tiempo agotado, con contactos | 97 % [92; 99] | 12 % | 0 % | 2 % |
| 13 | Éxito con roces, 27 pasos | Llegó, 56 pasos | 100 % [96; 100] | 42 % | 0 % | 0 % |

Lo que falta para 100 % en cada fila son declaraciones de llegada lejos del objetivo (2 % o menos).

### Lo que se vio

- **Sin obstáculos, el simulador y el robot coinciden.** Llegan los dos en los 13 episodios. Los pasos son parecidos, salvo el A4: el robot real llegó en 5, y el simulador sin ruido se pasó del objetivo y tardó 28 (con ruido, la mediana es 10).
- **Con dos cajas, la diferencia con la simulación era sobre todo de disposición.** En estas 10 disposiciones el simulador espera 8,5 llegadas y 3,5 sin contacto, no el 99,5 % y el 78,5 % de la disposición B. Las 7 llegadas reales y las 3 sin contacto están dentro de lo esperable (P = 0,16 y 0,51).
- **El simulador ordena bien las dificultades.** Las 3 fallas reales (5, 8 y 9) son los 3 episodios con menos probabilidad de llegar en el simulador: 72, 48 y 67 %. Las 7 llegadas reales tienen 83 % o más.
- **Pero falla de otra manera.** Con dos cajas, el simulador nunca choca: sus fallas son tiempo agotado, con giros alternados frente a las cajas. El robot real, en las mismas disposiciones, quedó trabado de costado contra una caja. Es lo que dicen las diferencias ya anotadas: en el simulador el chasis es un círculo y los giros no chocan.
- **Con una caja pasa al revés: el simulador toca más la caja.** Con la regla de esa serie, el simulador llega en el 69 %, y el robot real llegó en las 10 sin tocarla. Con lo que espera el simulador, 10 de 10 sin contacto tiene una probabilidad de 0,018. Con la regla de H1 el simulador llega en el 95,8 %: toca la caja y sigue.
  - **El sonar explica una parte chica.** Con el sonar del simulador a 11 cm del eje, como en el robot real, la llegada sin contacto pasa del 69 al 75 % con una caja, y del 35 al 36 % con dos cajas.
  - **El resto no está explicado.** El contacto simulado es el de un círculo de 12 cm de radio. Falta comparar esa forma con el contorno real del robot.

### Límites

- La trayectoria sin ruido es una sola muestra. La probabilidad de cada episodio sale de las 100 corridas con ruido.
- La pose inicial y las cajas son las que midió la cámara, con 1 a 2 cm de error. En la serie de una caja, la altura cargada de la caja corre su posición unos 8 mm.
- El contacto no se mide igual. En el robot real, de las tres primeras series, cuenta el paragolpes o un avance corto medido por la cámara; con dos cajas, también un giro bloqueado y los roces anotados por quien opera. En el simulador cuenta cualquier toque del círculo durante un avance.
- Las 3 corridas previas y las 2 extra de dos cajas no entran, como en las cifras de la serie.
