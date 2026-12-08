#include "control.h"

#include <esp_timer.h>

#include "almacen.h"
#include "config.h"
#include "contrato.h"
#include "entradas.h"
#include "motores.h"
#include "primitivas.h"
#include "red.h"
#include "remota.h"
#include "sistema.h"
#include "sonar.h"
#include "telemetria.h"

namespace {

PoliticaFija polFija;
PoliticaRemota polRemota;
uint32_t ultPack = 0;
uint32_t contadorManual = 0;

constexpr float RAD_POR_GRADO = 0.017453292519943295f;

struct Medicion {
  float sonarM = NAN;  // corregido con sonar.factor_escala, en metros; NAN sin eco
  uint8_t sonarEstado = 0;
  uint16_t eco[3] = {0, 0, 0};
  bool poseOk = false;
  float pose[3] = {0, 0, 0};
  uint32_t cuadro = 0;
  bool hayObj = false;
  float obj[2] = {0, 0};
  uint8_t intentos = 0;
  uint16_t tPoseMs = 0, tMedirMs = 0;
  uint8_t paragolpes = 0;
};

void responder(const ComandoInterno &ci, uint8_t codigo, const String &texto) {
  if (ci.origen == ORIGEN_UDP) redResponder(ci.c.c.seq, codigo, texto.c_str());
  else if (ci.origen == ORIGEN_CONSOLA) Serial.printf("%s%s\n", codigo ? "RECHAZADO: " : "", texto.c_str());
}

void actualizarPack(bool forzar = false) {
  if (forzar || millis() - ultPack > 500) {
    sis.vPack = leerPackV(8);
    ultPack = millis();
  }
}

// Lo que corta lo que esté en curso: PARAR; el resto de los comandos se rechaza mientras tanto.
void revisarCola() {
  consolaRevisar();
  ComandoInterno ci;
  while (sacarComando(ci, 0)) {
    if (ci.c.cmd == proto::CMD_PARAR) {
      motoresParar();
      responder(ci, 0, "parando");
    } else {
      responder(ci, 1, String("ocupado (") + nombreEstado(sis.estado) + ")");
    }
  }
}

// Pausa: motores apagados hasta REANUDAR (devuelve true) o PARAR (false).
bool pausar(uint8_t motivo) {
  motoresApagar();
  const uint8_t estadoAntes = sis.estado;
  sis.motivo = motivo;
  sis.estado = proto::E_PAUSA;
  Serial.printf("PAUSA: %s. Esperando REANUDAR o PARAR.\n", nombreMotivo(motivo));
  while (true) {
    consolaRevisar();
    actualizarPack();
    ComandoInterno ci;
    if (!sacarComando(ci, 20)) continue;
    if (ci.c.cmd == proto::CMD_PARAR) {
      motoresAbortar = true;
      responder(ci, 0, "parado");
      sis.estado = estadoAntes;
      return false;
    }
    if (ci.c.cmd == proto::CMD_REANUDAR) {
      if (ci.origen == ORIGEN_UDP && !redLatidoFresco(cfg.latido_max_ms)) {
        responder(ci, 1, "sin latido de la PC");
        continue;
      }
      motoresAbortar = false;
      sis.motivo = proto::MOT_NINGUNO;
      sis.estado = estadoAntes;
      responder(ci, 0, "reanudado");
      return true;
    }
    responder(ci, 1, "en pausa: solo REANUDAR o PARAR");
  }
}

// Sonar (tres disparos y mediana) y, en paralelo, el pedido de pose a la PC (13.1 y 13.7).
// Devuelve false si el sonar no responde (falla de hardware; sin eco no es falla).
bool medir(uint32_t ep, uint32_t paso, bool conPose, Medicion &m) {
  const uint32_t t0 = millis();
  m = Medicion();
  const bool pedir = conPose && redHayPc();
  uint8_t intento = 0;
  uint32_t tPedido = 0;
  if (pedir) {
    intento = 1;
    redPedirPose(ep, paso, intento);
    tPedido = millis();
  }
  const Medida3 s = sonarMedir3();
  for (int i = 0; i < 3; i++) m.eco[i] = (uint16_t)min<uint32_t>(s.disparo[i].us, 65535);
  m.sonarEstado = (uint8_t)s.mediana.estado;
  m.sonarM = s.mediana.estado == EstadoSonar::OK ? s.mediana.cm * cfg.sonar_factor / 100.0f : NAN;
  sis.ultimoSonarM = m.sonarM;
  if (pedir) {
    proto::Pose p;
    while (!motoresAbortar) {
      if (redTomarPose(ep, paso, p)) {
        if (p.detectado) {
          m.poseOk = true;
          m.intentos = intento;
          m.pose[0] = p.x;
          m.pose[1] = p.y;
          m.pose[2] = p.psi;
          m.cuadro = p.cuadro;
          m.hayObj = p.hay_objetivo;
          m.obj[0] = p.obj_x;
          m.obj[1] = p.obj_y;
          m.tPoseMs = millis() - t0;
          break;
        }
        // La PC contestó pero no vio el marcador: se pide otro cuadro.
        if (intento >= cfg.pose_intentos) break;
        redPedirPose(ep, paso, ++intento);
        tPedido = millis();
      } else if (millis() - tPedido >= cfg.pose_espera_ms) {
        if (intento >= cfg.pose_intentos) break;
        redPedirPose(ep, paso, ++intento);
        tPedido = millis();
      }
      delay(1);
    }
    if (!m.poseOk) redCancelarPose();
  }
  m.paragolpes = paragolpesBits();
  m.tMedirMs = millis() - t0;
  return s.mediana.estado == EstadoSonar::OK || s.mediana.estado == EstadoSonar::SIN_ECO;
}

// Mide; si el sonar no responde, reintenta una vez y después pausa. false = parada.
bool medirConReintento(uint32_t ep, uint32_t paso, Medicion &m) {
  while (true) {
    if (medir(ep, paso, true, m)) return true;
    if (motoresAbortar) return false;
    if (medir(ep, paso, true, m)) return true;
    if (!pausar(proto::MOT_SONAR)) return false;
  }
}

void llenarMovimiento(proto::Telemetria &t, const ResultadoPrimitiva *mov, uint8_t accPrev) {
  t.accion_previa = accPrev;
  if (!mov) return;
  t.pwm_izq = mov->mov.pwmMil[0];
  t.pwm_der = mov->mov.pwmMil[1];
  t.dur_ms = (uint16_t)min<uint32_t>(mov->mov.ms, 65535);
  t.corte = mov->mov.corte;
  t.giro_pedido_mdeg = mov->giroMdeg;
  t.t_mover_ms = t.dur_ms;
  t.t_frenar_ms = (uint16_t)min<uint32_t>(mov->mov.msFreno + cfg.asentado_ms, 65535);
}

void llenarMedicion(proto::Telemetria &t, const Medicion &m, uint8_t paragolpesMov) {
  memcpy(t.eco_us, m.eco, sizeof(t.eco_us));
  t.sonar_estado = m.sonarEstado;
  t.pose_intentos = m.poseOk ? m.intentos : 0;
  if (m.poseOk) memcpy(t.pose_rx, m.pose, sizeof(t.pose_rx));
  t.cuadro = m.cuadro;
  t.paragolpes = (paragolpesMov & 3) | ((m.paragolpes & 3) << 2);
  t.t_medir_ms = m.tMedirMs;
  t.t_pose_ms = m.tPoseMs;
  t.v_bat_mv = (uint16_t)(sis.vPack * 1000);
}

void finEpisodio(uint32_t ep, uint16_t pasos, uint8_t motivo, float d) {
  motoresApagar();
  proto::FinEp f;
  memset(&f, 0, sizeof(f));
  f.episodio = ep;
  f.pasos = pasos;
  f.motivo = motivo;
  f.d_est = d;
  redEnviar(proto::FIN_EP, &f, sizeof(f));
  sis.motivo = motivo;
  Serial.printf("Episodio %u terminado en el paso %u: %s (d = %.3f m)\n", (unsigned)ep, pasos, nombreMotivo(motivo), d);
}

void mandarCabecera(uint32_t ep, uint8_t modo, bool contactoTermina, uint16_t pasosMax) {
  static proto::CabeceraEp h;  // 1,5 KB: fuera de la pila
  memset(&h, 0, sizeof(h));
  h.episodio = ep;
  h.modo = modo;
  h.contacto_termina = contactoTermina;
  h.pasos_max = pasosMax;
  strlcpy(h.version_fw, versionFirmware().c_str(), sizeof(h.version_fw));
  strlcpy(h.paquete_id, paqActivo->id, sizeof(h.paquete_id));
  strlcpy(h.params_hash, paqActivo->paramsHash, sizeof(h.params_hash));
  const String c = configTexto();
  h.largo_config = (uint16_t)min<size_t>(c.length(), sizeof(h.config));
  memcpy(h.config, c.c_str(), h.largo_config);
  redEnviar(proto::CABECERA_EP, &h, sizeof(h) - sizeof(h.config) + h.largo_config);
}

// --- un episodio (13.1 y 13.7) ---
void correrEpisodio(const ComandoInterno &ci) {
  const proto::Comando &c = ci.c;
  const char *rechazo = nullptr;
  if (!politicaHabilitada()) rechazo = "no hay política habilitada (paquete o autoprueba)";
  else if (!redHayPc()) rechazo = "no hay PC (hace falta para la pose)";
  else if (!redLatidoFresco(cfg.latido_max_ms)) rechazo = "sin latido de la PC";
  else if (c.modo != proto::M_A_BORDO && c.modo != proto::M_REMOTO && c.modo != proto::M_FIJA) rechazo = "modo desconocido";
  if (rechazo) return responder(ci, 1, rechazo);
  if (!cambiarEstado(proto::E_REPOSO, proto::E_EPISODIO)) return responder(ci, 1, String("ocupado (") + nombreEstado(sis.estado) + ")");

  Politica *pol = c.modo == proto::M_A_BORDO ? (Politica *)&mlpActiva : (c.modo == proto::M_REMOTO ? (Politica *)&polRemota : (Politica *)&polFija);
  const contrato::Params &P = paqActivo->params;
  const uint32_t ep = c.episodio;
  const uint16_t pasosMax = c.pasos_max ? c.pasos_max : P.pasosMax;
  const bool contactoTermina = c.contacto_termina == 2 ? cfg.contacto_termina : c.contacto_termina != 0;
  motoresAbortar = false;
  sis.modo = c.modo;
  sis.episodio = ep;
  sis.paso = 0;
  sis.motivo = proto::MOT_NINGUNO;
  responder(ci, 0, String("episodio ") + ep + " en marcha (" + nombreModo(c.modo) + ", paquete " + paqActivo->id + ")");
  mandarCabecera(ep, c.modo, contactoTermina, pasosMax);

  contrato::Estado E;
  Medicion m;
  ResultadoPrimitiva mov;
  bool hayMov = false;
  int accPrev = -1;
  uint32_t paso = 0;
  uint32_t sinPose = 0, contactoSeg = 0;
  bool contacto = false;
  uint8_t fin = proto::MOT_NINGUNO;
  float dFin = NAN;

  // Paso 0: siempre hay pose, y con ella viaja el objetivo.
  actualizarPack(true);
  if (!medirConReintento(ep, 0, m)) fin = proto::MOT_PARADA;
  else if (!m.poseOk || !m.hayObj) fin = proto::MOT_SIN_POSE_INICIAL;
  if (fin) {
    finEpisodio(ep, 0, fin, NAN);
    sis.estado = proto::E_REPOSO;
    return;
  }
  contrato::iniciar(P, E, m.sonarM, m.pose, m.obj);

  while (true) {
    revisarCola();
    proto::Telemetria t;
    memset(&t, 0, sizeof(t));
    t.episodio = ep;
    t.paso = paso;
    t.t_ms = millis();
    t.modo = c.modo;
    t.politica = c.modo;

    // Observación, máscara y fin de episodio
    const int64_t t0 = esp_timer_get_time();
    float d, theta;
    const uint8_t mascara = contrato::observar(P, E, t.obs, &d, &theta);
    dFin = d;
    if (motoresAbortar) fin = proto::MOT_PARADA;
    else if (contacto && (contactoTermina || contactoSeg > (uint32_t)P.contactoMax)) fin = proto::MOT_CONTACTO;
    else if (contrato::llega(P, E, m.poseOk)) fin = proto::MOT_LLEGADA;
    else if (paso >= pasosMax) fin = proto::MOT_TIEMPO;

    // Decisión (en REMOTO puede pausar si la PC no contesta)
    int a = -1;
    Decision dec;
    while (!fin) {
      if (pol == &polRemota) polRemota.contexto(ep, paso);
      dec = pol->decidir(t.obs, mascara);
      if (dec.ok) break;
      if (motoresAbortar || !pausar(proto::MOT_SIN_PC)) fin = proto::MOT_PARADA;
    }
    if (!fin) a = contrato::elegir(dec.logits, mascara);
    memcpy(t.logits, dec.logits, sizeof(t.logits));
    t.t_inferencia_us = (uint32_t)(esp_timer_get_time() - t0);

    // Registro del paso
    t.mascara = mascara;
    t.accion = a < 0 ? 255 : (uint8_t)a;
    t.fin = fin;
    llenarMovimiento(t, hayMov ? &mov : nullptr, accPrev < 0 ? 255 : (uint8_t)accPrev);
    llenarMedicion(t, m, hayMov ? mov.mov.paragolpes : 0);
    t.sonar_m = contrato::lecturaASonar(P, m.sonarM);
    t.edad_pose = (uint8_t)min(E.edadPose, 255);
    t.re_seguidos = (uint8_t)E.reSeg;
    memcpy(t.pose_est, E.est, sizeof(t.pose_est));
    t.obj_d = d;
    t.obj_theta = theta;
    memcpy(t.mem_dist, E.mDist, sizeof(t.mem_dist));
    for (int j = 0; j < 12; j++) t.mem_edad[j] = (uint8_t)E.mEdad[j];
    telemetriaRegistrar(t);
    if (fin) break;

    // Antes de mover: pose vencida, latido y parada
    if (sinPose >= cfg.sin_pose_max) {
      if (!pausar(proto::MOT_SIN_POSE)) {
        fin = proto::MOT_PARADA;
        break;
      }
      sinPose = 0;
    }
    while (!redLatidoFresco(cfg.latido_max_ms) && !motoresAbortar) {
      if (!pausar(proto::MOT_SIN_LATIDO)) break;
    }
    if (motoresAbortar) {
      fin = proto::MOT_PARADA;
      break;
    }

    // Mover: en un giro, la duración sale del ángulo hasta el rumbo vecino de la grilla (7.2)
    const float giro = (a == contrato::GI || a == contrato::GD) ? contrato::giroPedido(P, E.est[2], a) : 0.0f;
    mov = ejecutarPrimitiva((uint8_t)a, giro);
    hayMov = true;
    actualizarPack(true);
    if (mov.mov.corte == proto::MOT_PARADA) {
      fin = proto::MOT_PARADA;
      break;
    }
    if (mov.mov.corte == proto::MOT_PACK_BAJO) {
      fin = proto::MOT_PACK_BAJO;
      break;
    }
    if (mov.mov.corte == proto::MOT_FAILSAFE) {
      fin = proto::MOT_FAILSAFE;
      break;
    }
    delay(cfg.asentado_ms);

    // Medir y actualizar el contrato
    paso++;
    sis.paso = paso;
    if (!medirConReintento(ep, paso, m)) {
      fin = proto::MOT_PARADA;
      break;
    }
    const uint8_t pg = mov.mov.paragolpes | m.paragolpes;
    const bool bl = pg & 1, br = pg & 2;
    contacto = bl || br;
    contactoSeg = contacto ? contactoSeg + 1 : 0;
    sinPose = m.poseOk ? 0 : sinPose + 1;
    contrato::paso(P, E, a, m.sonarM, m.poseOk ? m.pose : nullptr, bl, br);
    accPrev = a;
  }
  finEpisodio(ep, (uint16_t)paso, fin, dFin);
  sis.estado = fin == proto::MOT_FAILSAFE ? proto::E_FALLA : proto::E_REPOSO;
}

// --- una primitiva suelta, con medición después (MANUAL o SYSID) ---
void correrPrimitiva(const ComandoInterno &ci) {
  const proto::Comando &c = ci.c;
  if (c.accion > 4) return responder(ci, 1, "acción desconocida");
  if (ci.origen == ORIGEN_UDP && !redLatidoFresco(cfg.latido_max_ms)) return responder(ci, 1, "sin latido de la PC");
  const uint8_t modo = c.modo == proto::M_SYSID ? proto::M_SYSID : proto::M_MANUAL;
  if (!cambiarEstado(proto::E_REPOSO, modo == proto::M_SYSID ? proto::E_SYSID : proto::E_MANUAL))
    return responder(ci, 1, String("ocupado (") + nombreEstado(sis.estado) + ")");
  motoresAbortar = false;
  sis.modo = modo;
  const uint32_t id = ++contadorManual;
  float giro = 0;
  if (c.accion == P_GI || c.accion == P_GD) {
    const float g = c.giro_deg != 0 ? fabsf(c.giro_deg) : 30.0f;
    giro = (c.accion == P_GI ? 1.0f : -1.0f) * g * RAD_POR_GRADO;
  }
  const ResultadoPrimitiva mov = ejecutarPrimitiva(c.accion, giro, c.pwm, c.ms);
  actualizarPack(true);
  if (mov.mov.corte != proto::MOT_PARADA) delay(cfg.asentado_ms);
  Medicion m;
  medir(0, id, ci.origen == ORIGEN_UDP, m);

  proto::Telemetria t;
  memset(&t, 0, sizeof(t));
  t.paso = id;
  t.t_ms = millis();
  t.modo = modo;
  t.politica = modo;
  t.accion = 255;
  t.mascara = 0;
  llenarMovimiento(t, &mov, c.accion);
  llenarMedicion(t, m, mov.mov.paragolpes);
  t.sonar_m = isnan(m.sonarM) ? -1.0f : m.sonarM;
  telemetriaRegistrar(t);

  char txt[63];
  snprintf(txt, sizeof(txt), "%s %ums%s%s sonar %s pose %s", NOMBRE_ACCION[c.accion], (unsigned)mov.mov.ms,
           mov.mov.corte ? " corte:" : "", mov.mov.corte ? nombreMotivo(mov.mov.corte) : "",
           isnan(m.sonarM) ? "-" : String(m.sonarM, 3).c_str(), m.poseOk ? "ok" : "-");
  responder(ci, mov.mov.corte == proto::MOT_PACK_BAJO ? 1 : 0, txt);
  if (ci.origen == ORIGEN_CONSOLA) {
    Serial.printf("  PWM izq %d der %d (milesimos), pack %.2f V -> min %.2f V, paragolpes %u, eco %u/%u/%u us\n",
                  mov.mov.pwmMil[0], mov.mov.pwmMil[1], mov.mov.vPackAntes, mov.mov.vPackMin, mov.mov.paragolpes,
                  m.eco[0], m.eco[1], m.eco[2]);
  }
  sis.estado = mov.mov.corte == proto::MOT_FAILSAFE ? proto::E_FALLA : proto::E_REPOSO;
}

void correrMedicion(const ComandoInterno &ci) {
  if (!cambiarEstado(proto::E_REPOSO, proto::E_MANUAL)) return responder(ci, 1, "ocupado");
  const uint32_t id = ++contadorManual;
  Medicion m;
  medir(0, id, ci.origen == ORIGEN_UDP, m);
  proto::Telemetria t;
  memset(&t, 0, sizeof(t));
  t.paso = id;
  t.t_ms = millis();
  t.modo = proto::M_MANUAL;
  t.accion = t.accion_previa = 255;
  llenarMedicion(t, m, 0);
  t.sonar_m = isnan(m.sonarM) ? -1.0f : m.sonarM;
  telemetriaRegistrar(t);
  char txt[63];
  snprintf(txt, sizeof(txt), "sonar %s m (%s), pose %s", isnan(m.sonarM) ? "-" : String(m.sonarM, 3).c_str(),
           sonarEstadoTxt((EstadoSonar)m.sonarEstado), m.poseOk ? "ok" : "-");
  responder(ci, 0, txt);
  sis.estado = proto::E_REPOSO;
}

void atender(const ComandoInterno &ci) {
  switch (ci.c.cmd) {
    case proto::CMD_PARAR:
      motoresApagar();
      motoresAbortar = false;
      if (ci.origen != ORIGEN_UDP) responder(ci, 0, "parado");  // por UDP ya contestó la tarea de red
      break;
    case proto::CMD_INICIAR: correrEpisodio(ci); break;
    case proto::CMD_PRIMITIVA: correrPrimitiva(ci); break;
    case proto::CMD_MEDIR: correrMedicion(ci); break;
    case proto::CMD_REANUDAR: responder(ci, 1, "no hay nada en pausa"); break;
    case proto::CMD_BORRAR_FALLA:
      if (cambiarEstado(proto::E_FALLA, proto::E_REPOSO)) responder(ci, 0, "falla borrada");
      else responder(ci, 1, "no hay falla");
      break;
    default: responder(ci, 1, "comando desconocido"); break;
  }
}

}  // namespace

void controlInit() { actualizarPack(true); }

void controlLoop() {
  consolaRevisar();
  actualizarPack();
  ComandoInterno ci;
  if (sacarComando(ci, 10)) atender(ci);
}
