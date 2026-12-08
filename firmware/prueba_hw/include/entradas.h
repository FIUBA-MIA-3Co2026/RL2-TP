// Finales de carrera, pulsador de parada y tensión del pack.
#pragma once
#include <Arduino.h>

enum Entrada : uint8_t { SW_IZQ = 0, SW_DER = 1, PARADA = 2, N_ENTRADAS = 3 };

void entradasInit();

// Estado con antirrebote (muestreo a 1 kHz en un temporizador). true = presionado.
bool presionado(Entrada e);
bool presionadoCrudo(Entrada e);
const char *entradaNombre(Entrada e);
uint8_t entradaPin(Entrada e);

// Contadores desde el último entradasResetContadores().
uint32_t pulsaciones(Entrada e);    // pulsaciones ya filtradas
uint32_t flancosCrudos(Entrada e);  // cambios sin filtrar: incluye rebotes
void entradasResetContadores();

// Lo pone la interrupción del pulsador de parada, que además baja STBY en el acto.
extern volatile bool paradaDisparada;

// Tensión del pack por el divisor del GPIO 10.
extern float vbatCal;                 // corrección contra el multímetro
float leerPinVbatMv(int muestras = 16);
float leerPackV(int muestras = 16);
