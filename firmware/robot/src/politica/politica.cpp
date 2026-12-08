#include "politica.h"

#include <math.h>
#include <stdio.h>

Decision PoliticaFija::decidir(const float *, uint8_t mascara) {
  Decision d;
  for (int a = 0; a < ACC_N; a++) d.logits[a] = -(float)a;  // la primera permitida queda con el logit más alto
  d.ok = mascara != 0;
  return d;
}

bool PoliticaMLP::configurar(const Capa *capas, int nCapas, char *error, int nError) {
  nCapas_ = 0;
  if (nCapas < 1 || nCapas > MAX_CAPAS) {
    snprintf(error, nError, "mlp: %d capas (1 a %d)", nCapas, MAX_CAPAS);
    return false;
  }
  if (capas[0].nIn != OBS_N || capas[nCapas - 1].nOut != ACC_N) {
    snprintf(error, nError, "mlp: entrada %d y salida %d (tienen que ser %d y %d)", capas[0].nIn,
             capas[nCapas - 1].nOut, OBS_N, ACC_N);
    return false;
  }
  for (int i = 0; i < nCapas; i++) {
    const Capa &c = capas[i];
    if (c.nOut > MAX_ANCHO || c.nIn > MAX_ANCHO || c.act > RELU || !c.W || !c.b ||
        (i > 0 && c.nIn != capas[i - 1].nOut)) {
      snprintf(error, nError, "mlp: la capa %d no cierra (%d -> %d, activacion %d)", i, c.nIn, c.nOut, c.act);
      return false;
    }
    capas_[i] = c;
  }
  nCapas_ = nCapas;
  return true;
}

void PoliticaMLP::logits(const float *x, float *salida) {
  const float *ent = x;
  for (int i = 0; i < nCapas_; i++) {
    const Capa &c = capas_[i];
    float *sal = (i == nCapas_ - 1) ? salida : ((i % 2 == 0) ? a_ : b_);
    for (int o = 0; o < c.nOut; o++) {
      const float *w = c.W + (size_t)o * c.nIn;
      float s = c.b[o];
      for (int j = 0; j < c.nIn; j++) s += w[j] * ent[j];
      sal[o] = c.act == TANH ? tanhf(s) : (c.act == RELU ? (s > 0.0f ? s : 0.0f) : s);
    }
    ent = sal;
  }
}

Decision PoliticaMLP::decidir(const float obs[OBS_N], uint8_t) {
  Decision d;
  if (!lista()) return d;
  logits(obs, d.logits);
  d.ok = true;
  return d;
}
