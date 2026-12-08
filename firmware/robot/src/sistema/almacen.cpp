#include "almacen.h"

#include <LittleFS.h>

Paquete *paqActivo = nullptr;
PoliticaMLP mlpActiva;
ResultadoAutoprueba apActiva;

namespace {

String jsonTexto(const char *s) {
  String r = "\"";
  for (const char *p = s; *p; p++) {
    if (*p == '"' || *p == '\\') r += '\\';
    if ((uint8_t)*p >= 0x20) r += *p;
  }
  return r + "\"";
}

// Carga un archivo como paquete y corre su autoprueba con una red de prueba. No toca la activa.
bool probar(const char *ruta, Paquete *&paq, PoliticaMLP &mlp, ResultadoAutoprueba &ap, String &msg) {
  paq = new Paquete();
  if (!paq->cargar(ruta)) {
    msg = String("paquete rechazado: ") + paq->error;
    delete paq;
    paq = nullptr;
    return false;
  }
  ap = correrAutoprueba(*paq, mlp);
  if (!ap.ok) {
    msg = String("autoprueba: ") + ap.detalle;
    return false;
  }
  msg = String("paquete ") + paq->id + ": " + ap.detalle;
  return true;
}

}  // namespace

bool almacenInit() {
  if (!LittleFS.begin(true)) return false;
  if (!LittleFS.exists("/pol")) LittleFS.mkdir("/pol");
  return true;
}

void almacenCargarActiva() {
  mlpActiva.vaciar();
  delete paqActivo;
  paqActivo = nullptr;
  apActiva = ResultadoAutoprueba();
  if (!LittleFS.exists(RUTA_ACTIVA)) return;
  Paquete *p = nullptr;
  String msg;
  probar(RUTA_ACTIVA, p, mlpActiva, apActiva, msg);
  paqActivo = p;  // aunque falle la autoprueba, queda cargado para informar qué es
  if (!apActiva.ok) mlpActiva.vaciar();
  Serial.printf("politica: %s\n", msg.c_str());
}

bool almacenInstalarNueva(String &msg) {
  Paquete *nuevo = nullptr;
  PoliticaMLP prueba;
  ResultadoAutoprueba ap;
  if (!probar(RUTA_NUEVA, nuevo, prueba, ap, msg)) {
    delete nuevo;
    LittleFS.remove(RUTA_NUEVA);
    return false;
  }
  if (paqActivo && strcmp(paqActivo->sha, nuevo->sha) == 0) {
    delete nuevo;
    LittleFS.remove(RUTA_NUEVA);
    msg = String("el paquete ") + paqActivo->id + " ya es el activo";
    return true;
  }
  LittleFS.remove(RUTA_ANTERIOR);
  if (LittleFS.exists(RUTA_ACTIVA)) LittleFS.rename(RUTA_ACTIVA, RUTA_ANTERIOR);
  LittleFS.rename(RUTA_NUEVA, RUTA_ACTIVA);
  mlpActiva.vaciar();
  delete paqActivo;
  paqActivo = nuevo;
  apActiva = ap;
  char err[100];
  mlpActiva.configurar(paqActivo->capas, paqActivo->nCapas, err, sizeof(err));
  return true;
}

bool almacenRevertir(String &msg) {
  if (!LittleFS.exists(RUTA_ANTERIOR)) {
    msg = "no hay paquete anterior";
    return false;
  }
  LittleFS.remove(RUTA_NUEVA);
  LittleFS.rename(RUTA_ANTERIOR, RUTA_NUEVA);
  return almacenInstalarNueva(msg);
}

bool politicaHabilitada() { return paqActivo && apActiva.ok && mlpActiva.lista(); }

String almacenJson() {
  String s = "{\"hay\":" + String(paqActivo ? "true" : "false");
  if (paqActivo) {
    s += ",\"id\":" + jsonTexto(paqActivo->id) + ",\"sha256\":" + jsonTexto(paqActivo->sha) +
         ",\"params_hash\":" + jsonTexto(paqActivo->paramsHash) + ",\"motor\":" + jsonTexto(paqActivo->motor) +
         ",\"nivel\":\"" + (paqActivo->params.usaParagolpes ? "H1" : "H0") + "\"" +
         ",\"identidad\":" + (paqActivo->identidad.length() ? paqActivo->identidad : String("{}"));
  }
  s += ",\"autoprueba\":{\"corrida\":" + String(apActiva.corrida ? "true" : "false") +
       ",\"ok\":" + String(apActiva.ok ? "true" : "false") + ",\"pasos\":" + String(apActiva.pasos) +
       ",\"dif_logits\":" + String(apActiva.difLogits, 8) + ",\"ms\":" + String(apActiva.ms) +
       ",\"detalle\":" + jsonTexto(apActiva.detalle) + "}";
  s += ",\"anterior\":" + String(LittleFS.exists(RUTA_ANTERIOR) ? "true" : "false") + "}";
  return s;
}
