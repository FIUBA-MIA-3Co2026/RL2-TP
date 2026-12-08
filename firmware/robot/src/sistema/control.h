// Máquina de estados del robot y el paso de decisión (plan, 13.1 y 13.7). Corre en el núcleo 1.
//
// Un paso: ejecutar la primitiva, frenar, esperar el asentado, medir (sonar y, en paralelo, el pedido de pose),
// actualizar el estimador y la memoria, armar la observación y la máscara, decidir y registrar.
#pragma once
#include <Arduino.h>

void controlInit();
void controlLoop();   // desde loop()

// Para la consola: comandos que se resuelven en la tarea de control.
void consolaRevisar();
