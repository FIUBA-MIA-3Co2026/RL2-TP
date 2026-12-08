// Contrato 1 (plan, secciones 7.1, 7.3 y 13.5): estimador de pose, memoria por sectores, observación y
// máscara. Es un porte línea por línea de pc/contrato.py, que a su vez reproduce el entorno en lote de la
// notebook en float32. No depende de Arduino: todo es float32 y <math.h>.
//
// Unidades: metros y radianes; ángulos positivos hacia la izquierda. Máscara: bit a = acción a permitida.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace contrato {

constexpr int CONTRATO = 1, OBS_N = 36, ACC_N = 5, SECT = 12;
enum Accion : int { AV = 0, AL = 1, GI = 2, GD = 3, RE = 4 };
enum Variante : uint8_t { V_AVANZADA = 0, V_SIMPLE = 1, V_NINGUNA = 2 };

// Los valores del config de entrenamiento que usa el contrato. Llegan en la sección PARA del paquete.
struct Params {
  int contrato = 0;
  bool usaParagolpes = false;  // nivel H1
  Variante variante = V_AVANZADA;
  float ds[ACC_N] = {0};
  float grilla = 0, diag = 0, alcance = 0, alcMin = 0, alcMax = 0, sonarAlEje = 0;
  int edadMax = 0, edadObjMax = 0;
  float dFreno = 0, dLargo = 0, thetaAlineado = 0;
  int reMax = 0;
  float despAv[SECT] = {0}, despAl[SECT] = {0};
  float cosJ[SECT] = {0}, sinJ[SECT] = {0};
  float dLlegada = 0, dExito = 0;
  int pasosMax = 0, contactoMax = 0;
};

// Lee el texto clave=valor. Si falta una clave o algo no cierra, devuelve false y lo dice en error.
bool parsearParams(const char *texto, size_t n, Params &p, char *error, size_t nError);

struct Estado {
  float est[3] = {0, 0, 0};  // pose estimada del eje de giro
  int edadPose = 0;          // pasos desde la última pose de la cámara
  float mDist[SECT] = {0};   // memoria fija a la arena: el sector j mira al rumbo 30°·j
  int mEdad[SECT] = {0};
  int h = 0;                 // sector al que apunta el sonar
  float sFrente = 0;         // lectura del sonar de este paso
  bool bl = false, br = false;  // paragolpes del último movimiento (solo H1)
  int accPrev = -1;
  int reSeg = 0;
  float obj[2] = {0, 0};     // objetivo medido al empezar
};

// Lectura ya corregida (metros, NAN si no hubo eco) al valor que ve el contrato: sin eco, el alcance máximo.
float lecturaASonar(const Params &p, float metros);
// Ángulo a girar hasta el rumbo vecino de la grilla (radianes, con signo).
float giroPedido(const Params &p, float psi, int accion);
float envolver(float a);

void iniciar(const Params &p, Estado &e, float sonarM, const float pose[3], const float obj[2]);
// Después de ejecutar `accion`. pose: la de la cámara, o nullptr si no llegó.
void paso(const Params &p, Estado &e, int accion, float sonarM, const float *pose, bool bl, bool br);
void objetivo(const Estado &e, float &d, float &theta);
// Arma los 36 valores y devuelve la máscara.
uint8_t observar(const Params &p, const Estado &e, float obs[OBS_N], float *d = nullptr, float *theta = nullptr);
// El robot declara la llegada: pose de este paso y distancia de d_llegada o menos.
bool llega(const Params &p, const Estado &e, bool poseRecibida);
// La acción permitida con el logit más alto. Común a todas las políticas.
int elegir(const float logits[ACC_N], uint8_t mascara);

}  // namespace contrato
