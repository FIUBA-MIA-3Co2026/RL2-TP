// Firmware de navegación del robot (plan, sección 13). ESP32-S3, Arduino-ESP32 2.0.17.
//
// Núcleo 1: la tarea de control (loop): primitivas, medición, contrato, política, telemetría y consola USB.
// Núcleo 0: la tarea de red: WiFi, UDP con la PC, HTTP de administración y confirmación de la OTA.
// Los cortes de seguridad no dependen de ninguna de las dos: el temporizador de hardware baja STBY aunque
// una tarea se cuelgue, y la parada por red baja STBY desde la tarea de red sin esperar al control.
#include <Arduino.h>
#include <esp_system.h>

#include "almacen.h"
#include "config.h"
#include "control.h"
#include "entradas.h"
#include "motores.h"
#include "ota.h"
#include "red.h"
#include "sistema.h"
#include "sonar.h"
#include "telemetria.h"

void setup() {
  motoresInit();  // STBY en 0 antes que nada (además del pull-down de 10 kΩ)
  Serial.begin(115200);
  const uint32_t t0 = millis();
  while (!Serial && millis() - t0 < 1500) delay(10);

  sistemaInit();
  entradasInit();
  sonarInit();
  sis.reinicioEnMovimiento = reinicioDuranteMovimiento();
  sis.reinicioPorTension = esp_reset_reason() == ESP_RST_BROWNOUT;
  telemetriaInit();

  Serial.printf("\nRobot RL2 - firmware %s\n", versionFirmware().c_str());
  if (sis.reinicioEnMovimiento) Serial.println("ATENCION: el reinicio anterior ocurrio con los motores en marcha.");
  if (sis.reinicioPorTension) Serial.println("ATENCION: el reinicio anterior fue por baja tension.");

  if (!almacenInit()) Serial.println("LittleFS: no se pudo montar");
  if (!configCargar()) Serial.println("config: sin /config_robot.txt, valores por defecto (ver 'config')");
  sis.vPack = leerPackV();
  sis.hwOk = true;
  almacenCargarActiva();  // carga el paquete activo y corre la autoprueba
  otaInit();
  if (otaAPrueba()) Serial.println("OTA: este firmware arranco A PRUEBA; se confirma cuando hable la PC (60 s).");
  redInit();
  controlInit();
  sis.estado = proto::E_REPOSO;
  Serial.println("Listo. Escribi 'ayuda' para ver los comandos.");
}

void loop() { controlLoop(); }
