#include "paquete.h"

#include <LittleFS.h>
#include <mbedtls/sha256.h>

void calcularSha256(const uint8_t *datos, size_t n, uint8_t salida[32]) {
  mbedtls_sha256_context c;
  mbedtls_sha256_init(&c);
  mbedtls_sha256_starts_ret(&c, 0);
  mbedtls_sha256_update_ret(&c, datos, n);
  mbedtls_sha256_finish_ret(&c, salida);
  mbedtls_sha256_free(&c);
}

void hex(const uint8_t *b, size_t n, char *salida) {
  static const char *H = "0123456789abcdef";
  for (size_t i = 0; i < n; i++) {
    salida[2 * i] = H[b[i] >> 4];
    salida[2 * i + 1] = H[b[i] & 15];
  }
  salida[2 * n] = '\0';
}

void Paquete::liberar() {
  if (datos) free(datos);
  datos = nullptr;
  n = 0;
  nCapas = 0;
  id[0] = '\0';
}

namespace {
uint16_t u16(const uint8_t *p) { return p[0] | (p[1] << 8); }
uint32_t u32(const uint8_t *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((uint32_t)p[3] << 24); }
}  // namespace

bool Paquete::cargar(const char *ruta) {
  liberar();
  File f = LittleFS.open(ruta, "r");
  if (!f) {
    snprintf(error, sizeof(error), "no existe %s", ruta);
    return false;
  }
  n = f.size();
  if (n < 16 + 32 || n > 4 * 1024 * 1024) {
    snprintf(error, sizeof(error), "tamaño invalido (%u bytes)", (unsigned)n);
    f.close();
    return false;
  }
  datos = (uint8_t *)ps_malloc(n);
  if (!datos) datos = (uint8_t *)malloc(n);
  if (!datos) {
    snprintf(error, sizeof(error), "no hay memoria para %u bytes", (unsigned)n);
    f.close();
    return false;
  }
  const size_t leidos = f.read(datos, n);
  f.close();
  if (leidos != n) {
    snprintf(error, sizeof(error), "lectura incompleta");
    liberar();
    return false;
  }

  // Cierre: SHA-256 de todo lo anterior.
  uint8_t h[32];
  calcularSha256(datos, n - 32, h);
  if (memcmp(h, datos + n - 32, 32) != 0) {
    snprintf(error, sizeof(error), "el SHA-256 no coincide (archivo dañado)");
    liberar();
    return false;
  }
  calcularSha256(datos, n, h);
  hex(h, 32, sha);
  memcpy(id, sha, 8);
  id[8] = '\0';

  const uint8_t *p = datos;
  const size_t cuerpo = n - 32;
  if (memcmp(p, "RLPOL\0\0\0", 8) != 0) {
    snprintf(error, sizeof(error), "no es un paquete RLPOL");
    liberar();
    return false;
  }
  formato = u16(p + 8);
  version_contrato = u16(p + 10);
  const uint32_t nSec = u32(p + 12);
  if (formato != 1) {
    snprintf(error, sizeof(error), "formato %u desconocido", formato);
    liberar();
    return false;
  }
  if (version_contrato != contrato::CONTRATO) {
    snprintf(error, sizeof(error), "contrato %u; el firmware usa el %d", version_contrato, contrato::CONTRATO);
    liberar();
    return false;
  }
  const uint8_t *motr = nullptr, *para = nullptr, *peso = nullptr, *iden = nullptr;
  size_t lMotr = 0, lPara = 0, lPeso = 0, lIden = 0;
  size_t off = 16;
  for (uint32_t s = 0; s < nSec; s++) {
    if (off + 8 > cuerpo) {
      snprintf(error, sizeof(error), "secciones cortadas");
      liberar();
      return false;
    }
    const uint8_t *tag = p + off;
    const size_t largo = u32(p + off + 4);
    const uint8_t *d = p + off + 8;
    if (off + 8 + largo > cuerpo) {
      snprintf(error, sizeof(error), "seccion %.4s cortada", (const char *)tag);
      liberar();
      return false;
    }
    if (!memcmp(tag, "MOTR", 4)) motr = d, lMotr = largo;
    else if (!memcmp(tag, "PARA", 4)) para = d, lPara = largo;
    else if (!memcmp(tag, "PESO", 4)) peso = d, lPeso = largo;
    else if (!memcmp(tag, "DORA", 4)) dorados = d, doradosLargo = largo;
    else if (!memcmp(tag, "IDEN", 4)) iden = d, lIden = largo;
    off += 8 + largo + ((4 - largo % 4) % 4);
  }
  if (!motr || !para || !peso || !dorados || !iden) {
    snprintf(error, sizeof(error), "faltan secciones (MOTR, PARA, PESO, DORA, IDEN)");
    liberar();
    return false;
  }

  // Motor y capas
  memcpy(motor, motr, 8);
  motor[8] = '\0';
  if (strcmp(motor, "mlp") != 0) {
    snprintf(error, sizeof(error), "motor '%s' desconocido para este firmware", motor);
    liberar();
    return false;
  }
  nCapas = u16(motr + 12);
  if (nCapas < 1 || nCapas > PoliticaMLP::MAX_CAPAS || lMotr < 16 + 8 * (size_t)nCapas) {
    snprintf(error, sizeof(error), "%d capas", nCapas);
    liberar();
    return false;
  }
  size_t esperado = 0;
  for (int i = 0; i < nCapas; i++) {
    const uint8_t *c = motr + 16 + 8 * i;
    capas[i].nIn = u16(c);
    capas[i].nOut = u16(c + 2);
    capas[i].act = c[4];
    esperado += 4 * ((size_t)capas[i].nIn * capas[i].nOut + capas[i].nOut);
  }
  if (esperado != lPeso) {
    snprintf(error, sizeof(error), "los pesos ocupan %u bytes y las capas piden %u", (unsigned)lPeso, (unsigned)esperado);
    liberar();
    return false;
  }
  // Los float del archivo quedan alineados a 4 bytes: cada sección empieza en un múltiplo de 4.
  const float *w = (const float *)peso;
  for (int i = 0; i < nCapas; i++) {
    capas[i].W = w;
    w += (size_t)capas[i].nIn * capas[i].nOut;
    capas[i].b = w;
    w += capas[i].nOut;
  }

  // Parámetros del contrato
  paramsTexto = (const char *)para;
  paramsLargo = lPara;
  calcularSha256(para, lPara, h);
  hex(h, 32, paramsHash);
  char err[100];
  if (!contrato::parsearParams(paramsTexto, paramsLargo, params, err, sizeof(err))) {
    snprintf(error, sizeof(error), "%s", err);
    liberar();
    return false;
  }
  identidad = String((const char *)iden).substring(0, lIden);
  return true;
}
