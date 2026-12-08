// Pruebas de hardware: comandos sueltos y prueba guiada con resumen.
#pragma once
#include <Arduino.h>

#include "motores.h"

void imprimirBanner();
void imprimirMenu();

// Comandos sueltos
void cmdInfo();
void cmdBateria();
void cmdCalibrar(float vMultimetro);
void cmdSonar(int n);
void cmdSonarVivo();
void cmdEntradasVivo();
void cmdMover(const char *nombre, float vIzq, float vDer, uint32_t ms);
void cmdPrimitiva(const char *codigo);
void cmdZona(Motor m);

// Prueba guiada: cada parte marca sus ítems en el resumen.
void resumenReset();
void imprimirResumen();
void guiaBateria();
void guiaSonar();
void guiaEntradas();
void guiaMotores();
void guiaTodo();
