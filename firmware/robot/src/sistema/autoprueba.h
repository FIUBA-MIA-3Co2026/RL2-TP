// Autoprueba (plan, 12.2 y 13.5): corre los vectores dorados del paquete por toda la cadena (estimador,
// memoria, observación, máscara y red) con los parámetros del paquete. Tolera 1e-4 en los logits y 2e-5 en
// las poses, la memoria y la observación; las edades, la máscara y la acción tienen que ser idénticas.
#pragma once
#include <Arduino.h>

#include "paquete.h"

struct ResultadoAutoprueba {
  bool corrida = false;  // false: no había paquete
  bool ok = false;
  uint32_t episodios = 0, pasos = 0;
  float difLogits = 0, difObs = 0, difPose = 0, difMem = 0;
  uint32_t ms = 0;
  char detalle[160] = "sin paquete";
};

ResultadoAutoprueba correrAutoprueba(const Paquete &paq, PoliticaMLP &mlp);
