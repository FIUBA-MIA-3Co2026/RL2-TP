#include "http.h"

#include <LittleFS.h>
#include <Update.h>
#include <WebServer.h>
#include <mbedtls/sha256.h>

#include "almacen.h"
#include "config.h"
#include "entradas.h"
#include "motores.h"
#include "ota.h"
#include "red.h"
#include "secretos.h"
#include "sistema.h"
#include "telemetria.h"

namespace {

WebServer server(80);

// Una subida en curso (/ota o /politica). WebServer atiende de a un pedido por vez.
struct Subida {
  bool tomoEstado = false;
  bool activa = false;
  bool ok = false;
  String error;
  size_t bytes = 0;
  mbedtls_sha256_context sha;
  String shaEsperado;
  File archivo;
} subida;

bool claveOk() {
  const String c = server.header("X-Clave");
  const size_t n = strlen(OTA_PASSWORD);
  if (c.length() != n) return false;
  uint8_t dif = 0;  // comparación en tiempo constante
  for (size_t i = 0; i < n; i++) dif |= (uint8_t)c[i] ^ (uint8_t)OTA_PASSWORD[i];
  return dif == 0;
}

void enviarJson(int codigo, const String &cuerpo) { server.send(codigo, "application/json; charset=utf-8", cuerpo); }

String jsonTexto(const String &s) {
  String r = "\"";
  for (size_t i = 0; i < s.length(); i++) {
    const char c = s[i];
    if (c == '"' || c == '\\') r += '\\';
    if ((uint8_t)c >= 0x20) r += c;
  }
  return r + "\"";
}

void responderError(int codigo, const String &msg) { enviarJson(codigo, "{\"ok\":false,\"error\":" + jsonTexto(msg) + "}"); }

// Para los cambios: clave correcta y robot en REPOSO.
bool permitido(bool exigirReposo = true) {
  if (!claveOk()) {
    responderError(401, "falta la clave (X-Clave) o es incorrecta");
    return false;
  }
  pcContactada = true;
  if (exigirReposo && sis.estado != proto::E_REPOSO) {
    responderError(409, String("el robot no está en REPOSO (") + nombreEstado(sis.estado) + ")");
    return false;
  }
  return true;
}

String motivoReinicio() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "encendido";
    case ESP_RST_SW: return "por software";
    case ESP_RST_PANIC: return "falla (panic)";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "watchdog";
    case ESP_RST_BROWNOUT: return "baja tension (brownout)";
    case ESP_RST_DEEPSLEEP: return "deep sleep";
    default: return String("otro (") + (int)esp_reset_reason() + ")";
  }
}

void hEstado() {
  if (claveOk()) pcContactada = true;  // la PC habló con este firmware (confirmación de la OTA)
  const uint8_t pg = paragolpesBits();
  String s = "{\"nombre\":" + jsonTexto(cfg.nombre) + ",\"version\":" + jsonTexto(versionFirmware()) +
             ",\"estado\":\"" + nombreEstado(sis.estado) + "\",\"modo\":\"" + nombreModo(sis.modo) +
             "\",\"motivo\":\"" + nombreMotivo(sis.motivo) + "\",\"episodio\":" + String(sis.episodio) +
             ",\"paso\":" + String(sis.paso) + ",\"ip\":\"" + redIp() + "\",\"rssi\":" + String(redRssi()) +
             ",\"pc\":\"" + redPcTexto() + "\",\"ms_desde_latido\":" +
             (redMsDesdeLatido() == UINT32_MAX ? String("null") : String(redMsDesdeLatido())) +
             ",\"uptime_ms\":" + String(millis()) + ",\"v_pack\":" + String(sis.vPack, 2) +
             ",\"paragolpes\":[" + ((pg & 1) ? "true" : "false") + "," + ((pg & 2) ? "true" : "false") + "]" +
             ",\"sonar_m\":" + (isnan(sis.ultimoSonarM) ? String("null") : String(sis.ultimoSonarM, 3)) +
             ",\"reinicio\":{\"motivo\":\"" + motivoReinicio() + "\",\"con_motores_en_marcha\":" +
             (sis.reinicioEnMovimiento ? "true" : "false") + "}" + ",\"paquete\":" + almacenJson() +
             ",\"ota\":" + otaJson() + ",\"memoria\":{\"heap\":" + String(ESP.getFreeHeap()) +
             ",\"psram\":" + String(ESP.getFreePsram()) + "}}";
  enviarJson(200, s);
}

void hConfigGet() { server.send(200, "text/plain; charset=utf-8", configTexto()); }

void hConfigPut() {
  if (!permitido()) return;
  String error;
  if (!configAplicar(server.arg("plain").c_str(), error)) return responderError(400, error);
  if (!configGuardar()) return responderError(500, "no se pudo guardar en LittleFS");
  enviarJson(200, "{\"ok\":true}");
}

void hPoliticaGet() { enviarJson(200, almacenJson()); }

// --- subidas ---
void empezarSubida(bool esOta) {
  subida.activa = false;
  subida.ok = false;
  subida.error = "";
  subida.bytes = 0;
  subida.tomoEstado = false;
  if (!claveOk()) {
    subida.error = "falta la clave (X-Clave) o es incorrecta";
    return;
  }
  pcContactada = true;
  if (!cambiarEstado(proto::E_REPOSO, proto::E_ACTUALIZANDO)) {
    subida.error = String("el robot no está en REPOSO (") + nombreEstado(sis.estado) + ")";
    return;
  }
  subida.tomoEstado = true;
  motoresApagar();
  if (esOta) {
    if (otaAPrueba()) {
      subida.error = "el firmware actual todavía no se confirmó";
      return;
    }
    subida.shaEsperado = server.header("X-SHA256");
    subida.shaEsperado.toLowerCase();
    if (subida.shaEsperado.length() != 64) {
      subida.error = "falta X-SHA256";
      return;
    }
    const size_t tam = server.header("X-Tamano").toInt();
    if (!Update.begin(tam ? tam : UPDATE_SIZE_UNKNOWN, U_FLASH)) {
      subida.error = String("Update.begin: ") + Update.errorString();
      return;
    }
  } else {
    LittleFS.remove(RUTA_NUEVA);
    subida.archivo = LittleFS.open(RUTA_NUEVA, "w");
    if (!subida.archivo) {
      subida.error = "no se pudo abrir /pol/nueva.pol";
      return;
    }
  }
  mbedtls_sha256_init(&subida.sha);
  mbedtls_sha256_starts_ret(&subida.sha, 0);
  subida.activa = true;
}

void recibir(bool esOta) {
  HTTPUpload &up = server.upload();
  if (up.status == UPLOAD_FILE_START) {
    empezarSubida(esOta);
  } else if (up.status == UPLOAD_FILE_WRITE) {
    if (!subida.activa || subida.error.length()) return;
    const size_t escritos = esOta ? Update.write(up.buf, up.currentSize) : subida.archivo.write(up.buf, up.currentSize);
    if (escritos != up.currentSize) {
      subida.error = esOta ? String("Update.write: ") + Update.errorString() : String("LittleFS lleno");
      return;
    }
    mbedtls_sha256_update_ret(&subida.sha, up.buf, up.currentSize);
    subida.bytes += up.currentSize;
  } else if (up.status == UPLOAD_FILE_END) {
    if (!subida.activa) return;
    uint8_t h[32];
    char hx[65];
    mbedtls_sha256_finish_ret(&subida.sha, h);
    mbedtls_sha256_free(&subida.sha);
    hex(h, 32, hx);
    subida.activa = false;
    if (esOta) {
      if (subida.error.length()) {
        Update.abort();
      } else if (subida.shaEsperado != hx) {
        Update.abort();
        subida.error = String("el SHA-256 no coincide: llegó ") + hx;
      } else if (!Update.end(true)) {
        subida.error = String("Update.end: ") + Update.errorString();
      } else {
        subida.ok = true;
      }
    } else {
      subida.archivo.close();
      subida.ok = subida.error.length() == 0;
    }
  } else if (up.status == UPLOAD_FILE_ABORTED) {
    if (esOta) Update.abort();
    if (!esOta && subida.archivo) subida.archivo.close();
    subida.activa = false;
    subida.error = "subida cortada";
  }
}

void terminarSubida() {
  if (subida.tomoEstado) cambiarEstado(proto::E_ACTUALIZANDO, proto::E_REPOSO);
  subida.tomoEstado = false;
}

void hOtaFin() {
  if (!subida.ok) {
    responderError(subida.error.startsWith("falta la clave") ? 401 : 400, subida.error.length() ? subida.error : "no llegó ningún archivo");
    terminarSubida();
    return;
  }
  enviarJson(200, "{\"ok\":true,\"bytes\":" + String(subida.bytes) + ",\"mensaje\":\"firmware escrito; reinicio a prueba\"}");
  delay(500);
  ESP.restart();
}

void hPoliticaFin() {
  if (!subida.ok) {
    responderError(subida.error.startsWith("falta la clave") ? 401 : 400, subida.error.length() ? subida.error : "no llegó ningún archivo");
    terminarSubida();
    return;
  }
  String msg;
  const bool ok = almacenInstalarNueva(msg);
  terminarSubida();
  enviarJson(ok ? 200 : 400, String("{\"ok\":") + (ok ? "true" : "false") + ",\"mensaje\":" + jsonTexto(msg) +
                                 ",\"paquete\":" + almacenJson() + "}");
}

void hPoliticaRevertir() {
  if (!permitido()) return;
  if (!cambiarEstado(proto::E_REPOSO, proto::E_ACTUALIZANDO)) return responderError(409, "ocupado");
  String msg;
  const bool ok = almacenRevertir(msg);
  cambiarEstado(proto::E_ACTUALIZANDO, proto::E_REPOSO);
  enviarJson(ok ? 200 : 400, String("{\"ok\":") + (ok ? "true" : "false") + ",\"mensaje\":" + jsonTexto(msg) +
                                 ",\"paquete\":" + almacenJson() + "}");
}

void hLog() {
  const size_t n = telemetriaCantidad();
  proto::Telemetria *buf = n ? (proto::Telemetria *)ps_malloc(n * sizeof(proto::Telemetria)) : nullptr;
  const size_t k = buf ? telemetriaCopiar(buf, n) : 0;
  server.setContentLength(k * sizeof(proto::Telemetria));
  server.send(200, "application/octet-stream", "");
  if (k) server.sendContent((const char *)buf, k * sizeof(proto::Telemetria));
  free(buf);
}

void hParar() {
  motoresParar();
  proto::Comando c;
  memset(&c, 0, sizeof(c));
  c.cmd = proto::CMD_PARAR;
  encolarComando(c, ORIGEN_HTTP);
  enviarJson(200, "{\"ok\":true,\"mensaje\":\"parado\"}");
}

void hReiniciar() {
  if (!permitido()) return;
  enviarJson(200, "{\"ok\":true}");
  delay(300);
  ESP.restart();
}

}  // namespace

void httpInit() {
  const char *cabeceras[] = {"X-Clave", "X-SHA256", "X-Tamano"};
  server.collectHeaders(cabeceras, 3);
  server.on("/estado", HTTP_GET, hEstado);
  server.on("/config", HTTP_GET, hConfigGet);
  server.on("/config", HTTP_PUT, hConfigPut);
  server.on("/politica", HTTP_GET, hPoliticaGet);
  server.on("/politica", HTTP_POST, hPoliticaFin, []() { recibir(false); });
  server.on("/politica/revertir", HTTP_POST, hPoliticaRevertir);
  server.on("/ota", HTTP_POST, hOtaFin, []() { recibir(true); });
  server.on("/log", HTTP_GET, hLog);
  server.on("/parar", HTTP_POST, hParar);
  server.on("/reiniciar", HTTP_POST, hReiniciar);
  server.onNotFound([]() { responderError(404, "no existe"); });
  server.begin();
}

void httpAtender() { server.handleClient(); }
