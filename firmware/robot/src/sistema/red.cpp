#include "red.h"

#include <ESPmDNS.h>
#include <WiFi.h>
#include <lwip/sockets.h>

#include "almacen.h"
#include "config.h"
#include "entradas.h"
#include "http.h"
#include "motores.h"
#include "ota.h"
#include "secretos.h"
#include "sistema.h"

volatile bool pcContactada = false;

namespace {

constexpr uint32_t ANUNCIO_MS = 2000;   // difusión mientras no hay PC (13.3)
constexpr uint32_t ESTADO_MS = 500;
constexpr uint32_t PC_PERDIDA_MS = 5000;  // sin ningún mensaje de la PC: se vuelve a anunciar y otra PC puede tomarlo

int sock = -1;
SemaphoreHandle_t mtx = nullptr;  // el socket, la dirección de la PC y la secuencia
uint32_t seqTx = 0;

volatile bool hayPc = false;
sockaddr_in pcAddr = {};
volatile uint32_t ultLatido = 0, ultMsgPc = 0;
volatile bool huboLatido = false;
uint32_t ultSeqPc = 0;

portMUX_TYPE muxBuzon = portMUX_INITIALIZER_UNLOCKED;
struct BuzonPose {
  bool esperando = false, lleno = false;
  uint32_t ep = 0, paso = 0;
  proto::Pose m;
} buzonPose;
struct BuzonDecision {
  bool esperando = false, lleno = false;
  uint32_t ep = 0, paso = 0;
  proto::Decision m;
} buzonDec;

bool mdnsListo = false;
uint32_t ultIntentoWifi = 0, esperaWifi = 10000;
uint32_t ultAnuncio = 0, ultEstado = 0;

void llenarCabecera(void *msg, uint8_t tipo) {
  auto *c = (proto::Cabecera *)msg;
  c->marca[0] = 'R';
  c->marca[1] = 'L';
  c->version = proto::VERSION;
  c->tipo = tipo;
  c->seq = ++seqTx;
}

void enviarA(const sockaddr_in &dest, uint8_t tipo, void *msg, size_t n) {
  if (sock < 0) return;
  xSemaphoreTake(mtx, portMAX_DELAY);
  llenarCabecera(msg, tipo);
  sendto(sock, msg, n, 0, (const sockaddr *)&dest, sizeof(dest));
  xSemaphoreGive(mtx);
}

void armarAnuncio(proto::Anuncio &a) {
  memset(&a, 0, sizeof(a));
  strlcpy(a.nombre, cfg.nombre, sizeof(a.nombre));
  strlcpy(a.version_fw, versionFirmware().c_str(), sizeof(a.version_fw));
  if (paqActivo) {
    strlcpy(a.paquete_id, paqActivo->id, sizeof(a.paquete_id));
    strlcpy(a.params_hash, paqActivo->paramsHash, 9);
  }
  a.estado = sis.estado;
  a.flags = flagsRobot();
  a.v_pack_mv = (uint16_t)(sis.vPack * 1000);
  a.uptime_ms = millis();
  a.ip = (uint32_t)WiFi.localIP();
}

void anunciar() {
  proto::Anuncio a;
  armarAnuncio(a);
  sockaddr_in dest = {};
  dest.sin_family = AF_INET;
  dest.sin_port = htons(proto::PUERTO_PC);
  dest.sin_addr.s_addr = (uint32_t)WiFi.broadcastIP();
  enviarA(dest, proto::ANUNCIO, &a, sizeof(a));
}

void mandarEstado() {
  proto::Estado e;
  memset(&e, 0, sizeof(e));
  e.estado = sis.estado;
  e.modo = sis.modo;
  e.motivo = sis.motivo;
  e.paragolpes = paragolpesBits();
  e.v_pack_mv = (uint16_t)(sis.vPack * 1000);
  e.rssi = (int8_t)WiFi.RSSI();
  e.flags = flagsRobot();
  e.episodio = sis.episodio;
  e.paso = sis.paso;
  e.uptime_ms = millis();
  e.ult_latido_ms = redMsDesdeLatido();
  redEnviar(proto::ESTADO, &e, sizeof(e));
}

void procesar(const uint8_t *b, int n, const sockaddr_in &src) {
  if (n < (int)sizeof(proto::Cabecera) || b[0] != 'R' || b[1] != 'L' || b[2] != proto::VERSION) return;
  const auto *c = (const proto::Cabecera *)b;
  const uint32_t ahora = millis();

  if (c->tipo == proto::HOLA) {
    if (n < (int)sizeof(proto::Hola) || memcmp(((const proto::Hola *)b)->ficha, FICHA_HOLA, 16) != 0) return;
    const bool mismaIp = hayPc && src.sin_addr.s_addr == pcAddr.sin_addr.s_addr;
    const bool libre = !hayPc || ahora - ultMsgPc > PC_PERDIDA_MS;
    if (!mismaIp && !libre) return;  // lo tiene otra PC
    xSemaphoreTake(mtx, portMAX_DELAY);
    pcAddr = src;
    xSemaphoreGive(mtx);
    hayPc = true;
    ultSeqPc = c->seq;
    ultMsgPc = ultLatido = ahora;
    huboLatido = true;
    pcContactada = true;
    proto::Anuncio a;
    armarAnuncio(a);
    redEnviar(proto::ANUNCIO, &a, sizeof(a));
    return;
  }

  // El resto solo de la PC del apretón de manos, y sin repetidos ni viejos.
  if (!hayPc || src.sin_addr.s_addr != pcAddr.sin_addr.s_addr || src.sin_port != pcAddr.sin_port) return;
  if (c->seq <= ultSeqPc) return;
  ultSeqPc = c->seq;
  ultMsgPc = ahora;

  switch (c->tipo) {
    case proto::LATIDO:
      ultLatido = ahora;
      huboLatido = true;
      break;
    case proto::POSE:
      if (n >= (int)sizeof(proto::Pose)) {
        const auto *m = (const proto::Pose *)b;
        portENTER_CRITICAL(&muxBuzon);
        if (buzonPose.esperando && m->episodio == buzonPose.ep && m->paso == buzonPose.paso) {
          buzonPose.m = *m;
          buzonPose.lleno = true;
        }
        portEXIT_CRITICAL(&muxBuzon);
      }
      break;
    case proto::DECISION:
      if (n >= (int)sizeof(proto::Decision)) {
        const auto *m = (const proto::Decision *)b;
        portENTER_CRITICAL(&muxBuzon);
        if (buzonDec.esperando && m->episodio == buzonDec.ep && m->paso == buzonDec.paso) {
          buzonDec.m = *m;
          buzonDec.lleno = true;
        }
        portEXIT_CRITICAL(&muxBuzon);
      }
      break;
    case proto::COMANDO:
      if (n >= (int)sizeof(proto::Comando)) {
        const auto *m = (const proto::Comando *)b;
        if (m->cmd == proto::CMD_PARAR) {
          motoresParar();  // en el acto, sin esperar a la tarea de control
          redResponder(c->seq, 0, "parado");
        }
        if (!encolarComando(*m, ORIGEN_UDP) && m->cmd != proto::CMD_PARAR) redResponder(c->seq, 1, "cola de comandos llena");
      }
      break;
    default:
      break;
  }
}

void revisarWifi() {
  if (WiFi.status() == WL_CONNECTED) {
    if (!mdnsListo && MDNS.begin(cfg.nombre)) {
      MDNS.addService("http", "tcp", 80);
      MDNS.addService("rl2", "udp", proto::PUERTO_ROBOT);
      mdnsListo = true;
    }
    esperaWifi = 10000;
    ultIntentoWifi = millis();
    return;
  }
  // La reconexión automática del núcleo suele alcanzar; si no, se reintenta con espera creciente.
  if (millis() - ultIntentoWifi > esperaWifi) {
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    ultIntentoWifi = millis();
    esperaWifi = esperaWifi * 2 > 60000 ? 60000 : esperaWifi * 2;
  }
}

void tareaRed(void *) {
  uint8_t buf[1500];
  for (;;) {
    revisarWifi();
    if (sock >= 0) {
      for (int k = 0; k < 8; k++) {
        sockaddr_in src;
        socklen_t largo = sizeof(src);
        const int n = recvfrom(sock, buf, sizeof(buf), MSG_DONTWAIT, (sockaddr *)&src, &largo);
        if (n <= 0) break;
        procesar(buf, n, src);
      }
    }
    httpAtender();
    const uint32_t ahora = millis();
    if (redConectada()) {
      const bool sinPc = !hayPc || ahora - ultMsgPc > PC_PERDIDA_MS;
      if (sinPc && ahora - ultAnuncio >= ANUNCIO_MS) {
        anunciar();
        ultAnuncio = ahora;
      }
      if (hayPc && ahora - ultEstado >= ESTADO_MS) {
        mandarEstado();
        ultEstado = ahora;
      }
    }
    otaRevisar();
    vTaskDelay(1);
  }
}

}  // namespace

void redInit() {
  mtx = xSemaphoreCreateMutex();
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(cfg.nombre);
  WiFi.setSleep(false);  // sin ahorro de energía: no suma retardo
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  ultIntentoWifi = millis();

  sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  if (sock >= 0) {
    int si = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &si, sizeof(si));
    sockaddr_in dir = {};
    dir.sin_family = AF_INET;
    dir.sin_port = htons(proto::PUERTO_ROBOT);
    dir.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind(sock, (sockaddr *)&dir, sizeof(dir)) != 0) {
      close(sock);
      sock = -1;
    }
  }
  httpInit();
  xTaskCreatePinnedToCore(tareaRed, "red", 16384, nullptr, 2, nullptr, 0);
}

bool redConectada() { return WiFi.status() == WL_CONNECTED; }
bool redHayPc() { return hayPc; }
uint32_t redMsDesdeLatido() { return huboLatido ? millis() - ultLatido : UINT32_MAX; }
bool redLatidoFresco(uint32_t maxMs) { return hayPc && huboLatido && millis() - ultLatido < maxMs; }
String redIp() { return WiFi.localIP().toString(); }
int redRssi() { return WiFi.RSSI(); }

String redPcTexto() {
  if (!hayPc) return "-";
  return IPAddress(pcAddr.sin_addr.s_addr).toString() + ":" + String(ntohs(pcAddr.sin_port));
}

void redEnviar(uint8_t tipo, void *msg, size_t n) {
  if (!mtx) return;
  // La cabecera se completa aunque no haya PC: la telemetría queda igual en el anillo de GET /log.
  xSemaphoreTake(mtx, portMAX_DELAY);
  llenarCabecera(msg, tipo);
  if (hayPc && sock >= 0) {
    const sockaddr_in dest = pcAddr;
    sendto(sock, msg, n, 0, (const sockaddr *)&dest, sizeof(dest));
  }
  xSemaphoreGive(mtx);
}

void redResponder(uint32_t seqCmd, uint8_t codigo, const char *texto) {
  proto::Respuesta r;
  memset(&r, 0, sizeof(r));
  r.seq_cmd = seqCmd;
  r.codigo = codigo;
  strlcpy(r.texto, texto, sizeof(r.texto));
  redEnviar(proto::RESPUESTA, &r, sizeof(r));
}

void redPedirPose(uint32_t episodio, uint32_t paso, uint8_t intento) {
  portENTER_CRITICAL(&muxBuzon);
  if (!(buzonPose.esperando && buzonPose.ep == episodio && buzonPose.paso == paso)) buzonPose.lleno = false;
  buzonPose.esperando = true;
  buzonPose.ep = episodio;
  buzonPose.paso = paso;
  portEXIT_CRITICAL(&muxBuzon);
  proto::PedidoPose p;
  memset(&p, 0, sizeof(p));
  p.episodio = episodio;
  p.paso = paso;
  p.intento = intento;
  redEnviar(proto::PEDIDO_POSE, &p, sizeof(p));
}

bool redTomarPose(uint32_t episodio, uint32_t paso, proto::Pose &salida) {
  bool ok = false;
  portENTER_CRITICAL(&muxBuzon);
  if (buzonPose.lleno && buzonPose.ep == episodio && buzonPose.paso == paso) {
    salida = buzonPose.m;
    buzonPose.lleno = false;
    buzonPose.esperando = false;
    ok = true;
  }
  portEXIT_CRITICAL(&muxBuzon);
  return ok;
}

void redCancelarPose() {
  portENTER_CRITICAL(&muxBuzon);
  buzonPose.esperando = buzonPose.lleno = false;
  portEXIT_CRITICAL(&muxBuzon);
}

void redPedirDecision(uint32_t episodio, uint32_t paso, const float obs[proto::OBS_N], uint8_t mascara) {
  portENTER_CRITICAL(&muxBuzon);
  if (!(buzonDec.esperando && buzonDec.ep == episodio && buzonDec.paso == paso)) buzonDec.lleno = false;
  buzonDec.esperando = true;
  buzonDec.ep = episodio;
  buzonDec.paso = paso;
  portEXIT_CRITICAL(&muxBuzon);
  proto::PedidoDecision p;
  memset(&p, 0, sizeof(p));
  p.episodio = episodio;
  p.paso = paso;
  memcpy(p.obs, obs, sizeof(p.obs));
  p.mascara = mascara;
  redEnviar(proto::PEDIDO_DECISION, &p, sizeof(p));
}

bool redTomarDecision(uint32_t episodio, uint32_t paso, proto::Decision &salida) {
  bool ok = false;
  portENTER_CRITICAL(&muxBuzon);
  if (buzonDec.lleno && buzonDec.ep == episodio && buzonDec.paso == paso) {
    salida = buzonDec.m;
    buzonDec.lleno = false;
    buzonDec.esperando = false;
    ok = true;
  }
  portEXIT_CRITICAL(&muxBuzon);
  return ok;
}

void redCancelarDecision() {
  portENTER_CRITICAL(&muxBuzon);
  buzonDec.esperando = buzonDec.lleno = false;
  portEXIT_CRITICAL(&muxBuzon);
}

uint8_t flagsRobot() {
  uint8_t f = 0;
  if (apActiva.ok) f |= 1;
  if (sis.reinicioEnMovimiento) f |= 2;
  if (sis.reinicioPorTension) f |= 4;
  if (hayPc) f |= 8;
  if (otaAPrueba()) f |= 16;
  if (paqActivo && paqActivo->params.usaParagolpes) f |= 32;
  return f;
}
