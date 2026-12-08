// Paragolpes (finales de carrera) y tensión del pack. Como en prueba_hw, sin el pulsador de parada.
#pragma once
#include <Arduino.h>

enum Entrada : uint8_t { SW_IZQ = 0, SW_DER = 1, N_ENTRADAS = 2 };

void entradasInit();

// Estado con antirrebote (muestreo a 1 kHz en un temporizador). true = presionado.
bool presionado(Entrada e);
uint8_t paragolpesBits();  // bit0 izquierdo, bit1 derecho

// Tensión del pack por el divisor del GPIO 10.
extern float vbatCal;  // corrección contra el multímetro (pack.cal)
float leerPinVbatMv(int muestras = 16);
float leerPackV(int muestras = 16);
