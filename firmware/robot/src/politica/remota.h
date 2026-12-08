// remota (plan, 12.3): manda los 36 valores y la máscara a la PC y espera los logits. La acción la elige igual
// el robot con contrato::elegir. Si la PC no contesta en remota.espera_ms (2 s), devuelve ok = false y el
// control deja al robot en pausa.
#pragma once
#include "politica.h"

class PoliticaRemota : public Politica {
 public:
  void contexto(uint32_t episodio, uint32_t paso) {
    ep_ = episodio;
    paso_ = paso;
  }
  const char *motor() const override { return "remota"; }
  bool lista() const override;
  Decision decidir(const float obs[OBS_N], uint8_t mascara) override;

 private:
  uint32_t ep_ = 0, paso_ = 0;
};
