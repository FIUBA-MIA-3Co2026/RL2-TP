// Actualización del firmware por WiFi con vuelta atrás (plan, 13.4).
//
// El gestor de arranque de Arduino-ESP32 2.0.17 tiene la vuelta atrás habilitada
// (CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE=1 en su sdkconfig). Una imagen recién cargada por OTA arranca
// "a prueba" (ESP_OTA_IMG_PENDING_VERIFY): si se reinicia sin confirmar, el gestor vuelve a la anterior.
// Este módulo la confirma cuando se cumplen las tres condiciones del plan (hardware inicializado, autoprueba
// sin falla y la PC habló con el robot) y, si a los 60 s no se cumplieron, vuelve atrás él mismo.
// Una carga por USB no queda a prueba.
#pragma once
#include <Arduino.h>

void otaInit();
void otaRevisar();      // en la tarea de red: confirma o vuelve atrás
bool otaAPrueba();      // el firmware que corre todavía no se confirmó
bool otaConfirmada();   // se confirmó en este arranque (o no hacía falta)
String otaJson();
