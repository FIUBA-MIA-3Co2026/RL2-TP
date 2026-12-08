// Paquete de política .pol (plan, sección 13.5). El formato está descrito en pc/paquete.py.
#pragma once
#include <Arduino.h>

#include "contrato.h"
#include "politica.h"

#pragma pack(push, 1)
// Un paso dorado (260 bytes), igual que paquete.PASO en Python.
struct PasoDorado {
  int8_t accionIn;      // la ejecutada para llegar a este paso; -1 en el paso 0
  uint8_t flags;        // bit0 llegó la pose, bit1 paragolpe izquierdo, bit2 derecho
  uint16_t relleno;
  float sonar;
  float pose[3];
  float poseEst[3];
  uint8_t edadPose, mascara, accion, relleno2;
  float memDist[12];
  uint8_t memEdad[12];
  float obs[36];
  float logits[5];
};
#pragma pack(pop)
static_assert(sizeof(PasoDorado) == 260, "PasoDorado");

struct Paquete {
  uint8_t *datos = nullptr;  // todo el archivo, en la PSRAM
  size_t n = 0;
  char id[9] = "";           // primeros 8 caracteres del SHA-256 del archivo
  char sha[65] = "";
  char paramsHash[65] = "";  // SHA-256 de la sección PARA
  char motor[9] = "";
  uint16_t formato = 0, version_contrato = 0;
  contrato::Params params;
  PoliticaMLP::Capa capas[PoliticaMLP::MAX_CAPAS];
  int nCapas = 0;
  const char *paramsTexto = nullptr;
  size_t paramsLargo = 0;
  const uint8_t *dorados = nullptr;
  size_t doradosLargo = 0;
  String identidad;          // el JSON de la sección IDEN
  char error[120] = "";

  // Lee el archivo de LittleFS y lo valida: SHA-256, formato, contrato, dimensiones y motor.
  bool cargar(const char *ruta);
  void liberar();
  ~Paquete() { liberar(); }
};

void calcularSha256(const uint8_t *datos, size_t n, uint8_t salida[32]);
void hex(const uint8_t *b, size_t n, char *salida);
