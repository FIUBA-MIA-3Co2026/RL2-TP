#include "pruebas.h"

#include <esp_arduino_version.h>
#include <esp_chip_info.h>
#include <esp_system.h>

#include "consola.h"
#include "entradas.h"
#include "hw.h"
#include "sonar.h"

namespace {

// ===================== Resumen de la prueba guiada =====================

enum Resultado : uint8_t { RES_PEND, RES_OK, RES_FALLA, RES_OMIT };

enum ItemId : uint8_t {
  I_BAT,
  I_SONAR_CABLE,
  I_SONAR_DIST,
  I_SW_IZQ,
  I_SW_DER,
  I_PARADA,
  I_MI_ADEL,
  I_MI_ATRAS,
  I_MD_ADEL,
  I_MD_ATRAS,
  I_ADELANTE,
  I_REVERSA,
  I_GIRO_IZQ,
  I_GIRO_DER,
  I_CAIDA,
  N_ITEMS
};

struct Item {
  const char *nombre;
  Resultado res;
  String nota;
};

Item items[N_ITEMS] = {
    {"Batería (GPIO10)", RES_PEND, ""},
    {"Sonar: cableado", RES_PEND, ""},
    {"Sonar: distancia", RES_PEND, ""},
    {"Paragolpe izquierdo (GPIO11)", RES_PEND, ""},
    {"Paragolpe derecho (GPIO12)", RES_PEND, ""},
    {"Pulsador de parada (GPIO13)", RES_PEND, ""},
    {"Motor izq. adelante", RES_PEND, ""},
    {"Motor izq. atrás", RES_PEND, ""},
    {"Motor der. adelante", RES_PEND, ""},
    {"Motor der. atrás", RES_PEND, ""},
    {"Adelante", RES_PEND, ""},
    {"Reversa", RES_PEND, ""},
    {"Giro a la izquierda", RES_PEND, ""},
    {"Giro a la derecha", RES_PEND, ""},
    {"Caída del pack con motores", RES_PEND, ""},
};

const char *txtRes(Resultado r) {
  switch (r) {
    case RES_OK: return "OK";
    case RES_FALLA: return "FALLA";
    case RES_OMIT: return "omitida";
    default: return "-";
  }
}

void marcar(ItemId i, Resultado r, const String &nota = "") {
  items[i].res = r;
  items[i].nota = nota;
  Serial.printf("  => %s: %s%s%s\n", items[i].nombre, txtRes(r), nota.length() ? " | " : "",
                nota.c_str());
}

void marcarRango(ItemId desde, ItemId hasta, Resultado r, const String &nota) {
  for (int i = desde; i <= hasta; i++) {
    items[i].res = r;
    items[i].nota = nota;
  }
}

void titulo(const char *t) { Serial.printf("\n=== %s ===\n", t); }

// ===================== Batería =====================

Resultado clasificarPack(float mv, float v, String &nota) {
  if (mv > 3000) {
    nota = "ADC saturado (más de 3 V en el pin): ¿100k y 33k invertidos? Desconectar el divisor";
    return RES_FALLA;
  }
  if (v < 1.0f) {
    nota = "~0 V: pack apagado (llave S1), fusible F1 abierto o divisor desconectado";
    return RES_FALLA;
  }
  if (v < V_PACK_VALIDO) {
    nota = String(v, 2) + " V: resistencia del divisor abierta o de otro valor, o pack muerto";
    return RES_FALLA;
  }
  if (v < V_PACK_CORTE) {
    nota = String(v, 2) + " V: por debajo del corte de 6,6 V, cargar el pack";
    return RES_FALLA;
  }
  if (v > 8.7f) {
    nota = String(v, 2) + " V: más de 8,4 V, divisor fuera de valor o falta calibrar ('cal')";
    return RES_FALLA;
  }
  nota = String(v, 2) + " V";
  return RES_OK;
}

void aplicarCalibracion(float vMultimetro, float vLeido) {
  if (vMultimetro < 3.0f || vMultimetro > 12.0f) {
    Serial.println("  Valor fuera de rango (3-12 V): no se calibra.");
    return;
  }
  if (vLeido < 1.0f) {
    Serial.println("  No hay lectura en el GPIO10: no se puede calibrar.");
    return;
  }
  const float nueva = vbatCal * vMultimetro / vLeido;
  if (fabsf(nueva - 1.0f) > 0.15f)
    Serial.println("  Aviso: corrección de más del 15 %. Revisar que el divisor sea 100k arriba y 33k abajo.");
  vbatCal = nueva;
  guardarConfig();
  Serial.printf("  Calibración guardada: vbat_cal = %.3f\n", vbatCal);
}

// ===================== Sonar =====================

struct Estadistica {
  int n = 0, validas = 0, sinEco = 0, sinRespuesta = 0, trabado = 0;
  float mediana = 0, minimo = 0, maximo = 0, desvio = 0;
};

Estadistica medirSonar(int n, bool imprimirCada) {
  static float v[200];
  Estadistica e;
  e.n = n;
  for (int i = 0; i < n; i++) {
    const LecturaSonar l = sonarDisparo();
    switch (l.estado) {
      case EstadoSonar::OK: v[e.validas++] = l.cm; break;
      case EstadoSonar::SIN_ECO: e.sinEco++; break;
      case EstadoSonar::SIN_RESPUESTA: e.sinRespuesta++; break;
      case EstadoSonar::ECO_TRABADO: e.trabado++; break;
    }
    if (imprimirCada) {
      if (l.estado == EstadoSonar::OK)
        Serial.printf("  %3d: %6.1f cm  (%lu us)\n", i + 1, l.cm, (unsigned long)l.us);
      else
        Serial.printf("  %3d: %s\n", i + 1, sonarEstadoTxt(l.estado));
    }
  }
  if (e.validas) {
    for (int i = 1; i < e.validas; i++)
      for (int j = i; j > 0 && v[j] < v[j - 1]; j--) {
        const float t = v[j];
        v[j] = v[j - 1];
        v[j - 1] = t;
      }
    e.minimo = v[0];
    e.maximo = v[e.validas - 1];
    e.mediana = v[e.validas / 2];
    float media = 0;
    for (int i = 0; i < e.validas; i++) media += v[i];
    media /= e.validas;
    float var = 0;
    for (int i = 0; i < e.validas; i++) var += (v[i] - media) * (v[i] - media);
    e.desvio = sqrtf(var / e.validas);
  }
  return e;
}

void imprimirEstadistica(const Estadistica &e) {
  Serial.printf("  %d/%d válidas", e.validas, e.n);
  if (e.validas)
    Serial.printf(" | mediana %.1f cm | mín %.1f | máx %.1f | desvío %.2f cm", e.mediana, e.minimo,
                  e.maximo, e.desvio);
  if (e.sinEco) Serial.printf(" | sin eco %d", e.sinEco);
  if (e.sinRespuesta) Serial.printf(" | SIN RESPUESTA %d", e.sinRespuesta);
  if (e.trabado) Serial.printf(" | TRABADO %d", e.trabado);
  Serial.println();
}

// ===================== Motores =====================

float caidaMax = 0;
bool caidaMedida = false;

void imprimirMovimiento(const ResultadoMovimiento &r, float frac) {
  if (!r.completo && r.ms == 0) {
    Serial.printf("  No arrancó: %s\n", r.motivo);
    return;
  }
  Serial.printf("  %s en %lu ms | PWM %.0f %% (techo %.0f %%)", r.completo ? "Completo" : "CORTADO",
                (unsigned long)r.ms, frac * r.ciclo * 100, r.ciclo * 100);
  if (r.packValido)
    Serial.printf(" | pack %.2f V, mín %.2f V (caída %.2f V)", r.vPackAntes, r.vPackMin,
                  r.vPackAntes - r.vPackMin);
  else
    Serial.print(" | pack sin lectura: se asumió 8,4 V");
  Serial.println();
  if (!r.completo) Serial.printf("  Motivo: %s\n", r.motivo);
  if (r.packValido && r.vPackAntes - r.vPackMin > 1.0f)
    Serial.println("  Aviso: el pack cae más de 1 V con los motores: cables finos, llave o fusible "
                   "con mala conexión, o pack descargado.");
}

void registrarCaida(const ResultadoMovimiento &r) {
  if (!r.packValido || r.ms == 0) return;
  caidaMedida = true;
  const float c = r.vPackAntes - r.vPackMin;
  if (c > caidaMax) caidaMax = c;
}

struct Primitiva {
  const char *codigo;
  const char *nombre;
  float vIzq, vDer;
  uint32_t ms;
};

// Duraciones estimadas de la tabla de la sección 7.2; se reemplazan con S1 y S3.
const Primitiva PRIMITIVAS[] = {
    {"av", "avance corto (8 cm)", 1, 1, 300},
    {"al", "avance largo (24 cm)", 1, 1, 1000},
    {"gi", "giro de 30 grados a la izquierda", -1, 1, 350},
    {"gd", "giro de 30 grados a la derecha", 1, -1, 350},
    {"re", "retroceso (6 cm)", -1, -1, 400},
};
constexpr uint32_t ASENTADO_MS = 150;  // espera después de frenar, antes de medir

const char *txtReinicio(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON: return "encendido";
    case ESP_RST_EXT: return "pin externo";
    case ESP_RST_SW: return "por software (carga de firmware o reinicio pedido)";
    case ESP_RST_PANIC: return "PÁNICO (excepción del firmware)";
    case ESP_RST_INT_WDT:
    case ESP_RST_TASK_WDT:
    case ESP_RST_WDT: return "WATCHDOG";
    case ESP_RST_DEEPSLEEP: return "salida de deep sleep";
    case ESP_RST_BROWNOUT: return "BROWNOUT (caída de tensión en la alimentación)";
    default: return "otro";
  }
}

void avisosDeReinicio() {
  if (esp_reset_reason() == ESP_RST_BROWNOUT)
    Serial.println("ATENCIÓN: la placa se reinició por caída de tensión. Revisar C1 (470 uF en el pin 5V),\n"
                   "  el LM2596S y las masas. Si pasó al arrancar los motores, es el caso que prevé la sección 5.2.");
  if (reinicioDuranteMovimiento())
    Serial.println("ATENCIÓN: el reinicio ocurrió con los motores en marcha. Probable caída de tensión o ruido\n"
                   "  de los motores: revisar C1, el capacitor de VM y los cerámicos en los bornes de cada motor.");
}

}  // namespace

// ===================== Banner, menú e info =====================

void imprimirBanner() {
  Serial.println();
  Serial.println("==============================================================");
  Serial.println(" Prueba de hardware del robot - ESP32-S3 N16R8");
  Serial.println(" Pines según la sección 5.3 del plan de navegación del robot");
  Serial.println("==============================================================");
  const esp_reset_reason_t rr = esp_reset_reason();
  Serial.printf("Último reinicio: %s (código %d)\n", txtReinicio(rr), (int)rr);
  avisosDeReinicio();
  Serial.printf("Pack: %.2f V\n", leerPackV());
  imprimirConfig();
  Serial.println("Los motores quedan apagados (STBY en 0) hasta que se pida una prueba.");
  Serial.println("Para probar motores, el robot con las ruedas EN EL AIRE.");
  Serial.println("Escribí \"todo\" para la prueba guiada completa o \"?\" para ver los comandos.");
}

void imprimirMenu() {
  Serial.println();
  Serial.println("Prueba guiada");
  Serial.println("  todo                   batería, sonar, finales de carrera y motores, con resumen");
  Serial.println("  guia bat|sonar|sw|mot  una parte sola");
  Serial.println("Motores (ruedas en el aire; una tecla, un paragolpe o el pulsador cortan)");
  Serial.println("  ad [ms]    adelante              at [ms]   atrás (reversa)");
  Serial.println("  gi [ms]    giro a la izquierda   gd [ms]   giro a la derecha");
  Serial.println("  mi+ mi- md+ md- [ms]   un motor solo: i/d = izq/der, +/- = adelante/atrás");
  Serial.println("  prim av|al|gi|gd|re    primitiva del plan, con su duración y una lectura del sonar");
  Serial.println("  zona izq|der           zona muerta: Enter cuando la rueda empieza a girar");
  Serial.printf("  vel <10-100>           velocidad en %% del techo de 6 V (ahora %.0f %%)\n", velFrac * 100);
  Serial.println("  inv izq|der            invierte el sentido de un motor en firmware");
  Serial.printf("  pwmhz <hz>             frecuencia del PWM, 500-25000 (ahora %lu)\n", (unsigned long)pwmHz);
  Serial.println("  stop                   apaga el driver");
  Serial.println("Sensores");
  Serial.println("  sonar [n]              n disparos con estadística (20 por defecto)");
  Serial.println("  vivo                   sonar continuo con barra");
  Serial.println("  sw                     finales de carrera y pulsador en vivo");
  Serial.println("  bat                    tensión del pack");
  Serial.println("  cal <V>                calibra el divisor con la tensión del multímetro");
  Serial.println("Otros");
  Serial.println("  info                   chip, último reinicio, pines y estado de las entradas");
  Serial.println("  ?                      esta ayuda");
}

void cmdInfo() {
  titulo("Info");
  esp_chip_info_t ci;
  esp_chip_info(&ci);
  Serial.printf("Chip: %s rev %d, %d núcleos, %lu MHz\n", ESP.getChipModel(), ESP.getChipRevision(),
                ci.cores, (unsigned long)ESP.getCpuFreqMHz());
  Serial.printf("Flash configurada: %lu MB | PSRAM: %lu KB (la N16R8 trae 8192)\n",
                (unsigned long)(ESP.getFlashChipSize() / (1024 * 1024)),
                (unsigned long)(ESP.getPsramSize() / 1024));
  Serial.printf("Arduino-ESP32 %d.%d.%d | ESP-IDF %s\n", ESP_ARDUINO_VERSION_MAJOR,
                ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH, esp_get_idf_version());
  const esp_reset_reason_t rr = esp_reset_reason();
  Serial.printf("Último reinicio: %s (código %d)\n", txtReinicio(rr), (int)rr);
  avisosDeReinicio();
  imprimirConfig();
  Serial.println("Pines:");
  Serial.printf("  Driver: PWMA %d, AIN2 %d, AIN1 %d, STBY %d, BIN1 %d, BIN2 %d, PWMB %d\n", PIN_PWMA,
                PIN_AIN2, PIN_AIN1, PIN_STBY, PIN_BIN1, PIN_BIN2, PIN_PWMB);
  Serial.printf("  Sonar: TRIG %d, ECHO %d | Pack: %d | Paragolpes: %d, %d | Parada: %d\n", PIN_TRIG,
                PIN_ECHO, PIN_VBAT, PIN_SW_IZQ, PIN_SW_DER, PIN_PARADA);
  Serial.printf("Estado: STBY=%d ECHO=%d | izq: %s | der: %s | parada: %s\n", digitalRead(PIN_STBY),
                digitalRead(PIN_ECHO), presionado(SW_IZQ) ? "PRESIONADO" : "libre",
                presionado(SW_DER) ? "PRESIONADO" : "libre",
                presionado(PARADA) ? "PRESIONADO" : "libre");
  const float mv = leerPinVbatMv(32);
  Serial.printf("Pack: %.0f mV en el pin -> %.2f V\n", mv, mv / 1000.0f * VBAT_DIVISOR * vbatCal);
}

// ===================== Comandos sueltos =====================

void cmdBateria() {
  const float mv = leerPinVbatMv(32);
  const float v = mv / 1000.0f * VBAT_DIVISOR * vbatCal;
  String nota;
  const Resultado r = clasificarPack(mv, v, nota);
  Serial.printf("  Pin GPIO10: %.0f mV -> pack %.2f V (cal %.3f) | %s: %s\n", mv, v, vbatCal, txtRes(r),
                nota.c_str());
}

void cmdCalibrar(float vMultimetro) { aplicarCalibracion(vMultimetro, leerPackV(32)); }

void cmdSonar(int n) {
  n = constrain(n, 1, 200);
  Serial.printf("  %d disparos, 60 ms entre cada uno:\n", n);
  imprimirEstadistica(medirSonar(n, true));
}

void cmdSonarVivo() {
  titulo("Sonar en vivo (Enter para salir)");
  char linea[8];
  while (!lineaNoBloqueante(linea, sizeof(linea))) {
    const LecturaSonar l = sonarDisparo();
    if (l.estado == EstadoSonar::OK) {
      char barra[41];
      const int largo = constrain((int)(l.cm / 4), 0, 40);
      memset(barra, '#', largo);
      memset(barra + largo, ' ', 40 - largo);
      barra[40] = '\0';
      Serial.printf("  %6.1f cm |%s|\n", l.cm, barra);
    } else {
      Serial.printf("  %s\n", sonarEstadoTxt(l.estado));
    }
    delay(60);
  }
}

void cmdEntradasVivo() {
  titulo("Finales de carrera y pulsador en vivo (Enter para salir)");
  entradasResetContadores();
  bool previo[N_ENTRADAS];
  bool primera = true;
  char linea[8];
  const uint32_t t0 = millis();
  while (!lineaNoBloqueante(linea, sizeof(linea))) {
    bool cambio = primera;
    for (int i = 0; i < N_ENTRADAS; i++) {
      const bool p = presionado((Entrada)i);
      if (primera || p != previo[i]) cambio = true;
      previo[i] = p;
    }
    primera = false;
    if (cambio)
      Serial.printf("  %7lu ms | izq: %-10s | der: %-10s | parada: %-10s | cambios crudos %lu/%lu/%lu\n",
                    (unsigned long)(millis() - t0), previo[SW_IZQ] ? "PRESIONADO" : "libre",
                    previo[SW_DER] ? "PRESIONADO" : "libre", previo[PARADA] ? "PRESIONADO" : "libre",
                    (unsigned long)flancosCrudos(SW_IZQ), (unsigned long)flancosCrudos(SW_DER),
                    (unsigned long)flancosCrudos(PARADA));
    delay(5);
  }
  paradaDisparada = false;
}

void cmdMover(const char *nombre, float vIzq, float vDer, uint32_t ms) {
  Serial.printf("  %s, %lu ms a %.0f %% del techo de 6 V\n", nombre, (unsigned long)ms, velFrac * 100);
  const ResultadoMovimiento r = motoresMover(vIzq * velFrac, vDer * velFrac, ms);
  imprimirMovimiento(r, velFrac);
}

void cmdPrimitiva(const char *codigo) {
  const Primitiva *p = nullptr;
  for (const Primitiva &q : PRIMITIVAS)
    if (strcasecmp(codigo, q.codigo) == 0) p = &q;
  if (!p) {
    Serial.println("  Primitivas: av (avance corto), al (avance largo), gi / gd (giro de 30 grados), re (retroceso)");
    return;
  }
  Serial.printf("  %s: %s, %lu ms a %.0f %% (duración estimada en el plan; se ajusta con S1 y S3)\n",
                p->codigo, p->nombre, (unsigned long)p->ms, velFrac * 100);
  const ResultadoMovimiento r = motoresMover(p->vIzq * velFrac, p->vDer * velFrac, p->ms);
  imprimirMovimiento(r, velFrac);
  if (!r.completo) return;
  delay(ASENTADO_MS);
  const LecturaSonar s = sonarMediana3();
  if (s.estado == EstadoSonar::OK)
    Serial.printf("  Sonar después de frenar (mediana de 3): %.1f cm\n", s.cm);
  else
    Serial.printf("  Sonar después de frenar: %s\n", sonarEstadoTxt(s.estado));
}

void cmdZona(Motor m) {
  const char *nombre = m == MOTOR_IZQ ? "izquierdo" : "derecho";
  Serial.printf("  Zona muerta del motor %s: el PWM sube de 0 al techo de 6 V en unos 7,5 s.\n", nombre);
  Serial.println("  Presioná Enter apenas la rueda EMPIECE a girar.");
  if (preguntar("  Ruedas en el aire. ¿Listo? [s/n]", "sn") == 'n') return;
  ResultadoMovimiento r;
  const float f = motoresBarrido(m, r);
  if (f < 0) {
    Serial.printf("  Sin resultado: %s\n", r.motivo);
    return;
  }
  const float vRef = r.packValido ? r.vPackAntes : V_PACK_LLENO;
  Serial.printf("  Arrancó al %.0f %% del techo: ciclo útil %.0f %%, ~%.1f V medios en el motor%s\n",
                f * 100, f * r.ciclo * 100, f * r.ciclo * vRef,
                r.packValido ? "" : " (pack sin lectura: se asumió 8,4 V)");
  Serial.println("  Para las pruebas, 'vel' tiene que quedar bastante por encima de ese valor.");
}

// ===================== Prueba guiada =====================

void resumenReset() {
  for (Item &i : items) {
    i.res = RES_PEND;
    i.nota = "";
  }
  caidaMax = 0;
  caidaMedida = false;
}

void imprimirResumen() {
  int nOk = 0, nFalla = 0, nOmit = 0;
  Serial.println("\n========================== RESUMEN ==========================");
  for (const Item &i : items) {
    if (i.res == RES_PEND) continue;
    nOk += i.res == RES_OK;
    nFalla += i.res == RES_FALLA;
    nOmit += i.res == RES_OMIT;
    Serial.printf("  %-7s %-30s %s\n", txtRes(i.res), i.nombre, i.nota.c_str());
  }
  Serial.printf("  %d OK, %d con falla, %d omitidas\n", nOk, nFalla, nOmit);
  Serial.print("  ");
  imprimirConfig();
  if (nFalla)
    Serial.println("  Cada falla dice qué revisar. Una parte se repite con 'guia bat|sonar|sw|mot'.");
  Serial.println("=============================================================");
}

void guiaBateria() {
  titulo("Batería: divisor 100k / 33k al GPIO10");
  float mv = leerPinVbatMv(32);
  float v = mv / 1000.0f * VBAT_DIVISOR * vbatCal;
  Serial.printf("  Pin GPIO10: %.0f mV -> pack %.2f V (cal %.3f)\n", mv, v, vbatCal);
  float vMult;
  if (v >= 3.0f && mv <= 3000 &&
      leerNumero("  Medí el pack con el multímetro y escribí los voltios (ej. 7.85), o Enter para saltar:",
                 vMult)) {
    aplicarCalibracion(vMult, v);
    mv = leerPinVbatMv(32);
    v = mv / 1000.0f * VBAT_DIVISOR * vbatCal;
    Serial.printf("  Ahora: pack %.2f V\n", v);
  }
  String nota;
  const Resultado r = clasificarPack(mv, v, nota);
  marcar(I_BAT, r, nota);
}

void guiaSonar() {
  titulo("Sonar HC-SR04: TRIG en GPIO18, ECHO en GPIO8 por el divisor 1k / 2k");
  Serial.println("  10 disparos con lo que haya enfrente:");
  const Estadistica e = medirSonar(10, true);
  imprimirEstadistica(e);
  if (e.sinRespuesta == e.n) {
    marcar(I_SONAR_CABLE, RES_FALLA,
           "ECHO nunca sube: revisar VCC a 5 V, GND común, TRIG al GPIO18 y ECHO por el divisor al "
           "GPIO8. Si está todo bien, ese módulo puede no disparar con 3,3 V en TRIG");
    marcar(I_SONAR_DIST, RES_OMIT, "sin cableado");
    return;
  }
  if (e.trabado) {
    marcar(I_SONAR_CABLE, RES_FALLA,
           "ECHO queda en alto: ¿divisor armado al revés (2k arriba)?, ¿ECHO tocando 3V3?, ¿módulo dañado?");
    marcar(I_SONAR_DIST, RES_OMIT, "sin cableado");
    return;
  }
  if (e.sinRespuesta)
    marcar(I_SONAR_CABLE, RES_FALLA,
           String(e.sinRespuesta) + " de 10 disparos sin respuesta: falso contacto en VCC, TRIG o ECHO");
  else
    marcar(I_SONAR_CABLE, RES_OK, "responde en 10 de 10 disparos");

  if (!esperarEnter("  Poné una superficie plana y rígida (caja, pared) a unos 20 cm, de frente al sonar.")) {
    marcar(I_SONAR_DIST, RES_OMIT);
    return;
  }
  const Estadistica cerca = medirSonar(20, false);
  imprimirEstadistica(cerca);
  bool falla = false;
  String nota;
  if (cerca.validas < 15) {
    falla = true;
    nota += "a ~20 cm solo " + String(cerca.validas) + "/20 válidas; ";
  }
  float real;
  if (cerca.validas && leerNumero("  Distancia real en cm, medida con regla (Enter para saltar):", real) &&
      real > 0) {
    const float err = cerca.mediana - real;
    nota += "error " + String(err, 1) + " cm a " + String(real, 0) + " cm; ";
    if (fabsf(err) > 3.0f) {
      falla = true;
      nota += "error grande: superficie torcida u otro objeto dentro del cono; ";
    }
  }
  if (!esperarEnter("  Ahora alejala a unos 50 cm.")) {
    marcar(I_SONAR_DIST, falla ? RES_FALLA : RES_OK, nota + "sin la prueba a 50 cm");
    return;
  }
  const Estadistica lejos = medirSonar(20, false);
  imprimirEstadistica(lejos);
  if (lejos.validas < 15) {
    falla = true;
    nota += "a ~50 cm solo " + String(lejos.validas) + "/20 válidas; ";
  } else if (cerca.validas && lejos.mediana - cerca.mediana < 15.0f) {
    falla = true;
    nota += "la distancia no cambió al alejar el objeto: mide otra cosa o hay eco fantasma; ";
  }
  if (max(cerca.desvio, lejos.desvio) > 1.5f) nota += "ruido alto (desvío de más de 1,5 cm); ";
  if (!falla)
    nota = String(cerca.mediana, 1) + " cm -> " + String(lejos.mediana, 1) + " cm; " + nota;
  marcar(I_SONAR_DIST, falla ? RES_FALLA : RES_OK, nota);
}

void guiaEntradas() {
  titulo("Finales de carrera (GPIO11 y GPIO12) y pulsador de parada (GPIO13)");
  Serial.println("  Cada contacto va entre su GPIO y GND, con pull-up interno: en reposo se lee libre.");
  Serial.printf("  En reposo: izq %s | der %s | parada %s\n", presionado(SW_IZQ) ? "PRESIONADO" : "libre",
                presionado(SW_DER) ? "PRESIONADO" : "libre", presionado(PARADA) ? "PRESIONADO" : "libre");
  const ItemId ids[N_ENTRADAS] = {I_SW_IZQ, I_SW_DER, I_PARADA};
  char linea[8];
  for (int e = 0; e < N_ENTRADAS; e++) {
    const Entrada en = (Entrada)e;
    if (presionado(en)) {
      marcar(ids[e], RES_FALLA,
             "en reposo se lee PRESIONADO: contacto NC en lugar de NO, o el cable del GPIO está a GND");
      continue;
    }
    entradasResetContadores();
    Serial.printf("\n  Presioná y soltá el %s (GPIO%d). Tenés 15 s; \"o\" + Enter para omitir.\n",
                  entradaNombre(en), entradaPin(en));
    int quien = -1;
    bool omitida = false;
    uint32_t t0 = millis();
    while (millis() - t0 < 15000 && quien < 0) {
      for (int i = 0; i < N_ENTRADAS; i++)
        if (pulsaciones((Entrada)i) > 0) quien = i;
      if (lineaNoBloqueante(linea, sizeof(linea)) && tolower((unsigned char)linea[0]) == 'o') {
        omitida = true;
        break;
      }
      delay(5);
    }
    if (omitida) {
      marcar(ids[e], RES_OMIT);
      continue;
    }
    if (quien < 0) {
      marcar(ids[e], RES_FALLA,
             "no se detectó en 15 s: revisar que el contacto vaya de COM a GND y de NO al GPIO" +
                 String(entradaPin(en)));
      continue;
    }
    t0 = millis();
    while (presionado((Entrada)quien) && millis() - t0 < 5000) delay(5);
    const bool suelto = !presionado((Entrada)quien);
    paradaDisparada = false;
    if (quien != e) {
      marcar(ids[e], RES_FALLA,
             String("se activó el ") + entradaNombre((Entrada)quien) + ": cables cruzados entre GPIO11/12/13");
    } else if (!suelto) {
      marcar(ids[e], RES_FALLA, "se detectó pero no vuelve a libre: palanca trabada o contacto pegado");
    } else {
      marcar(ids[e], RES_OK,
             String(flancosCrudos(en)) + " cambios crudos a 1 kHz (2 = sin rebote; el filtro es de 15 ms)");
    }
  }
}

void guiaMotores() {
  titulo("Motores: TB6612FNG, motor izquierdo en el canal A y derecho en el B");
  if (presionado(PARADA)) {
    marcar(I_MI_ADEL, RES_FALLA, "el pulsador de parada se lee presionado: no se pueden habilitar los motores");
    marcarRango(I_MI_ATRAS, I_CAIDA, RES_OMIT, "parada presionada");
    return;
  }
  if (preguntar("  Poné el robot con las ruedas EN EL AIRE (sobre una caja). ¿Listo? [s/n]", "sn") == 'n') {
    marcarRango(I_MI_ADEL, I_CAIDA, RES_OMIT, "ruedas no levantadas");
    Serial.println("  Motores omitidos.");
    return;
  }
  if (leerPackV() < V_PACK_VALIDO)
    Serial.println("  Aviso: no leo el pack en el GPIO10. Si está apagado, los motores no van a girar.\n"
                   "  Para el ciclo útil se asume 8,4 V, el caso con menos PWM.");
  Serial.printf("  Velocidad: %.0f %% del techo de 6 V. Cada prueba dura 1 s; Enter o el pulsador la cortan.\n",
                velFrac * 100);
  Serial.println("  \"Adelante\" es el sentido en que la rueda haría avanzar al robot.");

  struct Caso {
    ItemId id;
    Motor m;
    int8_t s;
    const char *txt;
    char esperado, opuesto;
  };
  const Caso casos[] = {
      {I_MI_ADEL, MOTOR_IZQ, 1, "rueda IZQUIERDA hacia ADELANTE", '1', '2'},
      {I_MI_ATRAS, MOTOR_IZQ, -1, "rueda IZQUIERDA hacia ATRÁS", '2', '1'},
      {I_MD_ADEL, MOTOR_DER, 1, "rueda DERECHA hacia ADELANTE", '3', '4'},
      {I_MD_ATRAS, MOTOR_DER, -1, "rueda DERECHA hacia ATRÁS", '4', '3'},
  };
  bool yaInvertido[2] = {false, false};
  for (const Caso &c : casos) {
    while (true) {
      Serial.printf("\n  -> Tendría que girar la %s.\n", c.txt);
      delay(300);
      const float v = c.s * velFrac;
      const ResultadoMovimiento r =
          motoresMover(c.m == MOTOR_IZQ ? v : 0, c.m == MOTOR_DER ? v : 0, 1000);
      imprimirMovimiento(r, velFrac);
      registrarCaida(r);
      if (!r.completo) {
        marcar(c.id, RES_FALLA, String("cortado: ") + r.motivo);
        break;
      }
      const char resp = preguntar(
          "  ¿Qué rueda giró y hacia dónde?\n"
          "    1 = izquierda adelante   2 = izquierda atrás\n"
          "    3 = derecha adelante     4 = derecha atrás\n"
          "    5 = las dos   0 = ninguna   r = repetir\n  >",
          "123450r");
      if (resp == 'r') continue;

      const char *canal = c.m == MOTOR_IZQ ? "A" : "B";
      const int pinPwm = c.m == MOTOR_IZQ ? PIN_PWMA : PIN_PWMB;
      if (resp == c.esperado) {
        marcar(c.id, RES_OK);
      } else if (resp == c.opuesto) {
        if (!yaInvertido[c.m]) {
          invertir[c.m] = !invertir[c.m];
          yaInvertido[c.m] = true;
          guardarConfig();
          marcar(c.id, RES_OK,
                 String("giraba al revés: se invirtió en firmware (o intercambiar ") + canal + "O1 con " +
                     canal + "O2)");
        } else {
          marcar(c.id, RES_FALLA,
                 String("el sentido no coincide entre adelante y atrás: revisar ") + canal + "IN1 y " +
                     canal + "IN2");
        }
      } else if (resp == '5') {
        marcar(c.id, RES_FALLA, "giraron las dos: entradas de A y B unidas o en el mismo cable");
      } else if (resp == '0') {
        marcar(c.id, RES_FALLA,
               String("no giró: ¿pack encendido? Revisar VM, STBY (GPIO7), PWM") + canal + " (GPIO" +
                   String(pinPwm) + "), " + canal + "IN1/" + canal +
                   "IN2 y los cables del motor. Si zumba sin girar: subir 'vel' o medir la 'zona'");
      } else {
        marcar(c.id, RES_FALLA,
               "giró la otra rueda: motores cruzados entre AO y BO, o PWMA/PWMB (GPIO4/17) cruzados");
      }
      break;
    }
  }

  struct Combo {
    ItemId id;
    const char *nombre;
    float vIzq, vDer;
    const char *pregunta;
  };
  const Combo combos[] = {
      {I_ADELANTE, "ADELANTE", 1, 1, "  ¿Las DOS ruedas giraron hacia ADELANTE? [s/n/r]"},
      {I_REVERSA, "REVERSA", -1, -1, "  ¿Las DOS ruedas giraron hacia ATRÁS? [s/n/r]"},
      {I_GIRO_IZQ, "GIRO A LA IZQUIERDA", -1, 1,
       "  ¿La izquierda giró hacia ATRÁS y la derecha hacia ADELANTE? [s/n/r]"},
      {I_GIRO_DER, "GIRO A LA DERECHA", 1, -1,
       "  ¿La izquierda giró hacia ADELANTE y la derecha hacia ATRÁS? [s/n/r]"},
  };
  for (const Combo &c : combos) {
    while (true) {
      Serial.printf("\n  -> %s (1 s)\n", c.nombre);
      delay(300);
      const ResultadoMovimiento r = motoresMover(c.vIzq * velFrac, c.vDer * velFrac, 1000);
      imprimirMovimiento(r, velFrac);
      registrarCaida(r);
      if (!r.completo) {
        marcar(c.id, RES_FALLA, String("cortado: ") + r.motivo);
        break;
      }
      const char resp = preguntar(c.pregunta, "snr");
      if (resp == 'r') continue;
      if (resp == 's')
        marcar(c.id, RES_OK);
      else
        marcar(c.id, RES_FALLA, "ver las pruebas de cada motor");
      break;
    }
  }

  if (!caidaMedida)
    marcar(I_CAIDA, RES_OMIT, "sin lectura del pack");
  else if (caidaMax > 1.0f)
    marcar(I_CAIDA, RES_FALLA,
           String(caidaMax, 2) + " V: cables finos, llave o fusible con mala conexión, o pack descargado");
  else
    marcar(I_CAIDA, RES_OK, String(caidaMax, 2) + " V de caída máxima");

  if (preguntar("\n  ¿Probar las 5 primitivas con el robot en el PISO? Necesita ~40 cm libres adelante. [s/n]",
                "sn") == 's') {
    for (const Primitiva &p : PRIMITIVAS) {
      if (!esperarEnter((String("  Siguiente: ") + p.codigo + ", " + p.nombre + ".").c_str())) break;
      cmdPrimitiva(p.codigo);
    }
  }
}

void guiaTodo() {
  resumenReset();
  Serial.println("\nPrueba guiada: batería, sonar, finales de carrera y motores.");
  guiaBateria();
  guiaSonar();
  guiaEntradas();
  guiaMotores();
  imprimirResumen();
}
