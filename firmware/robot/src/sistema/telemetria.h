// Registro por paso (plan, 13.8 y apéndice C). Cada registro se manda a la PC por UDP y queda en una cola
// circular en la PSRAM, que se lee con GET /log (los últimos pasos, en binario, como proto::Telemetria).
#pragma once
#include <Arduino.h>

#include "protocolo.h"

constexpr size_t TELEMETRIA_N = 300;

void telemetriaInit();
void telemetriaRegistrar(proto::Telemetria &t);  // completa la cabecera, la guarda y la manda
// Copia los registros guardados, del más viejo al más nuevo. Devuelve cuántos copió.
size_t telemetriaCopiar(proto::Telemetria *destino, size_t max);
size_t telemetriaCantidad();
