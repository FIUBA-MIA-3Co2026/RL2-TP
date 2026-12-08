// Paquetes de política en LittleFS (plan, 13.5): /pol/activa.pol, /pol/anterior.pol y /pol/nueva.pol.
#pragma once
#include <Arduino.h>

#include "autoprueba.h"
#include "paquete.h"

extern Paquete *paqActivo;           // nullptr si no hay paquete
extern PoliticaMLP mlpActiva;        // apunta a los pesos de paqActivo
extern ResultadoAutoprueba apActiva;

constexpr const char *RUTA_ACTIVA = "/pol/activa.pol";
constexpr const char *RUTA_ANTERIOR = "/pol/anterior.pol";
constexpr const char *RUTA_NUEVA = "/pol/nueva.pol";

bool almacenInit();                         // monta LittleFS (formatea si hace falta)
void almacenCargarActiva();                 // carga la activa y corre la autoprueba
// /pol/nueva.pol ya está escrito: lo verifica y corre la autoprueba. Si pasa, la nueva queda activa y la que
// estaba pasa a anterior. Si no, se borra la nueva y se conserva la activa. msg dice qué pasó.
bool almacenInstalarNueva(String &msg);
bool almacenRevertir(String &msg);          // vuelve a la anterior (con autoprueba)
bool politicaHabilitada();                  // hay paquete y pasó la autoprueba
String almacenJson();                       // para /estado y /politica
