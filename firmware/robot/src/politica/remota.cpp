#include "remota.h"

#include <Arduino.h>

#include "config.h"
#include "motores.h"
#include "red.h"

bool PoliticaRemota::lista() const { return redHayPc(); }

Decision PoliticaRemota::decidir(const float obs[OBS_N], uint8_t mascara) {
  Decision d;
  const uint32_t t0 = millis();
  uint32_t ultEnvio = 0;
  bool primero = true;
  proto::Decision r;
  // Reenvía cada 300 ms hasta el plazo: un paquete UDP perdido no tiene que detener al robot.
  while (millis() - t0 < cfg.remota_espera_ms && !motoresAbortar) {
    if (primero || millis() - ultEnvio >= 300) {
      redPedirDecision(ep_, paso_, obs, mascara);
      ultEnvio = millis();
      primero = false;
    }
    if (redTomarDecision(ep_, paso_, r)) {
      memcpy(d.logits, r.logits, sizeof(d.logits));
      d.ok = true;
      break;
    }
    delay(1);
  }
  if (!d.ok) redCancelarDecision();
  d.t_us = (millis() - t0) * 1000;
  return d;
}
