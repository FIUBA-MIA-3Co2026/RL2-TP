// WiFi, mDNS y el lazo UDP con la PC (plan, 13.3 y 13.6). Todo corre en una tarea propia en el núcleo 0.
#pragma once
#include <Arduino.h>

#include "protocolo.h"

void redInit();  // WiFi en modo estación, socket UDP y la tarea de red (que además atiende HTTP y la OTA)

bool redConectada();
bool redHayPc();                        // hubo apretón de manos con una PC
uint32_t redMsDesdeLatido();            // hace cuánto llegó el último latido (UINT32_MAX si nunca)
bool redLatidoFresco(uint32_t maxMs);
String redIp();
String redPcTexto();                    // "ip:puerto" de la PC, o "-"
int redRssi();

// Completa la cabecera (marca, versión, tipo, secuencia) y lo manda a la PC. Sin PC, no manda nada.
void redEnviar(uint8_t tipo, void *msg, size_t n);
void redResponder(uint32_t seqCmd, uint8_t codigo, const char *texto);

// Pose (13.1): el pedido sale y la respuesta se busca aparte, para medir el sonar en el medio.
void redPedirPose(uint32_t episodio, uint32_t paso, uint8_t intento);
bool redTomarPose(uint32_t episodio, uint32_t paso, proto::Pose &salida);  // no bloquea
void redCancelarPose();
// Decisión en modo REMOTO
void redPedirDecision(uint32_t episodio, uint32_t paso, const float obs[proto::OBS_N], uint8_t mascara);
bool redTomarDecision(uint32_t episodio, uint32_t paso, proto::Decision &salida);
void redCancelarDecision();

// La PC le habló a este firmware (apretón de manos, o un pedido HTTP con la clave). Lo usa la confirmación OTA.
extern volatile bool pcContactada;
uint8_t flagsRobot();                   // los de proto::Anuncio
