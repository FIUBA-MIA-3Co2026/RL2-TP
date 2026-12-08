// Consola por el USB (115200). Sirve para diagnosticar sin la PC: estado, red, primitivas sueltas, sonar y
// configuración. Las primitivas pasan por la misma cola que los comandos de la PC.
#include <LittleFS.h>

#include "almacen.h"
#include "config.h"
#include "control.h"
#include "entradas.h"
#include "motores.h"
#include "ota.h"
#include "red.h"
#include "sistema.h"

namespace {

char linea[160];
size_t largo = 0;

void ayuda() {
  Serial.println(
      "Comandos:\n"
      "  estado              estado, red, paquete, autoprueba, pack y paragolpes\n"
      "  av | al | re        primitiva suelta (con medicion del sonar despues)\n"
      "  gi [grados] | gd [grados]   giro (30 si no se indica)\n"
      "  sonar               tres disparos y mediana\n"
      "  parar | reanudar\n"
      "  config              muestra la configuracion del robot\n"
      "  set clave=valor     la cambia y la guarda (en REPOSO)\n"
      "  autoprueba          corre de nuevo los vectores dorados del paquete activo\n"
      "  borrar_falla | reiniciar | ayuda");
}

void estado() {
  Serial.printf("Firmware %s | estado %s, modo %s, motivo %s | episodio %u paso %u\n", versionFirmware().c_str(),
                nombreEstado(sis.estado), nombreModo(sis.modo), nombreMotivo(sis.motivo), (unsigned)sis.episodio,
                sis.paso);
  Serial.printf("WiFi %s, IP %s, RSSI %d dBm | PC %s, ultimo latido hace %s ms\n",
                redConectada() ? "conectado" : "SIN CONEXION", redIp().c_str(), redRssi(), redPcTexto().c_str(),
                redMsDesdeLatido() == UINT32_MAX ? "-" : String(redMsDesdeLatido()).c_str());
  Serial.printf("Pack %.2f V | paragolpes izq %d der %d | ultimo sonar %s m\n", sis.vPack, presionado(SW_IZQ),
                presionado(SW_DER), isnan(sis.ultimoSonarM) ? "-" : String(sis.ultimoSonarM, 3).c_str());
  if (paqActivo)
    Serial.printf("Paquete %s (%s, params %.8s) | autoprueba: %s\n", paqActivo->id,
                  paqActivo->params.usaParagolpes ? "H1" : "H0", paqActivo->paramsHash, apActiva.detalle);
  else
    Serial.println("Sin paquete de politica: subilo con pc/robot.py politica <archivo.pol>");
  Serial.printf("OTA: %s | reinicio con motores en marcha: %s\n", otaAPrueba() ? "A PRUEBA (sin confirmar)" : "confirmada",
                sis.reinicioEnMovimiento ? "SI" : "no");
}

void encolar(uint8_t cmd, uint8_t accion = 0, float grados = 0) {
  proto::Comando c;
  memset(&c, 0, sizeof(c));
  c.cmd = cmd;
  c.accion = accion;
  c.modo = proto::M_MANUAL;
  c.giro_deg = grados;
  if (!encolarComando(c, ORIGEN_CONSOLA)) Serial.println("cola de comandos llena");
}

void ejecutar(String s) {
  s.trim();
  if (!s.length()) return;
  String cmd = s, arg;
  const int sp = s.indexOf(' ');
  if (sp > 0) {
    cmd = s.substring(0, sp);
    arg = s.substring(sp + 1);
    arg.trim();
  }
  cmd.toLowerCase();
  if (cmd == "ayuda" || cmd == "?") return ayuda();
  if (cmd == "estado") return estado();
  if (cmd == "parar") {
    motoresParar();
    return encolar(proto::CMD_PARAR);
  }
  if (cmd == "reanudar") return encolar(proto::CMD_REANUDAR);
  if (cmd == "borrar_falla") return encolar(proto::CMD_BORRAR_FALLA);
  if (cmd == "sonar") return encolar(proto::CMD_MEDIR);
  const char *acc[] = {"av", "al", "gi", "gd", "re"};
  for (uint8_t a = 0; a < 5; a++)
    if (cmd == acc[a]) return encolar(proto::CMD_PRIMITIVA, a, arg.length() ? arg.toFloat() : 0);
  if (cmd == "config") return (void)Serial.print(configTexto());
  if (cmd == "set") {
    if (sis.estado != proto::E_REPOSO) return (void)Serial.println("solo en REPOSO");
    String error;
    if (!configAplicar(arg.c_str(), error)) return (void)Serial.printf("RECHAZADO: %s\n", error.c_str());
    Serial.println(configGuardar() ? "guardado" : "no se pudo guardar");
    return;
  }
  if (cmd == "autoprueba") {
    if (sis.estado != proto::E_REPOSO) return (void)Serial.println("solo en REPOSO");
    almacenCargarActiva();
    return (void)Serial.println(apActiva.detalle);
  }
  if (cmd == "reiniciar") {
    if (sis.estado != proto::E_REPOSO && sis.estado != proto::E_FALLA) return (void)Serial.println("solo en REPOSO o FALLA");
    Serial.println("reiniciando...");
    delay(200);
    ESP.restart();
  }
  Serial.printf("No conozco '%s'. Escribi ayuda.\n", cmd.c_str());
}

}  // namespace

void consolaRevisar() {
  while (Serial.available()) {
    const char ch = Serial.read();
    if (ch == '\r' || ch == '\n') {
      if (largo) {
        linea[largo] = '\0';
        largo = 0;
        ejecutar(String(linea));
      }
    } else if (largo < sizeof(linea) - 1) {
      linea[largo++] = ch;
    }
  }
}
