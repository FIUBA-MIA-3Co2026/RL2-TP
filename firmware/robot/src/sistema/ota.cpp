#include "ota.h"

#include <esp_ota_ops.h>

#include "almacen.h"
#include "red.h"
#include "sistema.h"

// Arduino-ESP32 confirma solo una imagen a prueba si esta función no existe o devuelve false. La
// confirmación la hace otaRevisar() cuando se cumplen las condiciones del plan.
extern "C" bool verifyRollbackLater() { return true; }

namespace {
constexpr uint32_t PLAZO_MS = 60000;
bool aPrueba = false;
bool confirmadaAhora = false;
uint32_t tInicio = 0;
}  // namespace

void otaInit() {
  tInicio = millis();
  const esp_partition_t *corriendo = esp_ota_get_running_partition();
  esp_ota_img_states_t st;
  if (corriendo && esp_ota_get_state_partition(corriendo, &st) == ESP_OK) aPrueba = st == ESP_OTA_IMG_PENDING_VERIFY;
}

bool otaAPrueba() { return aPrueba; }
bool otaConfirmada() { return !aPrueba; }

void otaRevisar() {
  if (!aPrueba) return;
  const bool autopruebaOk = !apActiva.corrida || apActiva.ok;
  if (sis.hwOk && autopruebaOk && pcContactada) {
    if (esp_ota_mark_app_valid_cancel_rollback() == ESP_OK) {
      aPrueba = false;
      confirmadaAhora = true;
      Serial.println("ota: firmware confirmado");
    }
    return;
  }
  if (millis() - tInicio > PLAZO_MS) {
    Serial.printf("ota: sin confirmar a los 60 s (hardware %d, autoprueba %d, PC %d): vuelvo a la version anterior\n",
                  sis.hwOk, autopruebaOk, (int)pcContactada);
    delay(100);
    esp_ota_mark_app_invalid_rollback_and_reboot();
  }
}

String otaJson() {
  const esp_partition_t *p = esp_ota_get_running_partition();
  return String("{\"a_prueba\":") + (aPrueba ? "true" : "false") + ",\"confirmada\":" + (!aPrueba ? "true" : "false") +
         ",\"confirmada_en_este_arranque\":" + (confirmadaAhora ? "true" : "false") + ",\"particion\":\"" +
         (p ? p->label : "?") + "\"}";
}
