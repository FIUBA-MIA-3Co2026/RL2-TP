#include "sonar.h"

#include "hw.h"

namespace {

constexpr uint32_t SEPARACION_MS = 60;       // entre disparos, para que muera el eco anterior
constexpr uint32_t ESPERA_SUBIDA_US = 25000; // el HC-SR04 sube ECHO ~0,5 ms después del disparo
constexpr uint32_t ECO_MAX_US = 60000;       // sin eco, el clásico baja ECHO a los ~38 ms
constexpr uint32_t ECO_VALIDO_US = 25000;    // ~4,3 m: más allá no es una medición
constexpr uint32_t TRABADO_MS = 250;         // algunos clones tardan en soltar ECHO
constexpr float US_POR_CM = 58.3f;           // ida y vuelta a 343 m/s (20 °C)

uint32_t ultimoDisparo = 0;

}  // namespace

void sonarInit() {
  pinMode(PIN_TRIG, OUTPUT);
  digitalWrite(PIN_TRIG, LOW);
  // Con el divisor conectado manda la resistencia de 2k; sin él, el pull-down
  // evita leer ruido y la falla aparece como SIN_RESPUESTA.
  pinMode(PIN_ECHO, INPUT_PULLDOWN);
}

LecturaSonar sonarDisparo() {
  LecturaSonar l;
  const uint32_t dt = millis() - ultimoDisparo;
  if (dt < SEPARACION_MS) delay(SEPARACION_MS - dt);

  const uint32_t tEspera = millis();
  while (digitalRead(PIN_ECHO) == HIGH) {
    if (millis() - tEspera > TRABADO_MS) {
      l.estado = EstadoSonar::ECO_TRABADO;
      ultimoDisparo = millis();
      return l;
    }
    delay(1);
  }

  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(12);
  digitalWrite(PIN_TRIG, LOW);
  ultimoDisparo = millis();

  const uint32_t tDisparo = micros();
  while (digitalRead(PIN_ECHO) == LOW) {
    if (micros() - tDisparo > ESPERA_SUBIDA_US) {
      l.estado = EstadoSonar::SIN_RESPUESTA;
      return l;
    }
  }
  const uint32_t tSubida = micros();
  while (digitalRead(PIN_ECHO) == HIGH && micros() - tSubida < ECO_MAX_US) {
  }
  l.us = micros() - tSubida;
  if (l.us > ECO_VALIDO_US) {
    l.estado = EstadoSonar::SIN_ECO;
    return l;
  }
  l.estado = EstadoSonar::OK;
  l.cm = l.us / US_POR_CM;
  return l;
}

Medida3 sonarMedir3() {
  Medida3 m;
  // Disparo descartado. El 8/12 el primer disparo de cada medición casi nunca respondió (150 de 151 pasos en el
  // banco y casi todos en la arena) y los siguientes sí. Puede ser el pedido de pose por WiFi, que sale justo
  // antes, o el módulo, que ignora el primer disparo después de un rato sin disparar. No va a la telemetría.
  (void)sonarDisparo();
  LecturaSonar ok[3];
  int n = 0;
  for (int i = 0; i < 3; i++) {
    m.disparo[i] = sonarDisparo();
    if (m.disparo[i].estado == EstadoSonar::OK) ok[n++] = m.disparo[i];
  }
  if (n == 0) {
    // Sin eco en los tres: nada en rango. Es falla del módulo solo si ninguno respondió; si alguno volvió sin eco,
    // el módulo anda y la lectura es sin eco (antes cualquier disparo sin respuesta pausaba el episodio).
    m.mediana = m.disparo[2];
    for (int i = 0; i < 3; i++)
      if (m.disparo[i].estado == EstadoSonar::SIN_ECO) m.mediana = m.disparo[i];
    return m;
  }
  // Orden por inserción de a lo sumo tres elementos.
  for (int i = 1; i < n; i++)
    for (int j = i; j > 0 && ok[j].cm < ok[j - 1].cm; j--) {
      const LecturaSonar t = ok[j];
      ok[j] = ok[j - 1];
      ok[j - 1] = t;
    }
  if (n == 2) {
    m.mediana = ok[0];
    m.mediana.cm = (ok[0].cm + ok[1].cm) / 2;
    m.mediana.us = (ok[0].us + ok[1].us) / 2;
  } else {
    m.mediana = ok[n / 2];
  }
  return m;
}

const char *sonarEstadoTxt(EstadoSonar e) {
  switch (e) {
    case EstadoSonar::OK: return "ok";
    case EstadoSonar::SIN_ECO: return "sin eco (nada en rango)";
    case EstadoSonar::SIN_RESPUESTA: return "SIN RESPUESTA (ECHO nunca subió)";
    case EstadoSonar::ECO_TRABADO: return "ECHO TRABADO en alto";
  }
  return "?";
}
