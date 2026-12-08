#include "contrato.h"

#include <initializer_list>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

namespace contrato {

namespace {

// --- lectura de los parámetros (clave=valor, una por línea) ---

// Busca "clave=" al principio de una línea y devuelve el puntero al valor (hasta el fin de línea).
const char *buscar(const char *t, size_t n, const char *clave, size_t &largo) {
  const size_t kl = strlen(clave);
  size_t i = 0;
  while (i < n) {
    size_t j = i;
    while (j < n && t[j] != '\n') j++;
    if (j - i > kl && memcmp(t + i, clave, kl) == 0 && t[i + kl] == '=') {
      largo = j - (i + kl + 1);
      return t + i + kl + 1;
    }
    i = j + 1;
  }
  return nullptr;
}

struct Lector {
  const char *t;
  size_t n;
  char *error;
  size_t nError;
  bool ok;
  Lector(const char *t_, size_t n_, char *e, size_t ne) : t(t_), n(n_), error(e), nError(ne), ok(true) {}

  void falla(const char *clave, const char *que) {
    if (ok) snprintf(error, nError, "parametro %s: %s", clave, que);
    ok = false;
  }
  // Una lista de cant números (cant = 1 para un escalar). Se leen en double, como los escribió Python, y se
  // pasan a float32: es la misma conversión que hace torch al comparar un tensor float32 con un escalar.
  void lista(const char *clave, float *dst, int cant) {
    size_t largo = 0;
    const char *v = buscar(t, n, clave, largo);
    if (!v) return falla(clave, "falta");
    char buf[640];
    if (largo >= sizeof(buf)) return falla(clave, "demasiado largo");
    memcpy(buf, v, largo);
    buf[largo] = '\0';
    char *p = buf;
    for (int i = 0; i < cant; i++) {
      char *fin = nullptr;
      const double x = strtod(p, &fin);
      if (fin == p) return falla(clave, "no es un numero");
      dst[i] = (float)x;
      p = fin;
      if (i < cant - 1) {
        if (*p != ',') return falla(clave, "faltan valores");
        p++;
      }
    }
    while (*p == ' ' || *p == '\r') p++;
    if (*p != '\0') return falla(clave, "sobran valores");
  }
  float num(const char *clave) {
    float x = 0;
    lista(clave, &x, 1);
    return x;
  }
  int entero(const char *clave) { return (int)lroundf(num(clave)); }
  bool texto(const char *clave, const char *esperado) {
    size_t largo = 0;
    const char *v = buscar(t, n, clave, largo);
    if (!v) {
      falla(clave, "falta");
      return false;
    }
    while (largo > 0 && (v[largo - 1] == '\r' || v[largo - 1] == ' ')) largo--;
    return largo == strlen(esperado) && memcmp(v, esperado, largo) == 0;
  }
};

void insertar(const Params &p, Estado &e, float s) {
  const int h = (int)rintf(e.est[2] / p.grilla);
  e.h = ((h % SECT) + SECT) % SECT;
  e.mDist[e.h] = s + p.sonarAlEje;
  e.mEdad[e.h] = 0;
  e.sFrente = s;
}

}  // namespace

bool parsearParams(const char *texto, size_t n, Params &p, char *error, size_t nError) {
  Lector L(texto, n, error, nError);
  p = Params();
  p.contrato = L.entero("contrato");
  if (L.ok && p.contrato != CONTRATO) L.falla("contrato", "version distinta de la del firmware");
  if (L.ok && L.entero("sectores") != SECT) L.falla("sectores", "tiene que ser 12");
  if (L.texto("nivel", "H1")) {
    p.usaParagolpes = true;
  } else if (L.ok && !L.texto("nivel", "H0")) {
    L.falla("nivel", "solo H0 o H1");
  }
  if (L.texto("mascara.variante", "avanzada")) {
    p.variante = V_AVANZADA;
  } else if (L.texto("mascara.variante", "simple")) {
    p.variante = V_SIMPLE;
  } else if (L.texto("mascara.variante", "ninguna")) {
    p.variante = V_NINGUNA;
  } else {
    L.falla("mascara.variante", "desconocida");
  }
  L.lista("ds", p.ds, ACC_N);
  p.grilla = L.num("grilla");
  p.diag = L.num("diag");
  p.alcance = L.num("alcance");
  p.alcMin = L.num("alc_min");
  p.alcMax = L.num("alc_max");
  p.sonarAlEje = L.num("sonar_al_eje");
  p.edadMax = L.entero("edad_max");
  p.edadObjMax = L.entero("edad_obj_max");
  p.dFreno = L.num("d_freno");
  p.dLargo = L.num("d_largo");
  p.thetaAlineado = L.num("theta_alineado");
  p.reMax = L.entero("re_max");
  L.lista("despeje.AV", p.despAv, SECT);
  L.lista("despeje.AL", p.despAl, SECT);
  L.lista("cosJ", p.cosJ, SECT);
  L.lista("sinJ", p.sinJ, SECT);
  p.dLlegada = L.num("d_llegada");
  p.dExito = L.num("d_exito");
  p.pasosMax = L.entero("pasos_max");
  p.contactoMax = L.entero("contacto_max");
  if (L.ok && (p.grilla <= 0 || p.diag <= 0 || p.alcance <= 0 || p.edadMax <= 0 || p.edadObjMax <= 0))
    L.falla("grilla/diag/alcance/edades", "tienen que ser positivos");
  return L.ok;
}

float envolver(float a) { return atan2f(sinf(a), cosf(a)); }

float lecturaASonar(const Params &p, float metros) {
  if (!isfinite(metros)) return p.alcMax;
  return fminf(fmaxf(metros, p.alcMin), p.alcMax);
}

float giroPedido(const Params &p, float psi, int accion) {
  const float sgn = accion == GI ? 1.0f : (accion == GD ? -1.0f : 0.0f);
  return (rintf(psi / p.grilla) + sgn) * p.grilla - psi;
}

void iniciar(const Params &p, Estado &e, float sonarM, const float pose[3], const float obj[2]) {
  for (int i = 0; i < 3; i++) e.est[i] = pose[i];
  e.edadPose = 0;
  e.obj[0] = obj[0];
  e.obj[1] = obj[1];
  for (int j = 0; j < SECT; j++) {
    e.mDist[j] = p.alcance;
    e.mEdad[j] = p.edadMax;
  }
  insertar(p, e, lecturaASonar(p, sonarM));
  e.bl = e.br = false;
  e.accPrev = -1;
  e.reSeg = 0;
}

void paso(const Params &p, Estado &e, int accion, float sonarM, const float *pose, bool bl, bool br) {
  const float s = lecturaASonar(p, sonarM);
  const float xe = e.est[0], ye = e.est[1], pe = e.est[2];
  float est[3];
  if (pose) {
    est[0] = pose[0];
    est[1] = pose[1];
    est[2] = pose[2];
    e.edadPose = 0;
  } else {
    // Sin pose: se supone el movimiento nominal de la primitiva.
    const float ds = p.ds[accion];
    est[0] = xe + ds * cosf(pe);
    est[1] = ye + ds * sinf(pe);
    est[2] = (accion == GI || accion == GD) ? envolver(pe + giroPedido(p, pe, accion)) : pe;
    e.edadPose += 1;
  }
  const float dx = est[0] - xe, dy = est[1] - ye;
  for (int i = 0; i < 3; i++) e.est[i] = est[i];
  // Memoria: avanzar corre las distancias; todo envejece un paso; lo vencido pasa a "sin dato".
  for (int j = 0; j < SECT; j++) {
    const float proj = dx * p.cosJ[j] + dy * p.sinJ[j];
    if (e.mEdad[j] < p.edadMax) e.mDist[j] = fmaxf(e.mDist[j] - proj, 0.0f);
    e.mEdad[j] = e.mEdad[j] + 1 < p.edadMax ? e.mEdad[j] + 1 : p.edadMax;
    if (e.mEdad[j] >= p.edadMax) e.mDist[j] = p.alcance;
  }
  insertar(p, e, s);
  e.bl = bl && p.usaParagolpes;
  e.br = br && p.usaParagolpes;
  e.reSeg = accion == RE ? e.reSeg + 1 : 0;
  e.accPrev = accion;
}

void objetivo(const Estado &e, float &d, float &theta) {
  const float dx = e.obj[0] - e.est[0], dy = e.obj[1] - e.est[1];
  d = sqrtf(dx * dx + dy * dy);
  theta = envolver(atan2f(dy, dx) - e.est[2]);
}

uint8_t observar(const Params &p, const Estado &e, float o[OBS_N], float *dOut, float *thetaOut) {
  float vd[SECT];
  int ve[SECT];
  for (int k = 0; k < SECT; k++) {
    vd[k] = e.mDist[(e.h + k) % SECT];
    ve[k] = e.mEdad[(e.h + k) % SECT];
  }
  float d, theta;
  objetivo(e, d, theta);
  if (dOut) *dOut = d;
  if (thetaOut) *thetaOut = theta;

  o[0] = 2.0f * fminf(d / p.diag, 1.0f) - 1.0f;
  o[1] = sinf(theta);
  o[2] = cosf(theta);
  o[3] = e.edadPose == 0 ? 1.0f : -1.0f;
  o[4] = 2.0f * (float)(e.edadPose < p.edadObjMax ? e.edadPose : p.edadObjMax) / (float)p.edadObjMax - 1.0f;
  for (int k = 0; k < SECT; k++) {
    o[5 + k] = 2.0f * fminf(fmaxf(vd[k] / p.alcance, 0.0f), 1.0f) - 1.0f;
    o[17 + k] = 2.0f * (float)ve[k] / (float)p.edadMax - 1.0f;
  }
  o[29] = e.bl ? 1.0f : -1.0f;
  o[30] = e.br ? 1.0f : -1.0f;
  for (int a = 0; a < ACC_N; a++) o[31 + a] = (e.accPrev == a) ? 1.0f : 0.0f;

  // --- máscara: las reglas de la notebook (mascara_lote) para un robot ---
  bool m[ACC_N];
  if (p.variante == V_NINGUNA) {
    for (int a = 0; a < ACC_N; a++) m[a] = true;
  } else {
    const float s = e.sFrente;
    const bool freno = s < p.dFreno;
    const bool re = freno && e.reSeg < p.reMax;
    if (p.variante == V_SIMPLE) {
      m[AV] = m[AL] = !freno;
      m[GI] = m[GD] = true;
      m[RE] = re;
    } else {
      const bool objOk = e.edadPose <= p.edadObjMax;
      bool av = !freno, al = !freno;
      for (int k : {1, 11}) {  // 3. hombros: +30° y −30°
        const bool c = ve[k] >= p.edadMax || vd[k] < p.despAv[k];
        av = av && !c;
        al = al && !c && !(vd[k] < p.despAl[k]);
      }
      for (int k : {2, 10}) {  //    y nada conocido cerca a ±60°
        const bool c = ve[k] < p.edadMax && vd[k] < p.despAv[k];
        av = av && !c;
        al = al && !c;
      }
      al = al && !(s < p.dLargo);  // 4. paso largo
      const bool poda = av && objOk;  // 5. poda por objetivo
      const bool alineado = fabsf(theta) <= p.thetaAlineado;
      m[AV] = av;
      m[AL] = al;
      m[GI] = !(poda && (alineado || theta <= 0.0f));
      m[GD] = !(poda && (alineado || theta > 0.0f));
      m[RE] = re;
      if (e.bl || e.br) {  // 1. contacto (solo H1)
        m[AV] = m[AL] = false;
        m[GI] = !(e.bl && !e.br);
        m[GD] = !(e.br && !e.bl);
        m[RE] = e.reSeg < p.reMax;
      }
      bool alguna = false;  // 6. nunca vacía
      for (int a = 0; a < ACC_N; a++) alguna = alguna || m[a];
      if (!alguna) m[(objOk && theta < 0.0f) ? GD : GI] = true;
    }
  }
  uint8_t bits = 0;
  for (int a = 0; a < ACC_N; a++)
    if (m[a]) bits |= (uint8_t)(1u << a);
  return bits;
}

bool llega(const Params &p, const Estado &e, bool poseRecibida) {
  float d, theta;
  objetivo(e, d, theta);
  return poseRecibida && d <= p.dLlegada;
}

int elegir(const float logits[ACC_N], uint8_t mascara) {
  int mejor = -1;
  for (int a = 0; a < ACC_N; a++)
    if (((mascara >> a) & 1) && (mejor < 0 || logits[a] > logits[mejor])) mejor = a;
  return mejor;
}

}  // namespace contrato
