// Lectura de líneas por el puerto serie, preguntas y configuración persistente.
#pragma once
#include <Arduino.h>

// Acumula lo que llega con eco; devuelve true cuando hay una línea completa.
// Una línea vacía (solo Enter) también cuenta.
bool lineaNoBloqueante(char *out, size_t n);

// Bloquea hasta una línea completa. timeoutMs = 0 espera sin límite.
bool leerLinea(char *out, size_t n, uint32_t timeoutMs = 0);

// Repite la pregunta hasta recibir uno de los caracteres de `validas`.
char preguntar(const char *texto, const char *validas);

// Espera Enter. Devuelve false si se escribió "o" (omitir).
bool esperarEnter(const char *texto);

// Lee un número. Devuelve false si la línea vino vacía o no era un número.
bool leerNumero(const char *texto, float &valor);

void cargarConfig();
void guardarConfig();
void imprimirConfig();
