#include "config.h"

#include <LittleFS.h>

#include "entradas.h"
#include "motores.h"

ConfigRobot cfg;

namespace {

const char *RUTA = "/config_robot.txt";

enum Tipo : uint8_t { T_FLOAT, T_U32, T_BOOL, T_TEXTO };

struct Clave {
  const char *nombre;
  Tipo tipo;
  void *ptr;
  float min, max;
};

// Una fila por clave. Los rangos rechazan valores absurdos, no reemplazan a la identificación del sistema.
const Clave CLAVES[] = {
    {"robot.nombre", T_TEXTO, cfg.nombre, 0, 0},
    {"primitiva.AV.pwm", T_FLOAT, &cfg.av_pwm, 0.05f, 1.0f},
    {"primitiva.AV.ms", T_U32, &cfg.av_ms, 20, 3000},
    {"primitiva.AL.pwm", T_FLOAT, &cfg.al_pwm, 0.05f, 1.0f},
    {"primitiva.AL.ms", T_U32, &cfg.al_ms, 20, 3000},
    {"primitiva.RE.pwm", T_FLOAT, &cfg.re_pwm, 0.05f, 1.0f},
    {"primitiva.RE.ms", T_U32, &cfg.re_ms, 20, 3000},
    {"giro.pwm", T_FLOAT, &cfg.giro_pwm, 0.05f, 1.0f},
    {"giro.GI.ms_por_grado", T_FLOAT, &cfg.gi_ms_por_grado, 0.5f, 100.0f},
    {"giro.GD.ms_por_grado", T_FLOAT, &cfg.gd_ms_por_grado, 0.5f, 100.0f},
    {"giro.ms_0", T_FLOAT, &cfg.giro_ms_0, -500.0f, 500.0f},
    {"giro.ms_min", T_U32, &cfg.giro_ms_min, 0, 3000},
    {"giro.ms_max", T_U32, &cfg.giro_ms_max, 20, 3000},
    {"freno.ms", T_U32, &cfg.freno_ms, 0, 1000},
    {"asentado.ms", T_U32, &cfg.asentado_ms, 0, 2000},
    {"sonar.factor_escala", T_FLOAT, &cfg.sonar_factor, 0.8f, 1.2f},
    {"pack.cal", T_FLOAT, &cfg.pack_cal, 0.8f, 1.2f},
    {"pack.corte_v", T_FLOAT, &cfg.pack_corte_v, 6.0f, 8.0f},
    {"motor.inv_izq", T_BOOL, &cfg.inv_izq, 0, 1},
    {"motor.inv_der", T_BOOL, &cfg.inv_der, 0, 1},
    {"motor.trim_izq", T_FLOAT, &cfg.trim_izq, 0.5f, 1.5f},
    {"motor.trim_der", T_FLOAT, &cfg.trim_der, 0.5f, 1.5f},
    {"motor.pwm_hz", T_U32, &cfg.pwm_hz, 1000, 40000},
    {"motor.rampa_ms", T_U32, &cfg.rampa_ms, 0, 500},
    {"episodio.contacto_termina", T_BOOL, &cfg.contacto_termina, 0, 1},
    {"pose.intentos", T_U32, &cfg.pose_intentos, 1, 10},
    {"pose.espera_ms", T_U32, &cfg.pose_espera_ms, 50, 2000},
    {"pose.sin_pose_max", T_U32, &cfg.sin_pose_max, 1, 20},
    {"latido.max_ms", T_U32, &cfg.latido_max_ms, 300, 10000},
    {"remota.espera_ms", T_U32, &cfg.remota_espera_ms, 300, 20000},
};
constexpr size_t N_CLAVES = sizeof(CLAVES) / sizeof(CLAVES[0]);

const Clave *buscar(const String &k) {
  for (size_t i = 0; i < N_CLAVES; i++)
    if (k == CLAVES[i].nombre) return &CLAVES[i];
  return nullptr;
}

String valorTexto(const Clave &c) {
  switch (c.tipo) {
    case T_FLOAT: return String(*(float *)c.ptr, 4);
    case T_U32: return String(*(uint32_t *)c.ptr);
    case T_BOOL: return *(bool *)c.ptr ? "1" : "0";
    case T_TEXTO: return String((const char *)c.ptr);
  }
  return "";
}

// Valida un valor; si escribir, además lo guarda.
bool fijar(const Clave &c, const String &v, bool escribir, String &error) {
  char *fin = nullptr;
  if (c.tipo == T_TEXTO) {
    if (v.length() == 0 || v.length() >= 24) {
      error = String(c.nombre) + ": entre 1 y 23 caracteres";
      return false;
    }
    if (escribir) strlcpy((char *)c.ptr, v.c_str(), 24);
    return true;
  }
  const float x = strtof(v.c_str(), &fin);
  if (fin == v.c_str() || *fin != '\0') {
    error = String(c.nombre) + ": no es un número (" + v + ")";
    return false;
  }
  if (x < c.min || x > c.max) {
    error = String(c.nombre) + ": fuera de rango [" + String(c.min, 3) + ", " + String(c.max, 3) + "]";
    return false;
  }
  if (c.tipo == T_BOOL && x != 0 && x != 1) {
    error = String(c.nombre) + ": 0 o 1";
    return false;
  }
  if (!escribir) return true;
  switch (c.tipo) {
    case T_FLOAT: *(float *)c.ptr = x; break;
    case T_U32: *(uint32_t *)c.ptr = (uint32_t)lroundf(x); break;
    case T_BOOL: *(bool *)c.ptr = x != 0; break;
    default: break;
  }
  return true;
}

// Recorre las líneas clave=valor. Con escribir=false solo valida.
bool recorrer(const char *texto, bool escribir, String &error) {
  String t(texto);
  int i = 0;
  int nLinea = 0;
  while (i < (int)t.length()) {
    int j = t.indexOf('\n', i);
    if (j < 0) j = t.length();
    String linea = t.substring(i, j);
    i = j + 1;
    nLinea++;
    linea.trim();
    if (linea.length() == 0 || linea[0] == '#') continue;
    const int eq = linea.indexOf('=');
    if (eq <= 0) {
      error = "línea " + String(nLinea) + ": falta '='";
      return false;
    }
    String k = linea.substring(0, eq), v = linea.substring(eq + 1);
    k.trim();
    v.trim();
    const Clave *c = buscar(k);
    if (!c) {
      error = "clave desconocida: " + k;
      return false;
    }
    if (!fijar(*c, v, escribir, error)) return false;
  }
  return true;
}

}  // namespace

String configTexto() {
  String s;
  for (size_t i = 0; i < N_CLAVES; i++) s += String(CLAVES[i].nombre) + "=" + valorTexto(CLAVES[i]) + "\n";
  return s;
}

bool configAplicar(const char *texto, String &error) {
  if (!recorrer(texto, false, error)) return false;
  recorrer(texto, true, error);
  configAplicarAHardware();
  return true;
}

bool configCargar() {
  if (!LittleFS.exists(RUTA)) {
    configAplicarAHardware();
    return false;
  }
  File f = LittleFS.open(RUTA, "r");
  String texto = f.readString();
  f.close();
  String error;
  if (!configAplicar(texto.c_str(), error)) {
    Serial.printf("config: %s; quedan los valores por defecto\n", error.c_str());
    configAplicarAHardware();
    return false;
  }
  return true;
}

bool configGuardar() {
  File f = LittleFS.open(RUTA, "w");
  if (!f) return false;
  f.print("# Configuración del robot. Se cambia con PUT /config o con pc/robot.py config.\n");
  f.print(configTexto());
  f.close();
  return true;
}

void configAplicarAHardware() {
  vbatCal = cfg.pack_cal;
  ajustesMotor.invertir[0] = cfg.inv_izq;
  ajustesMotor.invertir[1] = cfg.inv_der;
  ajustesMotor.trim[0] = cfg.trim_izq;
  ajustesMotor.trim[1] = cfg.trim_der;
  ajustesMotor.pwmHz = cfg.pwm_hz;
  ajustesMotor.rampaMs = cfg.rampa_ms;
  ajustesMotor.corteV = cfg.pack_corte_v;
  motoresAplicarAjustes();
}
