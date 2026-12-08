// Mensajes UDP entre el robot y la PC (plan, sección 13.6). pc/protocolo.py replica estas estructuras;
// pc/tests/test_protocolo.py compara tamaños y campos. Todo en little endian y sin relleno.
//
// Robot: puerto 4210. PC: 4211. El robot contesta a la dirección y al puerto de donde le llegó el HOLA.
#pragma once
#include <stdint.h>

namespace proto {

constexpr uint16_t PUERTO_ROBOT = 4210;
constexpr uint16_t PUERTO_PC = 4211;
constexpr uint8_t VERSION = 1;
constexpr int OBS_N = 36, ACC_N = 5, SECT = 12;

enum Tipo : uint8_t {
  ANUNCIO = 0x01,          // robot -> difusión o PC: quién es y cómo está
  HOLA = 0x02,             // PC -> robot: apretón de manos
  PEDIDO_POSE = 0x03,      // robot -> PC
  POSE = 0x04,             // PC -> robot
  PEDIDO_DECISION = 0x05,  // robot -> PC (modo REMOTO)
  DECISION = 0x06,         // PC -> robot
  TELEMETRIA = 0x07,       // robot -> PC, un registro por paso (también en primitivas manuales)
  CABECERA_EP = 0x08,      // robot -> PC, al empezar un episodio
  FIN_EP = 0x09,           // robot -> PC
  LATIDO = 0x0A,           // PC -> robot, cada 250 ms
  RESPUESTA = 0x0B,        // robot -> PC, a cada COMANDO
  ESTADO = 0x0C,           // robot -> PC, cada 500 ms
  COMANDO = 0x0E,          // PC -> robot
};

enum EstadoRobot : uint8_t {
  E_ARRANQUE = 0, E_REPOSO = 1, E_MANUAL = 2, E_SYSID = 3, E_EPISODIO = 4, E_PAUSA = 5, E_ACTUALIZANDO = 6, E_FALLA = 7,
};

enum Modo : uint8_t { M_NINGUNO = 0, M_A_BORDO = 1, M_REMOTO = 2, M_FIJA = 3, M_MANUAL = 4, M_SYSID = 5 };

enum Cmd : uint8_t {
  CMD_PARAR = 1,         // corta el PWM en el acto y termina lo que esté en curso
  CMD_INICIAR = 2,       // empieza un episodio
  CMD_REANUDAR = 3,      // sale de PAUSA
  CMD_PRIMITIVA = 4,     // una primitiva suelta, con medición después (MANUAL o SYSID)
  CMD_BORRAR_FALLA = 5,  // de FALLA a REPOSO
  CMD_MEDIR = 6,         // sonar y pose sin moverse
};

// Por qué terminó o se pausó algo. Va en FIN_EP, en ESTADO (pausa) y en la telemetría (corte del movimiento).
enum Motivo : uint8_t {
  MOT_NINGUNO = 0,
  MOT_LLEGADA = 1,         // el robot declaró la llegada
  MOT_CONTACTO = 2,        // paragolpes (cuenta como choque)
  MOT_TIEMPO = 3,          // 150 pasos
  MOT_PARADA = 4,          // comando de la PC
  MOT_SIN_POSE_INICIAL = 5,
  MOT_SIN_POSE = 6,        // 5 pasos seguidos sin pose
  MOT_SIN_LATIDO = 7,      // más de 1 s sin latido
  MOT_SIN_PC = 8,          // REMOTO sin respuesta en 2 s
  MOT_SONAR = 9,           // el sonar no responde
  MOT_PACK_BAJO = 10,      // pack por debajo del corte
  MOT_FAILSAFE = 11,       // el temporizador de hardware cortó el movimiento
  MOT_PARAGOLPE_CORTE = 12,  // un paragolpe cortó el avance (en la telemetría del movimiento)
  MOT_SIN_POLITICA = 13,
  MOT_ERROR = 14,
};

#pragma pack(push, 1)

struct Cabecera {
  char marca[2];  // 'R', 'L'
  uint8_t version;
  uint8_t tipo;
  uint32_t seq;
};
static_assert(sizeof(Cabecera) == 8, "Cabecera");

struct Anuncio {
  Cabecera c;
  char nombre[16];
  char version_fw[40];
  char paquete_id[12];     // 8 caracteres del SHA-256 del paquete activo, o "" si no hay
  char params_hash[12];    // 8 caracteres del SHA-256 de la sección PARA
  uint8_t estado;
  uint8_t flags;           // bit0 autoprueba ok, bit1 reinicio con motores en marcha, bit2 reinicio por tensión,
                           // bit3 PC asignada, bit4 firmware a prueba (OTA sin confirmar), bit5 paquete H1
  uint16_t v_pack_mv;
  uint32_t uptime_ms;
  uint32_t ip;             // la del robot, en orden de red
};
static_assert(sizeof(Anuncio) == 8 + 16 + 40 + 12 + 12 + 1 + 1 + 2 + 4 + 4, "Anuncio");

struct Hola {
  Cabecera c;
  uint8_t ficha[16];       // primeros 16 bytes de SHA-256("rl2-hola:" + OTA_PASSWORD)
};

struct PedidoPose {
  Cabecera c;
  uint32_t episodio;
  uint32_t paso;
  uint8_t intento;         // 1 a 3
  uint8_t relleno[3];
};

struct Pose {
  Cabecera c;
  uint32_t episodio;
  uint32_t paso;
  uint32_t cuadro;         // número de cuadro de la cámara
  uint8_t detectado;       // 0: el marcador del robot no se vio
  uint8_t hay_objetivo;    // 1 en la respuesta del paso 0
  uint8_t relleno[2];
  float x, y, psi;         // eje de giro en el marco de la arena (m, rad)
  float obj_x, obj_y;
};

struct PedidoDecision {
  Cabecera c;
  uint32_t episodio;
  uint32_t paso;
  float obs[OBS_N];
  uint8_t mascara;
  uint8_t relleno[3];
};

struct Decision {
  Cabecera c;
  uint32_t episodio;
  uint32_t paso;
  float logits[ACC_N];
};

struct Latido {
  Cabecera c;
  uint32_t t_pc_ms;
};

struct Comando {
  Cabecera c;
  uint8_t cmd;
  uint8_t modo;            // CMD_INICIAR: M_A_BORDO, M_REMOTO o M_FIJA. CMD_PRIMITIVA: M_MANUAL o M_SYSID
  uint8_t accion;          // CMD_PRIMITIVA
  uint8_t contacto_termina;  // CMD_INICIAR: 1 = el primer contacto termina el episodio
  uint32_t episodio;       // CMD_INICIAR
  uint16_t pasos_max;      // CMD_INICIAR (0 = el del paquete)
  uint16_t ms;             // CMD_PRIMITIVA: duración (0 = la de la configuración)
  float giro_deg;          // CMD_PRIMITIVA, giros: ángulo (0 = hasta el rumbo vecino de la grilla con la última pose)
  float pwm;               // CMD_PRIMITIVA: fracción del techo de 6 V (0 = la de la configuración)
};

struct Respuesta {
  Cabecera c;
  uint32_t seq_cmd;
  uint8_t codigo;          // 0 aceptado; otro valor: rechazado
  char texto[63];
};

struct Estado {
  Cabecera c;
  uint8_t estado;
  uint8_t modo;
  uint8_t motivo;          // de la pausa o del último fin
  uint8_t paragolpes;      // bit0 izquierdo, bit1 derecho (ahora)
  uint16_t v_pack_mv;
  int8_t rssi;
  uint8_t flags;           // como en Anuncio
  uint32_t episodio;
  uint16_t paso;
  uint16_t relleno;
  uint32_t uptime_ms;
  uint32_t ult_latido_ms;  // hace cuánto llegó el último latido
};

struct CabeceraEp {
  Cabecera c;
  uint32_t episodio;
  uint8_t modo;
  uint8_t contacto_termina;
  uint16_t pasos_max;
  char version_fw[40];
  char paquete_id[12];
  char params_hash[68];
  uint16_t largo_config;
  char config[1300];       // configuración del robot, clave=valor (se mandan largo_config bytes)
};

struct FinEp {
  Cabecera c;
  uint32_t episodio;
  uint16_t pasos;
  uint8_t motivo;
  uint8_t relleno;
  float d_est;             // distancia al objetivo que calculó el robot al final
};

// Registro de un paso (apéndice C del plan). El paso t lleva el movimiento que llevó al robot hasta ahí
// (la acción del paso t - 1), lo medido después, la observación, la máscara, los logits y la acción elegida.
struct Telemetria {
  Cabecera c;
  uint32_t episodio;
  uint32_t paso;
  uint32_t t_ms;
  uint8_t modo;
  uint8_t accion_previa;   // la ejecutada para llegar a este paso; 255 en el paso 0
  uint8_t mascara;
  uint8_t accion;          // la elegida en este paso; 255 si el episodio termina acá
  float obs[OBS_N];
  float logits[ACC_N];
  // movimiento de la acción previa
  int16_t pwm_izq, pwm_der;  // milésimos del PWM máximo, con signo
  uint16_t dur_ms;           // duración real del tramo con motores
  uint8_t corte;             // Motivo, si el movimiento se cortó antes
  uint8_t paragolpes;        // bit0/bit1 durante el movimiento, bit2/bit3 al medir
  int32_t giro_pedido_mdeg;
  // medición
  uint16_t eco_us[3];
  float sonar_m;             // lo que entró al contrato (corregido, recortado; 1,5 sin eco)
  uint8_t sonar_estado;      // de la mediana: 0 ok, 1 sin eco, 2 sin respuesta, 3 eco trabado
  uint8_t pose_intentos;     // pedidos que hicieron falta; 0 si no llegó
  uint8_t edad_pose;
  uint8_t re_seguidos;
  float pose_rx[3];
  uint32_t cuadro;
  float pose_est[3];
  float obj_d, obj_theta;
  uint16_t t_mover_ms, t_frenar_ms, t_medir_ms, t_pose_ms;
  uint32_t t_inferencia_us;  // contrato + red
  uint16_t v_bat_mv;
  uint8_t politica;          // Modo
  uint8_t fin;               // Motivo si el episodio termina en este paso
  float mem_dist[SECT];
  uint8_t mem_edad[SECT];
};

#pragma pack(pop)

static_assert(sizeof(Telemetria) == 8 + 16 + 4 * 36 + 4 * 5 + 8 + 4 + 6 + 4 + 4 + 12 + 4 + 12 + 8 + 8 + 4 + 2 + 2 + 48 + 12,
              "Telemetria");

// Tamaños fijos: pc/protocolo.py usa los mismos y pc/tests/test_protocolo.py los comprueba.
static_assert(sizeof(Hola) == 24, "Hola");
static_assert(sizeof(PedidoPose) == 20, "PedidoPose");
static_assert(sizeof(Pose) == 44, "Pose");
static_assert(sizeof(PedidoDecision) == 164, "PedidoDecision");
static_assert(sizeof(Decision) == 36, "Decision");
static_assert(sizeof(Latido) == 12, "Latido");
static_assert(sizeof(Comando) == 28, "Comando");
static_assert(sizeof(Respuesta) == 76, "Respuesta");
static_assert(sizeof(Estado) == 32, "Estado");
static_assert(sizeof(CabeceraEp) == 1438, "CabeceraEp");
static_assert(sizeof(FinEp) == 20, "FinEp");
static_assert(sizeof(Anuncio) == 100, "Anuncio (tamaño)");
static_assert(sizeof(Telemetria) == 326, "Telemetria (tamaño)");

}  // namespace proto
