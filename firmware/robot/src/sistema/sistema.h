// Estado compartido entre la tarea de control (núcleo 1) y la de red (núcleo 0).
#pragma once
#include <Arduino.h>

#include "protocolo.h"

struct Sistema {
  volatile uint8_t estado = proto::E_ARRANQUE;
  volatile uint8_t modo = proto::M_NINGUNO;
  volatile uint8_t motivo = proto::MOT_NINGUNO;  // de la pausa o del último fin de episodio
  volatile uint32_t episodio = 0;
  volatile uint16_t paso = 0;
  volatile float vPack = 0;        // última lectura del pack (la actualiza la tarea de control)
  volatile float ultimoSonarM = NAN;
  bool hwOk = false;               // el hardware se inicializó (para confirmar una OTA)
  bool reinicioEnMovimiento = false;
  bool reinicioPorTension = false;
  const char *motivoReinicio = "";
};
extern Sistema sis;

const char *nombreEstado(uint8_t e);
const char *nombreModo(uint8_t m);
const char *nombreMotivo(uint8_t m);
String versionFirmware();  // "git describe" + fecha de compilación

// Comandos para la tarea de control (llegan por UDP, por HTTP o por la consola USB).
struct ComandoInterno {
  proto::Comando c;
  uint8_t origen;  // 0 UDP, 1 HTTP, 2 consola
};
constexpr uint8_t ORIGEN_UDP = 0, ORIGEN_HTTP = 1, ORIGEN_CONSOLA = 2;
bool encolarComando(const proto::Comando &c, uint8_t origen);
bool sacarComando(ComandoInterno &ci, uint32_t esperaMs);
void sistemaInit();
// Cambia de estado solo si el actual es `desde` (atómico entre las dos tareas). Devuelve si cambió.
bool cambiarEstado(uint8_t desde, uint8_t hacia);
