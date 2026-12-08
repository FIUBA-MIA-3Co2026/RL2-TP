// Configuración del robot (plan, 13.2 y apéndice A): lo que es propio de este robot y se mide. Va en LittleFS
// como /config_robot.txt, en formato clave=valor; se lee y se cambia por HTTP sin recompilar.
// Los parámetros del contrato NO están acá: viajan en el paquete .pol.
#pragma once
#include <Arduino.h>

struct ConfigRobot {
  // primitivas: PWM como fracción del techo de 6 V, duración en ms (valores de ejemplo hasta medirlos en S1 y S3)
  float av_pwm = 0.60f, al_pwm = 0.60f, re_pwm = 0.60f, giro_pwm = 0.60f;
  uint32_t av_ms = 300, al_ms = 1000, re_ms = 400;
  float gi_ms_por_grado = 11.5f, gd_ms_por_grado = 11.5f;  // recta del giro: ms = ms_0 + ms_por_grado * grados
  float giro_ms_0 = 0.0f;
  uint32_t giro_ms_min = 120, giro_ms_max = 800;
  uint32_t freno_ms = 150;    // freno corto al final de cada primitiva
  uint32_t asentado_ms = 100; // espera después del freno, antes de medir
  // sensores y pack
  float sonar_factor = 1.025f;  // sonar.factor_escala (sección 12.1)
  float pack_cal = 1.0f, pack_corte_v = 6.6f;
  // motores
  bool inv_izq = false, inv_der = false;
  float trim_izq = 1.0f, trim_der = 1.0f;
  uint32_t pwm_hz = 20000, rampa_ms = 100;
  // episodio y protecciones (sección 13.7)
  bool contacto_termina = true;  // un toque del paragolpes termina el episodio (cuenta como falla)
  uint32_t pose_intentos = 3, pose_espera_ms = 300, sin_pose_max = 5;
  uint32_t latido_max_ms = 1000, remota_espera_ms = 2000;
  char nombre[24] = "robot-rl2";
};

extern ConfigRobot cfg;

bool configCargar();                      // de LittleFS; si no hay archivo, quedan los valores por defecto
bool configGuardar();
String configTexto();                     // todas las claves, clave=valor
// Aplica un texto clave=valor (solo las claves que trae). Valida todo antes de cambiar nada.
bool configAplicar(const char *texto, String &error);
void configAplicarAHardware();            // pasa los valores a los módulos de hardware
