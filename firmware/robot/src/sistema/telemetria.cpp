#include "telemetria.h"

#include "red.h"

namespace {
proto::Telemetria *anillo = nullptr;
size_t cabeza = 0, cantidad = 0;
SemaphoreHandle_t mutex = nullptr;  // un mutex y no una sección crítica: copiar el anillo lleva unos ms
}  // namespace

void telemetriaInit() {
  anillo = (proto::Telemetria *)ps_malloc(sizeof(proto::Telemetria) * TELEMETRIA_N);
  mutex = xSemaphoreCreateMutex();
}

void telemetriaRegistrar(proto::Telemetria &t) {
  redEnviar(proto::TELEMETRIA, &t, sizeof(t));  // completa la cabecera
  if (!anillo) return;
  xSemaphoreTake(mutex, portMAX_DELAY);
  anillo[cabeza] = t;
  cabeza = (cabeza + 1) % TELEMETRIA_N;
  if (cantidad < TELEMETRIA_N) cantidad++;
  xSemaphoreGive(mutex);
}

size_t telemetriaCantidad() { return cantidad; }

size_t telemetriaCopiar(proto::Telemetria *destino, size_t max) {
  if (!anillo) return 0;
  xSemaphoreTake(mutex, portMAX_DELAY);
  const size_t n = cantidad < max ? cantidad : max;
  const size_t inicio = (cabeza + TELEMETRIA_N - n) % TELEMETRIA_N;
  for (size_t i = 0; i < n; i++) destino[i] = anillo[(inicio + i) % TELEMETRIA_N];
  xSemaphoreGive(mutex);
  return n;
}
