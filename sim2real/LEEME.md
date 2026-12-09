# Evaluación en simulación sobre las disposiciones de los ensayos reales

7/12/2026.

Script: `tools/evaluar_disposiciones.py`. Toma las políticas ya entrenadas de la corrida `FULL_c9d1c8d2` y las evalúa, en el mismo simulador del entrenamiento, sobre las tres disposiciones de la sección 12.5 del plan. No entrena nada y no escribe en `runs/`.

```
python tools/evaluar_disposiciones.py            # unos 60 s en CPU
```

## Cómo se hizo

- **Reproducción.** Antes de evaluar, el script vuelve a correr dos agentes publicados (`E1/avanzada` s0 y `E3/H1` s0) sobre el banco de evaluación. Los 600 episodios de cada uno coinciden con `eval_episodios.csv`, en resultado y en pasos. El código actual de la notebook es el mismo que entrenó.
- **Pares.** Cada disposición tiene 10 pares de inicio y objetivo, con las reglas del banco de mapas:
  - el inicio está a 17 cm o más de todo;
  - el objetivo está a 30 cm o más de todo;
  - hay 40 cm o más entre los dos;
  - existe un camino libre.

  Están en `pares.csv`, en metros. Las posiciones van redondeadas a 5 cm y los rumbos a 15°.
- **Repeticiones.** Cada par se corre 100 veces, con ruido y aleatorización distintos. Son 1.000 episodios por disposición y semilla. Todas las políticas ven el mismo ruido.
- **Condiciones.**
  - `estandar`: los rangos de aleatorización del entrenamiento.
  - `aleat_x2`: los rangos al doble. Representa un robot que se aparta del modelo más de lo previsto, mientras no haya identificación del sistema.
- **Arena.** 1,6 × 1,2 m con cuatro paredes, como en el entrenamiento. El origen (0, 0) es una esquina, y el eje x va por el lado de 1,6 m. Al armarla hay que fijar qué esquina real es el origen.

## Disposiciones

- **A.** Arena vacía.
- **B.** Tres cajas:
  - una de 30 × 20 cm pegada a las dos paredes en la esquina (0, 0);
  - una de 20 × 20 cm con centro en (1,10; 0,45) m;
  - otra de 20 × 20 cm con centro en (0,55; 0,80) m.

  Todos los pasos abiertos miden 27 cm o más (el robot mide 24 cm). En 6 de los 10 pares, una caja queda a menos de 15 cm de la recta entre inicio y objetivo.

  Con tres cajas en el centro, no quedan lugares para objetivos a 30 cm de todo sin dejar pasos más angostos que el robot. Un primer intento con un paso de unos 20 cm dio 0 % para todas las políticas, incluida la heurística: era una trampa, no una prueba.
- **C.** Pared de lado a lado en x = 0,80 m, con un hueco de 45 cm centrado en y = 0,60 m. No hay otros obstáculos. Cinco pares cruzan de izquierda a derecha y cinco al revés.

Figura: `disposiciones_FULL_c9d1c8d2/disposiciones.png`.

## Resultados (éxito %, con su intervalo de Wilson al 95 %)

| Política | Condición | A | B | C | Promedio A, B, C |
| --- | --- | --- | --- | --- | --- |
| `E1/avanzada` s0 (exportada, sin paragolpes) | estándar | 99,9 | 73,6 [70,8; 76,2] | 54,6 [51,5; 57,7] | 76 |
| | rangos al doble | 93,4 | 55,0 | 46,9 | 65 |
| `E3/H1` (paragolpes), 3 semillas: llega | estándar | 99,5 | 99,5 | 99,3 | 99 |
| `E3/H1`: llega sin ningún contacto | estándar | 99,3 | 78,5 | 70,8 | 83 |
| `E3/H1`: llega | rangos al doble | 94,1 | 94,9 | 93,9 | 94 |
| `E3/H1`: llega sin ningún contacto | rangos al doble | 92,8 | 53,7 | 54,0 | 67 |
| Heurística + máscara avanzada | estándar | 99,3 | 29,2 | 21,2 | 50 |

Los fallos de `E1/avanzada` son casi todos choques: 26 % en B y 44 % en C.

Hay pares difíciles:
- en B, el par 4 llega 16 % de las veces;
- en C, el par 5 llega 27 % de las veces.

Detalle por par en `resumen.json`; un episodio por fila en `episodios.csv`.

## Límites

- La configuración es `v0-borrador`. Los avances, los giros, el radio del robot y la posición del sonar son supuestos, no mediciones. La condición `aleat_x2` da una idea de cuánto se pierde si el robot real se aparta del modelo.
- El paragolpes simulado detecta los contactos de costado y de frente, salvo una zona muerta frontal de 0 a 20°. Ante un contacto, el robot simulado se frena. Falta comprobar que los dos finales de carrera del robot real detecten lo mismo. El 8/12, en la serie de dos cajas, no detectaron roces de costado (`reales/LEEME.md`).
- Las cajas reales tienen que ser lo bastante pesadas para que el robot no las empuje.
