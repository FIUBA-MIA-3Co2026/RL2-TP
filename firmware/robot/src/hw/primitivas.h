// Las cinco primitivas (plan, sección 7.2): AV, AL, GI, GD y RE. Cada una es un movimiento completo que
// termina con el robot frenado. PWM y duraciones salen de la configuración del robot (identificación del
// sistema); el ciclo útil, de la tensión del pack medida en ese paso, con un techo de 6 V en los motores.
#pragma once
#include <Arduino.h>

#include "motores.h"

enum AccionPrim : uint8_t { P_AV = 0, P_AL = 1, P_GI = 2, P_GD = 3, P_RE = 4 };
extern const char *const NOMBRE_ACCION[5];

struct ResultadoPrimitiva {
  ResultadoMovimiento mov;
  uint8_t accion = 0;
  uint32_t msPedido = 0;
  int32_t giroMdeg = 0;  // ángulo pedido en un giro (milésimos de grado, con signo); 0 en un avance
};

// giroRad: en GI y GD, el ángulo a girar con signo (+ a la izquierda); se ignora en los avances.
// pwm y ms: 0 = los de la configuración (SYSID y MANUAL pueden pedir otros).
ResultadoPrimitiva ejecutarPrimitiva(uint8_t accion, float giroRad, float pwm = 0, uint32_t ms = 0);

// Duración de un giro de `grados` (valor absoluto) hacia el lado de la acción, según la recta medida en S3.
uint32_t msDeGiro(uint8_t accion, float grados);
