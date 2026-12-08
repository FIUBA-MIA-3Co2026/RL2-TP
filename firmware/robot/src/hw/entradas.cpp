#include "entradas.h"

#include <esp_timer.h>

#include "hw.h"

namespace {

// prueba_hw usaba 15 ms y no vio rebotes en estos finales de carrera. Con 5 ms el robot avanza ~2 mm
// después del toque antes de cortar.
constexpr uint8_t ANTIRREBOTE_MS = 5;

const uint8_t PIN_ENT[N_ENTRADAS] = {PIN_SW_IZQ, PIN_SW_DER};

volatile bool estable[N_ENTRADAS];
volatile uint8_t cuenta[N_ENTRADAS];
esp_timer_handle_t temporizador = nullptr;

void muestrear(void *) {
  for (uint8_t i = 0; i < N_ENTRADAS; i++) {
    const bool c = digitalRead(PIN_ENT[i]) == LOW;
    if (c != estable[i]) {
      if (++cuenta[i] >= ANTIRREBOTE_MS) {
        estable[i] = c;
        cuenta[i] = 0;
      }
    } else {
      cuenta[i] = 0;
    }
  }
}

}  // namespace

float vbatCal = 1.0f;

void entradasInit() {
  for (uint8_t i = 0; i < N_ENTRADAS; i++) pinMode(PIN_ENT[i], INPUT_PULLUP);
  pinMode(PIN_PARADA, INPUT_PULLUP);  // no se usa; queda con pull-up para no dejarlo flotando
  delay(5);
  for (uint8_t i = 0; i < N_ENTRADAS; i++) {
    estable[i] = digitalRead(PIN_ENT[i]) == LOW;
    cuenta[i] = 0;
  }
  esp_timer_create_args_t args = {};
  args.callback = muestrear;
  args.name = "entradas";
  esp_timer_create(&args, &temporizador);
  esp_timer_start_periodic(temporizador, 1000);

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_VBAT, ADC_11db);
}

bool presionado(Entrada e) { return estable[e]; }

uint8_t paragolpesBits() { return (estable[SW_IZQ] ? 1 : 0) | (estable[SW_DER] ? 2 : 0); }

float leerPinVbatMv(int muestras) {
  uint32_t acc = 0;
  for (int i = 0; i < muestras; i++) acc += analogReadMilliVolts(PIN_VBAT);
  return acc / (float)muestras;
}

float leerPackV(int muestras) { return leerPinVbatMv(muestras) / 1000.0f * VBAT_DIVISOR * vbatCal; }
