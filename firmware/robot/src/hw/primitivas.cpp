#include "primitivas.h"

#include "config.h"
#include "protocolo.h"

const char *const NOMBRE_ACCION[5] = {"AV", "AL", "GI", "GD", "RE"};

uint32_t msDeGiro(uint8_t accion, float grados) {
  const float k = accion == P_GI ? cfg.gi_ms_por_grado : cfg.gd_ms_por_grado;
  float ms = cfg.giro_ms_0 + k * fabsf(grados);
  if (ms < (float)cfg.giro_ms_min) ms = cfg.giro_ms_min;
  if (ms > (float)cfg.giro_ms_max) ms = cfg.giro_ms_max;
  return (uint32_t)lroundf(ms);
}

ResultadoPrimitiva ejecutarPrimitiva(uint8_t accion, float giroRad, float pwm, uint32_t ms) {
  ResultadoPrimitiva r;
  r.accion = accion;
  float vi = 0, vd = 0;
  bool cortar = false;  // un paragolpe corta los avances: el simulador detiene al robot en el punto de contacto
  switch (accion) {
    case P_AV:
      vi = vd = pwm > 0 ? pwm : cfg.av_pwm;
      r.msPedido = ms ? ms : cfg.av_ms;
      cortar = true;
      break;
    case P_AL:
      vi = vd = pwm > 0 ? pwm : cfg.al_pwm;
      r.msPedido = ms ? ms : cfg.al_ms;
      cortar = true;
      break;
    case P_RE:
      vi = vd = -(pwm > 0 ? pwm : cfg.re_pwm);
      r.msPedido = ms ? ms : cfg.re_ms;
      break;
    case P_GI:
    case P_GD: {
      // GI gira a la izquierda (antihorario): rueda izquierda atrás y derecha adelante.
      const float p = pwm > 0 ? pwm : cfg.giro_pwm;
      const float s = accion == P_GI ? 1.0f : -1.0f;
      vi = -s * p;
      vd = s * p;
      const float grados = giroRad * 57.29577951308232f;
      r.giroMdeg = (int32_t)lroundf(grados * 1000.0f);
      r.msPedido = ms ? ms : msDeGiro(accion, grados);
      break;
    }
    default:
      r.mov.corte = proto::MOT_ERROR;
      return r;
  }
  r.mov = motoresMover(vi, vd, r.msPedido, cortar, cfg.freno_ms);
  return r;
}
