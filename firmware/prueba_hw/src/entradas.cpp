#include "entradas.h"

#include <esp_timer.h>
#include <soc/gpio_reg.h>
#include <soc/soc.h>

#include "hw.h"

namespace {

constexpr uint8_t ANTIRREBOTE_MS = 15;

const uint8_t PIN_ENT[N_ENTRADAS] = {PIN_SW_IZQ, PIN_SW_DER, PIN_PARADA};
const char *const NOMBRE[N_ENTRADAS] = {"paragolpe izquierdo", "paragolpe derecho",
                                        "pulsador de parada"};

volatile bool estable[N_ENTRADAS];
volatile bool crudoPrevio[N_ENTRADAS];
volatile uint8_t cuenta[N_ENTRADAS];
volatile uint32_t nFlancos[N_ENTRADAS];
volatile uint32_t nPulsaciones[N_ENTRADAS];

esp_timer_handle_t temporizador = nullptr;

void IRAM_ATTR isrParada() {
  // Corta el driver sin esperar al lazo principal (GPIO 7 < 32: registro W1TC).
  REG_WRITE(GPIO_OUT_W1TC_REG, 1UL << PIN_STBY);
  paradaDisparada = true;
}

void muestrear(void *) {
  for (uint8_t i = 0; i < N_ENTRADAS; i++) {
    const bool c = digitalRead(PIN_ENT[i]) == LOW;
    if (c != crudoPrevio[i]) {
      crudoPrevio[i] = c;
      nFlancos[i]++;
    }
    if (c != estable[i]) {
      if (++cuenta[i] >= ANTIRREBOTE_MS) {
        estable[i] = c;
        cuenta[i] = 0;
        if (c) nPulsaciones[i]++;
      }
    } else {
      cuenta[i] = 0;
    }
  }
}

}  // namespace

volatile bool paradaDisparada = false;
float vbatCal = 1.0f;

void entradasInit() {
  for (uint8_t i = 0; i < N_ENTRADAS; i++) pinMode(PIN_ENT[i], INPUT_PULLUP);
  delay(5);
  for (uint8_t i = 0; i < N_ENTRADAS; i++) {
    estable[i] = crudoPrevio[i] = digitalRead(PIN_ENT[i]) == LOW;
    cuenta[i] = 0;
  }
  entradasResetContadores();
  attachInterrupt(digitalPinToInterrupt(PIN_PARADA), isrParada, FALLING);

  esp_timer_create_args_t args = {};
  args.callback = muestrear;
  args.name = "entradas";
  esp_timer_create(&args, &temporizador);
  esp_timer_start_periodic(temporizador, 1000);

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_VBAT, ADC_11db);
}

bool presionado(Entrada e) { return estable[e]; }
bool presionadoCrudo(Entrada e) { return digitalRead(PIN_ENT[e]) == LOW; }
const char *entradaNombre(Entrada e) { return NOMBRE[e]; }
uint8_t entradaPin(Entrada e) { return PIN_ENT[e]; }
uint32_t pulsaciones(Entrada e) { return nPulsaciones[e]; }
uint32_t flancosCrudos(Entrada e) { return nFlancos[e]; }

void entradasResetContadores() {
  for (uint8_t i = 0; i < N_ENTRADAS; i++) nFlancos[i] = nPulsaciones[i] = 0;
}

float leerPinVbatMv(int muestras) {
  uint32_t acc = 0;
  for (int i = 0; i < muestras; i++) acc += analogReadMilliVolts(PIN_VBAT);
  return acc / (float)muestras;
}

float leerPackV(int muestras) {
  return leerPinVbatMv(muestras) / 1000.0f * VBAT_DIVISOR * vbatCal;
}
