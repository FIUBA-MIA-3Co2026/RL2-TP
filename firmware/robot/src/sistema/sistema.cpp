#include "sistema.h"

#include "version_gen.h"

Sistema sis;

namespace {
QueueHandle_t cola = nullptr;
portMUX_TYPE muxEstado = portMUX_INITIALIZER_UNLOCKED;
}  // namespace

bool cambiarEstado(uint8_t desde, uint8_t hacia) {
  bool ok = false;
  portENTER_CRITICAL(&muxEstado);
  if (sis.estado == desde) {
    sis.estado = hacia;
    ok = true;
  }
  portEXIT_CRITICAL(&muxEstado);
  return ok;
}

void sistemaInit() { cola = xQueueCreate(8, sizeof(ComandoInterno)); }

bool encolarComando(const proto::Comando &c, uint8_t origen) {
  ComandoInterno ci{c, origen};
  return cola && xQueueSend(cola, &ci, 0) == pdTRUE;
}

bool sacarComando(ComandoInterno &ci, uint32_t esperaMs) {
  return cola && xQueueReceive(cola, &ci, pdMS_TO_TICKS(esperaMs)) == pdTRUE;
}

String versionFirmware() { return String(FW_VERSION) + " " + FW_FECHA; }

const char *nombreEstado(uint8_t e) {
  static const char *const N[] = {"ARRANQUE", "REPOSO", "MANUAL", "SYSID", "EPISODIO", "PAUSA", "ACTUALIZANDO", "FALLA"};
  return e < 8 ? N[e] : "?";
}

const char *nombreModo(uint8_t m) {
  static const char *const N[] = {"-", "A_BORDO", "REMOTO", "FIJA", "MANUAL", "SYSID"};
  return m < 6 ? N[m] : "?";
}

const char *nombreMotivo(uint8_t m) {
  static const char *const N[] = {"-",           "llegada",      "contacto",   "tiempo",         "parada",
                                  "sin pose inicial", "sin pose", "sin latido", "sin PC",         "sonar",
                                  "pack bajo",   "failsafe",     "paragolpe",  "sin politica",   "error"};
  return m < 15 ? N[m] : "?";
}
