// HC-SR04 con diagnóstico de cableado.
#pragma once
#include <Arduino.h>

enum class EstadoSonar : uint8_t {
  OK,             // eco medido
  SIN_ECO,        // el módulo respondió pero no volvió eco (nada en rango)
  SIN_RESPUESTA,  // ECHO nunca subió: módulo sin alimentación o mal cableado
  ECO_TRABADO,    // ECHO ya estaba en alto antes de disparar
};

struct LecturaSonar {
  EstadoSonar estado = EstadoSonar::SIN_RESPUESTA;
  float cm = 0;
  uint32_t us = 0;  // ancho del pulso de eco
};

void sonarInit();
LecturaSonar sonarDisparo();   // respeta 60 ms entre disparos
struct Medida3 {
  LecturaSonar disparo[3];  // los tres disparos crudos (van a la telemetría)
  LecturaSonar mediana;     // mediana de los que tuvieron eco; si ninguno, el estado del último
};
Medida3 sonarMedir3();         // tres disparos y mediana, como el módulo del plan (~150 ms)
const char *sonarEstadoTxt(EstadoSonar e);
