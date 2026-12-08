// Driver TB6612FNG: dos motores de continua sin encoders.
#pragma once
#include <Arduino.h>

enum Motor : uint8_t { MOTOR_IZQ = 0, MOTOR_DER = 1 };

struct ResultadoMovimiento {
  bool completo = false;       // llegó a la duración pedida
  const char *motivo = "ok";   // por qué se cortó
  bool packValido = false;     // la lectura del pack es creíble (>= 5 V)
  float vPackAntes = 0;
  float vPackMin = 0;          // mínimo durante el movimiento
  float ciclo = 0;             // fracción de PWM equivalente a 6 V
  uint32_t ms = 0;             // duración real
};

// Configuración en RAM (consola.cpp la guarda en NVS).
extern bool invertir[2];   // invierte el sentido de un motor en firmware
extern float velFrac;      // velocidad de las pruebas, fracción del techo de 6 V
extern uint32_t pwmHz;

void motoresInit();        // STBY en 0 lo antes posible
void motoresApagar();      // PWM en 0, sentido en 0 y STBY en 0
void motoresCambiarFrecuencia(uint32_t hz);

// Fracción de PWM que da 6 V medios con el pack medido. Sin lectura válida
// asume el pack lleno, que es el caso con menos ciclo útil.
float cicloMaximo(float vPack);

// vIzq y vDer en [-1, 1], como fracción del techo de 6 V; + es adelante.
// Rampa de arranque, freno corto al final y temporizador de seguridad.
// Se corta con el pulsador de parada, un paragolpe nuevo o cualquier tecla.
ResultadoMovimiento motoresMover(float vIzq, float vDer, uint32_t ms);

// Sube el PWM de un motor de 0 al techo de 6 V en ~7,5 s. Devuelve la fracción
// del techo a la que se presionó Enter (la rueda empezó a girar), o -1.
float motoresBarrido(Motor m, ResultadoMovimiento &r);

// Queda en un valor conocido mientras hay un movimiento en curso: si al arrancar
// sigue ahí, el reinicio ocurrió con los motores en marcha.
bool reinicioDuranteMovimiento();
