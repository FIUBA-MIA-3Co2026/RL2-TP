#include "motores.h"

#include <esp_arduino_version.h>
#include <esp_attr.h>
#include <esp_timer.h>
#include <soc/gpio_reg.h>
#include <soc/soc.h>

#include "entradas.h"
#include "hw.h"
#include "protocolo.h"

AjustesMotor ajustesMotor;
volatile bool motoresAbortar = false;

namespace {

constexpr uint32_t MARCA_MOVIENDO = 0xA5A5F00Du;

const uint8_t PIN_PWM[2] = {PIN_PWMA, PIN_PWMB};
const uint8_t PIN_IN1[2] = {PIN_AIN1, PIN_BIN1};
const uint8_t PIN_IN2[2] = {PIN_AIN2, PIN_BIN2};

RTC_NOINIT_ATTR uint32_t marcaMovimiento;
bool reinicioEnMovimiento = false;
uint32_t pwmHzActual = 0;

esp_timer_handle_t failsafe = nullptr;
volatile bool failsafeVencido = false;

// --- PWM compatible con Arduino-ESP32 2.x (canales) y 3.x (pines) ---
void pwmConfigurar(uint8_t m) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(PIN_PWM[m], ajustesMotor.pwmHz, PWM_BITS);
#else
  ledcSetup(m, ajustesMotor.pwmHz, PWM_BITS);
  ledcAttachPin(PIN_PWM[m], m);
#endif
}

void pwmEscribir(uint8_t m, uint32_t duty) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcWrite(PIN_PWM[m], duty);
#else
  ledcWrite(m, duty);
#endif
}

enum Sentido : int8_t { LIBRE = 0, ADELANTE = 1, ATRAS = -1, FRENO = 2 };

void fijarSentido(uint8_t m, Sentido s) {
  // TB6612FNG: IN1=1 IN2=0 gira en un sentido, IN1=0 IN2=1 en el otro, 1/1 es freno corto y 0/0 libre.
  const bool in1 = (s == ADELANTE || s == FRENO);
  const bool in2 = (s == ATRAS || s == FRENO);
  digitalWrite(PIN_IN1[m], in1 ? HIGH : LOW);
  digitalWrite(PIN_IN2[m], in2 ? HIGH : LOW);
}

Sentido sentidoDe(uint8_t m, float v) {
  if (v == 0) return LIBRE;
  bool adelante = v > 0;
  if (ajustesMotor.invertir[m]) adelante = !adelante;
  return adelante ? ADELANTE : ATRAS;
}

void IRAM_ATTR bajarStby() {
  // GPIO 7 < 32: registro W1TC. Sirve desde una interrupción o desde otra tarea.
  REG_WRITE(GPIO_OUT_W1TC_REG, 1UL << PIN_STBY);
}

void alVencerFailsafe(void *) {
  // Corre en la tarea de esp_timer: corta aunque el lazo de control se cuelgue.
  bajarStby();
  failsafeVencido = true;
}

void armarFailsafe(uint32_t ms) {
  failsafeVencido = false;
  esp_timer_stop(failsafe);
  esp_timer_start_once(failsafe, (uint64_t)ms * 1000ULL);
}

}  // namespace

void motoresParar() {
  motoresAbortar = true;
  bajarStby();
}

void motoresInit() {
  pinMode(PIN_STBY, OUTPUT);
  digitalWrite(PIN_STBY, LOW);
  for (uint8_t m = 0; m < 2; m++) {
    pinMode(PIN_IN1[m], OUTPUT);
    pinMode(PIN_IN2[m], OUTPUT);
    fijarSentido(m, LIBRE);
    pwmConfigurar(m);
    pwmEscribir(m, 0);
  }
  pwmHzActual = ajustesMotor.pwmHz;
  esp_timer_create_args_t args = {};
  args.callback = alVencerFailsafe;
  args.name = "failsafe_motores";
  esp_timer_create(&args, &failsafe);

  const esp_reset_reason_t rr = esp_reset_reason();
  reinicioEnMovimiento = (rr != ESP_RST_POWERON) && (marcaMovimiento == MARCA_MOVIENDO);
  marcaMovimiento = 0;
}

bool reinicioDuranteMovimiento() { return reinicioEnMovimiento; }

void motoresApagar() {
  digitalWrite(PIN_STBY, LOW);
  for (uint8_t m = 0; m < 2; m++) {
    pwmEscribir(m, 0);
    fijarSentido(m, LIBRE);
  }
  if (failsafe) esp_timer_stop(failsafe);
}

void motoresAplicarAjustes() {
  if (ajustesMotor.pwmHz == pwmHzActual) return;
  motoresApagar();
  for (uint8_t m = 0; m < 2; m++) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    ledcDetach(PIN_PWM[m]);
#endif
    pwmConfigurar(m);
    pwmEscribir(m, 0);
  }
  pwmHzActual = ajustesMotor.pwmHz;
}

float cicloMaximo(float vPack) {
  if (vPack < V_PACK_VALIDO) vPack = V_PACK_LLENO;
  const float c = V_MOTOR_MAX / vPack;
  return c > 1.0f ? 1.0f : c;
}

ResultadoMovimiento motoresMover(float vIzq, float vDer, uint32_t ms, bool cortarConParagolpe, uint32_t frenoMs) {
  ResultadoMovimiento r;
  r.vPackAntes = leerPackV();
  r.vPackMin = r.vPackAntes;
  r.packValido = r.vPackAntes >= V_PACK_VALIDO;
  if (motoresAbortar) {
    r.corte = proto::MOT_PARADA;
    return r;
  }
  if (r.packValido && r.vPackAntes < ajustesMotor.corteV) {
    r.corte = proto::MOT_PACK_BAJO;
    return r;
  }
  r.ciclo = cicloMaximo(r.vPackAntes);

  float v[2] = {constrain(vIzq * ajustesMotor.trim[0], -1.0f, 1.0f), constrain(vDer * ajustesMotor.trim[1], -1.0f, 1.0f)};
  for (uint8_t m = 0; m < 2; m++) {
    pwmEscribir(m, 0);
    fijarSentido(m, sentidoDe(m, v[m]));
    r.pwmMil[m] = (int16_t)lroundf(v[m] * r.ciclo * 1000.0f);
  }

  marcaMovimiento = MARCA_MOVIENDO;
  armarFailsafe(ms + 300);
  digitalWrite(PIN_STBY, HIGH);

  float vFiltrada = r.vPackAntes;
  const uint32_t t0 = millis();
  uint32_t ultimoAdc = 0;
  while (true) {
    const uint32_t t = millis() - t0;
    if (t >= ms) {
      r.completo = true;
      break;
    }
    const float k = t < ajustesMotor.rampaMs ? (float)t / ajustesMotor.rampaMs : 1.0f;
    for (uint8_t m = 0; m < 2; m++) pwmEscribir(m, (uint32_t)(fabsf(v[m]) * k * r.ciclo * PWM_MAX + 0.5f));

    const uint8_t pg = paragolpesBits();
    r.paragolpes |= pg;
    if (motoresAbortar) {
      r.corte = proto::MOT_PARADA;
      break;
    }
    if (failsafeVencido) {
      r.corte = proto::MOT_FAILSAFE;
      break;
    }
    if (cortarConParagolpe && pg) {
      r.corte = proto::MOT_PARAGOLPE_CORTE;
      break;
    }
    if (t - ultimoAdc >= 20) {
      // Promedio móvil: con PWM en marcha una muestra suelta trae ruido.
      vFiltrada = 0.7f * vFiltrada + 0.3f * leerPackV(4);
      if (vFiltrada < r.vPackMin) r.vPackMin = vFiltrada;
      ultimoAdc = t;
    }
    delay(1);
  }
  r.ms = millis() - t0;

  // Freno corto y después se suelta el driver. Con una parada no se frena: STBY ya está en 0.
  const uint32_t tf = millis();
  if (!motoresAbortar && frenoMs > 0) {
    for (uint8_t m = 0; m < 2; m++) {
      fijarSentido(m, FRENO);
      pwmEscribir(m, 0);
    }
    while (millis() - tf < frenoMs) {
      r.paragolpes |= paragolpesBits();
      delay(2);
    }
  }
  motoresApagar();
  r.msFreno = millis() - tf;
  marcaMovimiento = 0;
  return r;
}
