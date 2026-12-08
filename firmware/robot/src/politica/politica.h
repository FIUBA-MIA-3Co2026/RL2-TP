// La política como módulo intercambiable (plan, sección 13.5). Recibe los 36 valores y la máscara y devuelve
// 5 logits. La acción la elige siempre contrato::elegir, así que ningún motor puede elegir una acción prohibida.
#pragma once
#include <stdint.h>

#include "contrato.h"

constexpr int CONTRATO = contrato::CONTRATO, OBS_N = contrato::OBS_N, ACC_N = contrato::ACC_N;

struct Decision {
  bool ok = false;
  float logits[ACC_N] = {0, 0, 0, 0, 0};
  uint32_t t_us = 0;
};

class Politica {
 public:
  virtual ~Politica() = default;
  virtual const char *motor() const = 0;  // "mlp", "remota", "fija"
  virtual bool lista() const = 0;
  virtual Decision decidir(const float obs[OBS_N], uint8_t mascara) = 0;
};

// fija: elige siempre la primera acción permitida. Sirve para probar el lazo sin ninguna red.
class PoliticaFija : public Politica {
 public:
  const char *motor() const override { return "fija"; }
  bool lista() const override { return true; }
  Decision decidir(const float obs[OBS_N], uint8_t mascara) override;
};

// mlp: capas densas, con el tamaño y la activación de cada una leídos del paquete. Los pesos quedan donde
// los dejó el paquete (en la PSRAM); esta clase no los copia.
class PoliticaMLP : public Politica {
 public:
  static constexpr int MAX_CAPAS = 8, MAX_ANCHO = 512;
  enum Act : uint8_t { LINEAL = 0, TANH = 1, RELU = 2 };
  struct Capa {
    uint16_t nIn = 0, nOut = 0;
    uint8_t act = LINEAL;
    const float *W = nullptr;  // nOut x nIn, por filas
    const float *b = nullptr;
  };
  // Valida las dimensiones (cadena de capas, 36 de entrada, 5 de salida). Devuelve false con el motivo.
  bool configurar(const Capa *capas, int nCapas, char *error, int nError);
  void vaciar() { nCapas_ = 0; }
  const char *motor() const override { return "mlp"; }
  bool lista() const override { return nCapas_ > 0; }
  Decision decidir(const float obs[OBS_N], uint8_t mascara) override;
  // La cuenta sola, para la autoprueba.
  void logits(const float *x, float *salida);

 private:
  Capa capas_[MAX_CAPAS];
  int nCapas_ = 0;
  float a_[MAX_ANCHO], b_[MAX_ANCHO];
};
