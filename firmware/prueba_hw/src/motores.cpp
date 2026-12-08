#include "motores.h"

#include <esp_arduino_version.h>
#include <esp_attr.h>
#include <esp_timer.h>

#include "entradas.h"
#include "hw.h"

bool invertir[2] = {false, false};
float velFrac = 0.6f;
uint32_t pwmHz = PWM_HZ_DEF;

namespace {

constexpr uint32_t RAMPA_MS = 100;   // arranque suave para no patinar
constexpr uint32_t FRENO_MS = 120;   // freno corto antes de soltar el driver
constexpr uint32_t MARCA_MOVIENDO = 0xA5A5F00Du;

const uint8_t PIN_PWM[2] = {PIN_PWMA, PIN_PWMB};
const uint8_t PIN_IN1[2] = {PIN_AIN1, PIN_BIN1};
const uint8_t PIN_IN2[2] = {PIN_AIN2, PIN_BIN2};

RTC_NOINIT_ATTR uint32_t marcaMovimiento;
bool reinicioEnMovimiento = false;

esp_timer_handle_t failsafe = nullptr;
volatile bool failsafeVencido = false;

// --- PWM compatible con Arduino-ESP32 2.x (canales) y 3.x (pines) ---
void pwmConfigurar(uint8_t m) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  ledcAttach(PIN_PWM[m], pwmHz, PWM_BITS);
#else
  ledcSetup(m, pwmHz, PWM_BITS);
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
  // TB6612FNG: IN1=1 IN2=0 gira en un sentido, IN1=0 IN2=1 en el otro,
  // 1/1 es freno corto y 0/0 deja el motor libre.
  const bool in1 = (s == ADELANTE || s == FRENO);
  const bool in2 = (s == ATRAS || s == FRENO);
  digitalWrite(PIN_IN1[m], in1 ? HIGH : LOW);
  digitalWrite(PIN_IN2[m], in2 ? HIGH : LOW);
}

Sentido sentidoDe(uint8_t m, float v) {
  if (v == 0) return LIBRE;
  bool adelante = v > 0;
  if (invertir[m]) adelante = !adelante;
  return adelante ? ADELANTE : ATRAS;
}

void alVencerFailsafe(void *) {
  // Corre en la tarea de esp_timer: corta aunque el lazo principal se cuelgue.
  digitalWrite(PIN_STBY, LOW);
  failsafeVencido = true;
}

void armarFailsafe(uint32_t ms) {
  failsafeVencido = false;
  esp_timer_stop(failsafe);
  esp_timer_start_once(failsafe, (uint64_t)ms * 1000ULL);
}

void descartarEntrada() {
  delay(20);
  while (Serial.available()) Serial.read();
}

// Revisa todo lo que corta un movimiento. Devuelve el motivo, o nullptr.
const char *motivoDeCorte(const bool swAlInicio[2]) {
  if (paradaDisparada || presionado(PARADA)) return "pulsador de parada";
  if (!swAlInicio[0] && presionado(SW_IZQ)) return "paragolpe izquierdo";
  if (!swAlInicio[1] && presionado(SW_DER)) return "paragolpe derecho";
  if (failsafeVencido) return "temporizador de seguridad";
  if (Serial.available()) return "tecla (parada manual)";
  return nullptr;
}

// Promedio móvil de la tensión del pack: con PWM en marcha una muestra suelta
// trae ruido, y tomar el mínimo de muestras crudas exageraría la caída.
float vPackFiltrada = 0;

void seguirPack(ResultadoMovimiento &r) {
  vPackFiltrada = 0.7f * vPackFiltrada + 0.3f * leerPackV(4);
  if (vPackFiltrada < r.vPackMin) r.vPackMin = vPackFiltrada;
}

bool prepararMovimiento(ResultadoMovimiento &r, bool swAlInicio[2]) {
  r.vPackAntes = leerPackV();
  r.vPackMin = r.vPackAntes;
  vPackFiltrada = r.vPackAntes;
  r.packValido = r.vPackAntes >= V_PACK_VALIDO;
  if (presionado(PARADA)) {
    r.motivo = "el pulsador de parada está presionado";
    return false;
  }
  if (r.packValido && r.vPackAntes < V_PACK_CORTE) {
    r.motivo = "pack por debajo de 6,6 V: cargar antes de seguir";
    return false;
  }
  r.ciclo = cicloMaximo(r.vPackAntes);
  swAlInicio[0] = presionado(SW_IZQ);
  swAlInicio[1] = presionado(SW_DER);
  // El resto del Enter que lanzó la prueba no tiene que cortarla.
  descartarEntrada();
  paradaDisparada = false;
  return true;
}

void terminarMovimiento(bool frenar) {
  if (frenar && !paradaDisparada) {
    for (uint8_t m = 0; m < 2; m++) {
      fijarSentido(m, FRENO);
      pwmEscribir(m, 0);
    }
    delay(FRENO_MS);
  }
  motoresApagar();
  marcaMovimiento = 0;
}

}  // namespace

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

void motoresCambiarFrecuencia(uint32_t hz) {
  motoresApagar();
  pwmHz = hz;
  for (uint8_t m = 0; m < 2; m++) {
#if ESP_ARDUINO_VERSION_MAJOR >= 3
    ledcDetach(PIN_PWM[m]);
#endif
    pwmConfigurar(m);
    pwmEscribir(m, 0);
  }
}

float cicloMaximo(float vPack) {
  if (vPack < V_PACK_VALIDO) vPack = V_PACK_LLENO;
  const float c = V_MOTOR_MAX / vPack;
  return c > 1.0f ? 1.0f : c;
}

ResultadoMovimiento motoresMover(float vIzq, float vDer, uint32_t ms) {
  ResultadoMovimiento r;
  bool swAlInicio[2];
  if (!prepararMovimiento(r, swAlInicio)) return r;

  const float v[2] = {constrain(vIzq, -1.0f, 1.0f), constrain(vDer, -1.0f, 1.0f)};
  for (uint8_t m = 0; m < 2; m++) {
    pwmEscribir(m, 0);
    fijarSentido(m, sentidoDe(m, v[m]));
  }

  marcaMovimiento = MARCA_MOVIENDO;
  armarFailsafe(ms + 300);
  digitalWrite(PIN_STBY, HIGH);

  const uint32_t t0 = millis();
  uint32_t ultimoAdc = 0;
  while (true) {
    const uint32_t t = millis() - t0;
    if (t >= ms) {
      r.completo = true;
      break;
    }
    const float k = t < RAMPA_MS ? (float)t / RAMPA_MS : 1.0f;
    for (uint8_t m = 0; m < 2; m++)
      pwmEscribir(m, (uint32_t)(fabsf(v[m]) * k * r.ciclo * PWM_MAX + 0.5f));

    if (const char *motivo = motivoDeCorte(swAlInicio)) {
      r.motivo = motivo;
      break;
    }
    if (t - ultimoAdc >= 20) {
      seguirPack(r);
      ultimoAdc = t;
    }
    delay(2);
  }
  r.ms = millis() - t0;
  terminarMovimiento(true);
  if (!r.completo) descartarEntrada();
  return r;
}

float motoresBarrido(Motor m, ResultadoMovimiento &r) {
  r = ResultadoMovimiento();
  bool swAlInicio[2];
  if (!prepararMovimiento(r, swAlInicio)) return -1;

  constexpr uint32_t PASO_MS = 150;
  constexpr int PASOS = 50;  // de 2 % en 2 % hasta el 100 % del techo
  const uint8_t otro = 1 - m;
  pwmEscribir(otro, 0);
  fijarSentido(otro, LIBRE);
  pwmEscribir(m, 0);
  fijarSentido(m, sentidoDe(m, 1.0f));

  marcaMovimiento = MARCA_MOVIENDO;
  armarFailsafe(PASOS * PASO_MS + 1000);
  digitalWrite(PIN_STBY, HIGH);

  const uint32_t t0 = millis();
  float frac = -1;
  r.motivo = "llegó al 100 % sin aviso";
  for (int i = 1; i <= PASOS; i++) {
    const float f = i / (float)PASOS;
    pwmEscribir(m, (uint32_t)(f * r.ciclo * PWM_MAX + 0.5f));
    const uint32_t tPaso = millis();
    const char *motivo = nullptr;
    while (millis() - tPaso < PASO_MS && !(motivo = motivoDeCorte(swAlInicio))) delay(2);
    if (motivo) {
      // Una tecla es la respuesta esperada: marca el arranque de la rueda.
      if (strncmp(motivo, "tecla", 5) == 0) {
        frac = f;
        r.completo = true;
        r.motivo = "ok";
      } else {
        r.motivo = motivo;
      }
      break;
    }
    seguirPack(r);
  }
  r.ms = millis() - t0;
  terminarMovimiento(true);
  descartarEntrada();
  return frac;
}
