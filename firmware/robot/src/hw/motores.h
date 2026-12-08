// Driver TB6612FNG: dos motores de continua sin encoders. Basado en prueba_hw (probado el 7/12/2026).
#pragma once
#include <Arduino.h>

struct AjustesMotor {
  bool invertir[2] = {false, false};  // invierte el sentido de un motor en firmware
  float trim[2] = {1.0f, 1.0f};       // corrige la diferencia entre motores (multiplica el PWM)
  uint32_t pwmHz = 20000;
  uint32_t rampaMs = 100;             // arranque suave para no patinar
  float corteV = 6.6f;                // pack por debajo: no se habilitan los motores
};
extern AjustesMotor ajustesMotor;

struct ResultadoMovimiento {
  bool completo = false;    // llegó a la duración pedida
  uint8_t corte = 0;        // proto::Motivo si se cortó antes
  bool packValido = false;  // la lectura del pack es creíble (>= 5 V)
  float vPackAntes = 0;
  float vPackMin = 0;       // mínimo durante el movimiento
  float ciclo = 0;          // fracción de PWM equivalente a 6 V
  int16_t pwmMil[2] = {0, 0};  // PWM aplicado en régimen, milésimos con signo
  uint32_t ms = 0;          // duración real con motores
  uint32_t msFreno = 0;
  uint8_t paragolpes = 0;   // bit0/bit1: tocó durante el movimiento o el freno
};

// La parada que viene de la red (UDP o HTTP): baja STBY en el acto, desde cualquier tarea.
extern volatile bool motoresAbortar;
void motoresParar();

void motoresInit();      // STBY en 0 lo antes posible
void motoresApagar();    // PWM en 0, sentido en 0 y STBY en 0
void motoresAplicarAjustes();  // después de cambiar ajustesMotor (frecuencia del PWM)

// Fracción de PWM que da 6 V medios con el pack medido. Sin lectura válida asume el pack lleno.
float cicloMaximo(float vPack);

// vIzq y vDer en [-1, 1], como fracción del techo de 6 V; + es adelante. Rampa de arranque, freno corto al
// final y temporizador de seguridad. Se corta con motoresParar(), con el temporizador y, si
// cortarConParagolpe, con un paragolpe que se presione durante el movimiento.
ResultadoMovimiento motoresMover(float vIzq, float vDer, uint32_t ms, bool cortarConParagolpe, uint32_t frenoMs);

// Si el reinicio anterior ocurrió con los motores en marcha.
bool reinicioDuranteMovimiento();
