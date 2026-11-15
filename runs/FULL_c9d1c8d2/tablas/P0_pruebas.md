**Pruebas ejecutadas en esta corrida**

| Sección | Prueba | Resultado | Detalle |
| --- | --- | --- | --- |
| 4 | Sonar frente a una pared a 0,5 m lee 0,5 m | pasa | lee 0.5000 |
| 4 | Sonar a 60° de incidencia no lee | pasa |  |
| 4 | Sonar dentro del alcance mínimo no lee | pasa |  |
| 4 | Referencia y lote dan la misma trayectoria y las mismas lecturas (H0) | pasa | 1920 pasos comparados, diferencia máxima 1.2e-15 |
| 4 | Referencia y lote dan la misma trayectoria y las mismas lecturas (H1) | pasa | 1920 pasos comparados, diferencia máxima 1.2e-15 |
| 4 | Referencia y lote dan la misma trayectoria y las mismas lecturas (HS) | pasa | 1920 pasos comparados, diferencia máxima 1.7e-15 |
| 4 | Después de 100 giros el error de rumbo queda acotado por el de un solo giro | pasa | primer giro 14.1°, giro 100 7.3°, cota 14.4° |
| 4 | Misma semilla y mismas acciones dan la misma trayectoria (CPU) | pasa |  |
| 4 | El robot nunca queda dentro de un obstáculo | pasa | holgura mínima 0.02 mm |
| 6 | Referencia y lote dan la misma observación y las mismas máscaras (H0) | pasa | 2102 pasos comparados, diferencia máxima 1.3e-15 |
| 6 | Referencia y lote dan la misma observación y las mismas máscaras (H1) | pasa | 2400 pasos comparados, diferencia máxima 1.3e-15 |
| 6 | Referencia y lote dan la misma observación y las mismas máscaras (HS) | pasa | 1063 pasos comparados, diferencia máxima 1.6e-15 |
| 6 | La máscara nunca queda vacía en 100,000 estados al azar (5 variantes) | pasa |  |
| 6 | La máscara avanzada en lote coincide con la escalar en 20.000 estados | pasa |  |
| 6 | Con ruido cero, la distancia y el ángulo estimados coinciden con los verdaderos | pasa | 794 pasos sin pose incluidos, diferencia máxima 8.9e-16 |
| 6 | Después de una vuelta de giros, cada lectura está en el sector donde se tomó | pasa |  |
| 6 | Invariantes en H0: observación en [−1, 1], máscara nunca vacía, ninguna acción prohibida, robot fuera de los obstáculos | pasa | 102,400 pasos, 1,844 episodios, |obs| máx 1.000 |
| 6 | Invariantes en H1: observación en [−1, 1], máscara nunca vacía, ninguna acción prohibida, robot fuera de los obstáculos | pasa | 102,400 pasos, 988 episodios, |obs| máx 1.000 |
| 6 | Invariantes en HS: observación en [−1, 1], máscara nunca vacía, ninguna acción prohibida, robot fuera de los obstáculos | pasa | 102,400 pasos, 4,421 episodios, |obs| máx 1.000 |
| 6 | SB3: MaskablePPO nunca ejecuta una acción prohibida | pasa | 15,360 pasos |
| 6 | SB3: el valor de cada episodio truncado se calcula con la observación terminal | pasa | 1920 evaluaciones del estado final |
| 6 | SB3: el agente resuelve el entorno mínimo | pasa | retorno 8.00 de 8 |
| 6 | Los episodios truncados llevan la observación terminal y la marca de truncado | pasa | 58 truncados |
| 6 | El registro por episodio del entorno coincide con un conteo independiente | pasa | 409 episodios, suma de retornos 5398.34 y 5398.34 |
| 7 | Hash del banco de entrenamiento | pasa | coincide con la configuración |
| 7 | Hash del banco de validacion | pasa | coincide con la configuración |
| 7 | Hash del banco de evaluacion | pasa | coincide con la configuración |
| 8 | La heurística resuelve los niveles sin obstáculos (tipos 0 y 1) | pasa | éxito 100.0 % en 200 mapas; mínimo 90 % |
| 14 | Paridad de logits entre numpy float32 y SB3 en los vectores dorados | pasa | 1015 pasos, diferencia máxima 2.9e-06 (tolerancia 1e-4) |
| 14 | La acción de los vectores dorados es la que eligió SB3 y la que se ejecutó en la evaluación | pasa | 977 acciones ejecutadas |
