// Administración por HTTP en el puerto 80 (plan, 13.6):
//   GET  /estado                 estado, versión, paquete activo y autoprueba, OTA, red y pack
//   GET  /config  · PUT /config  configuración del robot (clave=valor)
//   GET  /politica · POST /politica · POST /politica/revertir
//   POST /ota                    firmware nuevo, con su SHA-256
//   GET  /log                    los últimos registros de telemetría (binario, proto::Telemetria)
//   POST /parar                  se atiende siempre, sin clave
//   POST /reiniciar
// Los cambios piden la cabecera X-Clave con OTA_PASSWORD y se aceptan solo en REPOSO.
#pragma once

void httpInit();
void httpAtender();  // desde la tarea de red
