#include "autoprueba.h"

namespace {
constexpr float TOL_LOGITS = 1e-4f, TOL_VALORES = 2e-5f;

float difMax(const float *a, const float *b, int n) {
  float m = 0;
  for (int i = 0; i < n; i++) {
    const float d = fabsf(a[i] - b[i]);
    if (d > m || d != d) m = d != d ? INFINITY : d;
  }
  return m;
}
}  // namespace

ResultadoAutoprueba correrAutoprueba(const Paquete &paq, PoliticaMLP &mlp) {
  ResultadoAutoprueba r;
  if (!paq.datos) return r;
  r.corrida = true;
  const uint32_t t0 = millis();
  char err[100];
  if (!mlp.configurar(paq.capas, paq.nCapas, err, sizeof(err))) {
    snprintf(r.detalle, sizeof(r.detalle), "%s", err);
    return r;
  }
  const uint8_t *d = paq.dorados;
  const size_t n = paq.doradosLargo;
  if (n < 8) {
    snprintf(r.detalle, sizeof(r.detalle), "sin vectores dorados");
    return r;
  }
  uint32_t nEp, nPasos;
  memcpy(&nEp, d, 4);
  memcpy(&nPasos, d + 4, 4);
  size_t off = 8;
  const contrato::Params &P = paq.params;
  for (uint32_t ep = 0; ep < nEp; ep++) {
    if (off + 12 > n) {
      snprintf(r.detalle, sizeof(r.detalle), "dorados cortados en el episodio %u", (unsigned)ep);
      return r;
    }
    float obj[2];
    uint32_t pasos;
    memcpy(obj, d + off, 8);
    memcpy(&pasos, d + off + 8, 4);
    off += 12;
    contrato::Estado e;
    for (uint32_t t = 0; t < pasos; t++) {
      if (off + sizeof(PasoDorado) > n) {
        snprintf(r.detalle, sizeof(r.detalle), "dorados cortados en el episodio %u", (unsigned)ep);
        return r;
      }
      PasoDorado x;
      memcpy(&x, d + off, sizeof(x));
      off += sizeof(x);
      const bool hayPose = x.flags & 1;
      if (t == 0) {
        contrato::iniciar(P, e, x.sonar, x.pose, obj);
      } else {
        contrato::paso(P, e, x.accionIn, x.sonar, hayPose ? x.pose : nullptr, x.flags & 2, x.flags & 4);
      }
      float obs[OBS_N], logits[ACC_N];
      const uint8_t m = contrato::observar(P, e, obs);
      mlp.logits(obs, logits);
      const int a = contrato::elegir(logits, m);
      bool edadesOk = e.edadPose == x.edadPose;
      for (int j = 0; j < 12; j++) edadesOk = edadesOk && e.mEdad[j] == x.memEdad[j];
      const float dl = difMax(logits, x.logits, ACC_N), dob = difMax(obs, x.obs, OBS_N);
      const float dp = difMax(e.est, x.poseEst, 3), dm = difMax(e.mDist, x.memDist, 12);
      r.difLogits = fmaxf(r.difLogits, dl);
      r.difObs = fmaxf(r.difObs, dob);
      r.difPose = fmaxf(r.difPose, dp);
      r.difMem = fmaxf(r.difMem, dm);
      const char *falla = nullptr;
      if (!edadesOk) falla = "edades";
      else if (m != x.mascara) falla = "mascara";
      else if (a != x.accion) falla = "accion";
      else if (!(dl <= TOL_LOGITS)) falla = "logits";
      else if (!(dob <= TOL_VALORES)) falla = "observacion";
      else if (!(dp <= TOL_VALORES) || !(dm <= TOL_VALORES)) falla = "pose o memoria";
      if (falla) {
        snprintf(r.detalle, sizeof(r.detalle), "FALLA en %s: episodio %u, paso %u (mascara %02x/%02x, accion %d/%d, logits %.1e, obs %.1e)",
                 falla, (unsigned)ep, (unsigned)t, m, x.mascara, a, x.accion, dl, dob);
        r.ms = millis() - t0;
        return r;
      }
      r.pasos++;
    }
    r.episodios++;
  }
  r.ms = millis() - t0;
  if (r.pasos != nPasos) {
    snprintf(r.detalle, sizeof(r.detalle), "se leyeron %u pasos y el paquete dice %u", (unsigned)r.pasos, (unsigned)nPasos);
    return r;
  }
  r.ok = true;
  snprintf(r.detalle, sizeof(r.detalle), "ok: %u pasos en %u episodios; dif. max. logits %.1e, obs %.1e (%u ms)",
           (unsigned)r.pasos, (unsigned)r.episodios, r.difLogits, r.difObs, (unsigned)r.ms);
  return r;
}
