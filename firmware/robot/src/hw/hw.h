// Mapa de pines y constantes eléctricas del robot.
// Fuente: "Plan de navegación del robot", sección 5.3 (Conexionado) y apéndice A. Igual que firmware/prueba_hw.
// Placa: ESP32-S3 DevKitC-1 N16R8. No usar: 35-37 (PSRAM octal), 0/3/45/46
// (arranque), 19/20 (USB nativo), 43/44 (UART0) ni el del LED RGB (38 o 48).
#pragma once
#include <Arduino.h>

// --- TB6612FNG, lado 1 del módulo en orden (pines 4 a 10 de J1) ---
constexpr uint8_t PIN_PWMA = 4;   // PWM del motor izquierdo (canal A)
constexpr uint8_t PIN_AIN2 = 5;   // sentido del motor izquierdo
constexpr uint8_t PIN_AIN1 = 6;   // sentido del motor izquierdo
constexpr uint8_t PIN_STBY = 7;   // habilitación del driver; 10 kohm a GND
constexpr uint8_t PIN_BIN1 = 15;  // sentido del motor derecho
constexpr uint8_t PIN_BIN2 = 16;  // sentido del motor derecho
constexpr uint8_t PIN_PWMB = 17;  // PWM del motor derecho (canal B)

// --- HC-SR04 ---
constexpr uint8_t PIN_TRIG = 18;
constexpr uint8_t PIN_ECHO = 8;   // por el divisor 1k / 2k: el eco es de 5 V

// --- Batería y entradas (contactos a GND, pull-up interno) ---
constexpr uint8_t PIN_VBAT   = 10;  // ADC1_CH9; divisor 100k / 33k con 100 nF
constexpr uint8_t PIN_SW_IZQ = 11;  // final de carrera / paragolpe izquierdo (H1)
constexpr uint8_t PIN_SW_DER = 12;  // final de carrera / paragolpe derecho (H1)
constexpr uint8_t PIN_PARADA = 13;  // pulsador de parada: NO SE USA (decisión del 7/12/2026); la parada es por la PC

// --- Constantes eléctricas (apéndice A del plan) ---
constexpr float V_MOTOR_MAX  = 6.0f;  // techo de tensión media en los motores de 3-6 V
constexpr float V_PACK_CORTE = 6.6f;  // 3,3 V por celda (valor por defecto de pack.corte_v)
constexpr float V_PACK_LLENO = 8.4f;
constexpr float V_PACK_VALIDO = 5.0f; // por debajo, la lectura no es del pack
constexpr float VBAT_DIVISOR = (100.0f + 33.0f) / 33.0f;  // 4,03

constexpr uint32_t PWM_HZ_DEF = 20000;  // LEDC a 20 kHz, fuera de lo audible
constexpr uint8_t  PWM_BITS   = 10;
constexpr uint32_t PWM_MAX    = (1u << PWM_BITS) - 1;
