// Firmware de prueba de hardware del robot diferencial (ESP32-S3 N16R8).
//
// Prueba lo que dibuja la sección 5.3 del plan: driver TB6612FNG y motores,
// sonar HC-SR04, finales de carrera, pulsador de parada y divisor del pack.
// Se maneja por la consola serie del USB nativo; "?" muestra los comandos y
// "todo" corre la prueba guiada con un resumen al final.
//
// Seguridad: STBY arranca en 0 (y tiene su pull-down de 10k); los motores solo
// se habilitan durante una prueba pedida, con un temporizador que los corta
// aunque el lazo se cuelgue. Una tecla, un paragolpe o el pulsador también cortan.

#include <Arduino.h>

#include "consola.h"
#include "entradas.h"
#include "hw.h"
#include "motores.h"
#include "pruebas.h"
#include "sonar.h"

namespace {

uint32_t argMs(int n, char **tok, int i) {
  const long ms = i < n ? atol(tok[i]) : 1000;
  return (uint32_t)constrain(ms, 50L, 5000L);
}

bool esIzq(const char *s) { return strncmp(s, "izq", 3) == 0 || strcmp(s, "i") == 0; }
bool esDer(const char *s) { return strncmp(s, "der", 3) == 0 || strcmp(s, "d") == 0; }

void ejecutar(char *linea) {
  char *tok[5];
  int n = 0;
  for (char *p = strtok(linea, " \t"); p && n < 5; p = strtok(nullptr, " \t")) {
    for (char *q = p; *q; q++) *q = (char)tolower((unsigned char)*q);
    tok[n++] = p;
  }
  if (n == 0) return;
  const char *c = tok[0];
  const char *a1 = n > 1 ? tok[1] : "";

  if (!strcmp(c, "?") || !strcmp(c, "ayuda") || !strcmp(c, "h")) {
    imprimirMenu();
  } else if (!strcmp(c, "info")) {
    cmdInfo();
  } else if (!strcmp(c, "todo")) {
    guiaTodo();
  } else if (!strcmp(c, "guia")) {
    resumenReset();
    if (!strcmp(a1, "bat")) guiaBateria();
    else if (!strcmp(a1, "sonar")) guiaSonar();
    else if (!strcmp(a1, "sw")) guiaEntradas();
    else if (!strcmp(a1, "mot")) guiaMotores();
    else {
      Serial.println("  Uso: guia bat|sonar|sw|mot");
      return;
    }
    imprimirResumen();
  } else if (!strcmp(c, "ad")) {
    cmdMover("Adelante", 1, 1, argMs(n, tok, 1));
  } else if (!strcmp(c, "at")) {
    cmdMover("Reversa", -1, -1, argMs(n, tok, 1));
  } else if (!strcmp(c, "gi")) {
    cmdMover("Giro a la izquierda", -1, 1, argMs(n, tok, 1));
  } else if (!strcmp(c, "gd")) {
    cmdMover("Giro a la derecha", 1, -1, argMs(n, tok, 1));
  } else if (!strcmp(c, "mi+")) {
    cmdMover("Motor izquierdo adelante", 1, 0, argMs(n, tok, 1));
  } else if (!strcmp(c, "mi-")) {
    cmdMover("Motor izquierdo atrás", -1, 0, argMs(n, tok, 1));
  } else if (!strcmp(c, "md+")) {
    cmdMover("Motor derecho adelante", 0, 1, argMs(n, tok, 1));
  } else if (!strcmp(c, "md-")) {
    cmdMover("Motor derecho atrás", 0, -1, argMs(n, tok, 1));
  } else if (!strcmp(c, "prim")) {
    cmdPrimitiva(a1);
  } else if (!strcmp(c, "zona")) {
    if (esIzq(a1)) cmdZona(MOTOR_IZQ);
    else if (esDer(a1)) cmdZona(MOTOR_DER);
    else Serial.println("  Uso: zona izq|der");
  } else if (!strcmp(c, "vel")) {
    if (n > 1) {
      velFrac = constrain(atoi(a1), 10, 100) / 100.0f;
      guardarConfig();
    }
    Serial.printf("  Velocidad: %.0f %% del techo de 6 V (PWM %.0f %% con el pack actual)\n",
                  velFrac * 100, velFrac * cicloMaximo(leerPackV()) * 100);
  } else if (!strcmp(c, "inv")) {
    if (esIzq(a1)) invertir[MOTOR_IZQ] = !invertir[MOTOR_IZQ];
    else if (esDer(a1)) invertir[MOTOR_DER] = !invertir[MOTOR_DER];
    else {
      Serial.println("  Uso: inv izq|der");
      return;
    }
    guardarConfig();
    Serial.print("  ");
    imprimirConfig();
  } else if (!strcmp(c, "pwmhz")) {
    if (n > 1) {
      motoresCambiarFrecuencia((uint32_t)constrain(atol(a1), 500L, 25000L));
      guardarConfig();
    }
    Serial.printf("  PWM a %lu Hz\n", (unsigned long)pwmHz);
  } else if (!strcmp(c, "stop")) {
    motoresApagar();
    Serial.println("  Driver apagado (STBY en 0).");
  } else if (!strcmp(c, "sonar")) {
    cmdSonar(n > 1 ? atoi(a1) : 20);
  } else if (!strcmp(c, "vivo")) {
    cmdSonarVivo();
  } else if (!strcmp(c, "sw")) {
    cmdEntradasVivo();
  } else if (!strcmp(c, "bat")) {
    cmdBateria();
  } else if (!strcmp(c, "cal")) {
    if (n > 1) cmdCalibrar(strtof(a1, nullptr));
    else Serial.println("  Uso: cal <tensión del multímetro en V>, por ejemplo: cal 7.85");
  } else {
    Serial.printf("  Comando desconocido: \"%s\". \"?\" muestra la lista.\n", c);
  }
}

void prompt() { Serial.print("\n> "); }

}  // namespace

void setup() {
  motoresInit();  // primero: STBY en 0 y PWM en 0
  Serial.begin(115200);
  const uint32_t t0 = millis();
  while (!Serial && millis() - t0 < 3000) delay(10);
  entradasInit();
  sonarInit();
  cargarConfig();
  if (pwmHz != PWM_HZ_DEF) motoresCambiarFrecuencia(pwmHz);
  imprimirBanner();
  prompt();
}

void loop() {
  static char linea[96];
  static bool primeraLinea = true;
  if (lineaNoBloqueante(linea, sizeof(linea))) {
    // El monitor suele abrirse después del arranque: el banner se repite con
    // la primera línea que llega.
    if (primeraLinea) {
      primeraLinea = false;
      imprimirBanner();
    }
    ejecutar(linea);
    prompt();
  }
  // El pulsador de parada fuera de una prueba solo se informa.
  if (paradaDisparada) {
    paradaDisparada = false;
    motoresApagar();
    Serial.println("\n  [pulsador de parada]");
    prompt();
  }
  delay(2);
}
