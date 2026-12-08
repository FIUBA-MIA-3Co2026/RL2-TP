#include "consola.h"

#include <Preferences.h>

#include "entradas.h"
#include "motores.h"

namespace {

char buf[96];
size_t largo = 0;
int anterior = 0;
const char *const NVS_ESPACIO = "prueba_hw";

}  // namespace

bool lineaNoBloqueante(char *out, size_t n) {
  while (Serial.available()) {
    const int c = Serial.read();
    const bool finDeLinea = (c == '\r' || c == '\n');
    const bool esCrLf = (c == '\n' && anterior == '\r');
    anterior = c;
    if (esCrLf) continue;
    if (finDeLinea) {
      buf[largo] = '\0';
      strlcpy(out, buf, n);
      largo = 0;
      Serial.println();
      return true;
    }
    if ((c == 8 || c == 127) && largo > 0) {
      largo--;
      Serial.print("\b \b");
    } else if (c >= 32 && c < 127 && largo < sizeof(buf) - 1) {
      buf[largo++] = (char)c;
      Serial.write((uint8_t)c);
    }
  }
  return false;
}

bool leerLinea(char *out, size_t n, uint32_t timeoutMs) {
  const uint32_t t0 = millis();
  while (!lineaNoBloqueante(out, n)) {
    if (timeoutMs && millis() - t0 > timeoutMs) return false;
    delay(5);
  }
  return true;
}

char preguntar(const char *texto, const char *validas) {
  char linea[32];
  while (true) {
    Serial.printf("%s ", texto);
    leerLinea(linea, sizeof(linea));
    const char *p = linea;
    while (*p == ' ') p++;
    const char c = (char)tolower((unsigned char)*p);
    if (c && strchr(validas, c)) return c;
    Serial.printf("  Opciones válidas: %s\n", validas);
  }
}

bool esperarEnter(const char *texto) {
  char linea[16];
  Serial.printf("%s\n  [Enter: seguir | \"o\" + Enter: omitir] ", texto);
  leerLinea(linea, sizeof(linea));
  return tolower((unsigned char)linea[0]) != 'o';
}

bool leerNumero(const char *texto, float &valor) {
  char linea[24];
  Serial.printf("%s ", texto);
  leerLinea(linea, sizeof(linea));
  for (char *p = linea; *p; p++)
    if (*p == ',') *p = '.';  // acepta coma decimal
  char *fin = nullptr;
  const float v = strtof(linea, &fin);
  if (fin == linea) return false;
  valor = v;
  return true;
}

void cargarConfig() {
  Preferences p;
  if (!p.begin(NVS_ESPACIO, true)) return;  // primera vez: quedan los valores por defecto
  invertir[MOTOR_IZQ] = p.getBool("inv_izq", false);
  invertir[MOTOR_DER] = p.getBool("inv_der", false);
  vbatCal = p.getFloat("vbat_cal", 1.0f);
  velFrac = p.getFloat("vel", 0.6f);
  pwmHz = p.getUInt("pwm_hz", pwmHz);
  p.end();
}

void guardarConfig() {
  Preferences p;
  if (!p.begin(NVS_ESPACIO, false)) {
    Serial.println("  (no se pudo guardar la configuración en NVS)");
    return;
  }
  p.putBool("inv_izq", invertir[MOTOR_IZQ]);
  p.putBool("inv_der", invertir[MOTOR_DER]);
  p.putFloat("vbat_cal", vbatCal);
  p.putFloat("vel", velFrac);
  p.putUInt("pwm_hz", pwmHz);
  p.end();
}

void imprimirConfig() {
  Serial.printf("Config: inv_izq=%d inv_der=%d vbat_cal=%.3f vel=%.0f %% pwm=%lu Hz\n",
                invertir[MOTOR_IZQ], invertir[MOTOR_DER], vbatCal, velFrac * 100,
                (unsigned long)pwmHz);
}
