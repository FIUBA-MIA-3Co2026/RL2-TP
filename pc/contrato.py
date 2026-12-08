"""Contrato 1 en numpy float32: estimador de pose, memoria por sectores, observación y máscara.

Hace la misma cuenta que el entorno en lote de la notebook (`EntornoLote`, en float32) y que el firmware
(`firmware/robot/src/contrato/contrato.cpp`). Los parámetros vienen del paquete `.pol` (sección PARA), así
que el robot, la PC y el simulador usan los mismos valores con que se entrenó el modelo.

Unidades: metros y radianes. Ángulos positivos hacia la izquierda. Máscara: bit a = acción a permitida.

Uso típico (lo mismo que hace el robot en cada paso):

    p = Params(texto_para)
    e = Estado()
    iniciar(p, e, sonar_m, pose, objetivo)            # paso 0
    obs, mascara, d, theta = observar(p, e)
    ...
    paso(p, e, accion, sonar_m, pose_o_None, bl, br)   # pasos siguientes
"""
import numpy as np

AV, AL, GI, GD, RE = range(5)
NOMBRES_ACC = ("AV", "AL", "GI", "GD", "RE")
CONTRATO, OBS_N, ACC_N, SECTORES = 1, 36, 5, 12
f32 = np.float32


class Params:
    """Parámetros del contrato, leídos del texto clave=valor de la sección PARA del paquete."""

    def __init__(self, texto):
        self.texto = texto
        kv = {}
        for linea in texto.splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#"):
                k, v = linea.split("=", 1)
                kv[k.strip()] = v.strip()
        self.kv = kv
        lista = lambda k: np.array([float(x) for x in kv[k].split(",")], dtype=np.float64).astype(f32)
        num = lambda k: f32(float(kv[k]))
        self.contrato = int(kv["contrato"])
        self.nivel = kv["nivel"]
        self.variante = kv["mascara.variante"]
        self.ds = lista("ds")
        self.grilla, self.diag, self.alcance = num("grilla"), num("diag"), num("alcance")
        self.alc_min, self.alc_max, self.sonar_al_eje = num("alc_min"), num("alc_max"), num("sonar_al_eje")
        self.edad_max, self.edad_obj_max = int(kv["edad_max"]), int(kv["edad_obj_max"])
        self.d_freno, self.d_largo, self.theta_alineado = num("d_freno"), num("d_largo"), num("theta_alineado")
        self.re_max = int(kv["re_max"])
        self.desp_av, self.desp_al = lista("despeje.AV"), lista("despeje.AL")
        self.cosJ, self.sinJ = lista("cosJ"), lista("sinJ")
        self.d_llegada = num("d_llegada")
        self.pasos_max, self.contacto_max = int(kv["pasos_max"]), int(kv["contacto_max"])
        assert self.contrato == CONTRATO and int(kv["sectores"]) == SECTORES
        assert self.variante in ("avanzada", "simple", "ninguna") and self.nivel in ("H0", "H1")

    @property
    def usa_paragolpes(self):
        return self.nivel == "H1"


class Estado:
    """Lo que el robot recuerda entre pasos."""

    def __init__(self):
        self.est = np.zeros(3, f32)           # pose estimada del eje de giro (x, y, psi)
        self.edad_pose = 0                    # pasos desde la última pose de la cámara
        self.m_dist = np.zeros(SECTORES, f32)  # memoria fija a la arena: el sector j mira al rumbo 30°·j
        self.m_edad = np.zeros(SECTORES, np.int64)
        self.h = 0                            # sector al que apunta el sonar
        self.s_frente = f32(0)                # lectura del sonar de este paso
        self.bl = self.br = False             # paragolpes del último movimiento (solo H1)
        self.acc_prev = -1
        self.re_seg = 0
        self.obj = np.zeros(2, f32)           # objetivo medido al empezar


def envolver(a):
    a = f32(a)
    return f32(np.arctan2(np.sin(a), np.cos(a)))


def lectura_a_sonar(p, metros):
    """Lectura del robot (ya corregida por sonar.factor_escala) al valor que ve el contrato.
    Sin eco: el alcance máximo, como las lecturas perdidas del simulador."""
    if metros is None or not np.isfinite(metros):
        return p.alc_max
    return f32(min(max(f32(metros), p.alc_min), p.alc_max))


def _sector(p, psi):
    return int(np.rint(f32(psi) / p.grilla)) % SECTORES


def _insertar(p, e, s):
    e.h = _sector(p, e.est[2])
    e.m_dist[e.h] = f32(s) + p.sonar_al_eje
    e.m_edad[e.h] = 0
    e.s_frente = f32(s)


def giro_pedido(p, psi, accion):
    """Ángulo a girar hasta el rumbo vecino de la grilla (radianes, con signo). Igual que SimuladorLote.mover."""
    sgn = f32(1) if accion == GI else (f32(-1) if accion == GD else f32(0))
    psi = f32(psi)
    return f32((f32(np.rint(psi / p.grilla)) + sgn) * p.grilla - psi)


def iniciar(p, e, sonar_m, pose, objetivo):
    """Paso 0: al empezar siempre hay pose. Memoria vacía salvo la lectura del frente."""
    e.est = np.asarray(pose, f32).copy()
    e.edad_pose = 0
    e.obj = np.asarray(objetivo, f32).copy()
    e.m_dist[:] = p.alcance
    e.m_edad[:] = p.edad_max
    _insertar(p, e, lectura_a_sonar(p, sonar_m))
    e.bl = e.br = False
    e.acc_prev, e.re_seg = -1, 0


def paso(p, e, accion, sonar_m, pose, bl=False, br=False):
    """Después de ejecutar `accion`: estimador, memoria y estado para la observación siguiente.
    pose: (x, y, psi) de la cámara, o None si no llegó. bl, br: paragolpes durante el movimiento."""
    s = lectura_a_sonar(p, sonar_m)
    xe, ye, pe = e.est
    if pose is not None:
        est = np.asarray(pose, f32).copy()
        e.edad_pose = 0
    else:
        ds = p.ds[accion]
        if accion in (GI, GD):
            psi = envolver(pe + giro_pedido(p, pe, accion))
        else:
            psi = pe
        est = np.array([xe + ds * np.cos(pe), ye + ds * np.sin(pe), psi], f32)
        e.edad_pose += 1
    dx, dy = f32(est[0] - xe), f32(est[1] - ye)
    e.est = est
    # memoria: avanzar corre las distancias; todo envejece un paso; lo vencido pasa a "sin dato"
    proj = dx * p.cosJ + dy * p.sinJ
    vigente = e.m_edad < p.edad_max
    e.m_dist = np.where(vigente, np.maximum(e.m_dist - proj, f32(0)), e.m_dist).astype(f32)
    e.m_edad = np.minimum(e.m_edad + 1, p.edad_max)
    e.m_dist = np.where(e.m_edad < p.edad_max, e.m_dist, p.alcance).astype(f32)
    _insertar(p, e, s)
    usa = p.usa_paragolpes
    e.bl, e.br = bool(bl) and usa, bool(br) and usa
    e.re_seg = e.re_seg + 1 if accion == RE else 0
    e.acc_prev = int(accion)


def objetivo(e):
    d = e.obj - e.est[:2]
    dist = f32(np.sqrt(d[0] * d[0] + d[1] * d[1]))
    theta = envolver(f32(np.arctan2(d[1], d[0])) - e.est[2])
    return dist, theta


def vista(e):
    idx = (e.h + np.arange(SECTORES)) % SECTORES
    return e.m_dist[idx], e.m_edad[idx]


def mascara(p, s, vd, ve, bl, br, theta, edad_pose, re_seg):
    """Las máscaras de la notebook (mascara_lote) para un solo robot. Devuelve 5 booleanos."""
    if p.variante == "ninguna":
        return [True] * 5
    freno = bool(s < p.d_freno)
    re = freno and re_seg < p.re_max
    if p.variante == "simple":
        return [not freno, not freno, True, True, re]
    obj_ok = edad_pose <= p.edad_obj_max
    av = al = not freno
    for k in (1, 11):
        c = ve[k] >= p.edad_max or vd[k] < p.desp_av[k]
        av, al = av and not c, al and not c and not (vd[k] < p.desp_al[k])
    for k in (2, 10):
        c = ve[k] < p.edad_max and vd[k] < p.desp_av[k]
        av, al = av and not c, al and not c
    al = al and not (s < p.d_largo)
    poda = av and obj_ok
    alineado = abs(theta) <= p.theta_alineado
    m = [av, al, not (poda and (alineado or theta <= 0)), not (poda and (alineado or theta > 0)), re]
    if bl or br:
        m = [False, False, not (bl and not br), not (br and not bl), re_seg < p.re_max]
    if not any(m):
        m[GD if (obj_ok and theta < 0) else GI] = True
    return m


def observar(p, e):
    """Los 36 valores, la máscara (entero de 5 bits), y la distancia y el ángulo al objetivo."""
    vd, ve = vista(e)
    d, theta = objetivo(e)
    o = np.empty(OBS_N, f32)
    o[0] = f32(2) * min(d / p.diag, f32(1)) - f32(1)
    o[1], o[2] = np.sin(theta), np.cos(theta)
    o[3] = f32(1) if e.edad_pose == 0 else f32(-1)
    o[4] = f32(2) * f32(min(e.edad_pose, p.edad_obj_max)) / f32(p.edad_obj_max) - f32(1)
    o[5:17] = f32(2) * np.clip(vd / p.alcance, f32(0), f32(1)) - f32(1)
    o[17:29] = f32(2) * ve.astype(f32) / f32(p.edad_max) - f32(1)
    o[29] = f32(1) if e.bl else f32(-1)
    o[30] = f32(1) if e.br else f32(-1)
    o[31:36] = 0
    if e.acc_prev >= 0:
        o[31 + e.acc_prev] = 1
    m = mascara(p, e.s_frente, vd, ve, e.bl, e.br, theta, e.edad_pose, e.re_seg)
    bits = sum(1 << a for a in range(ACC_N) if m[a])
    return o, bits, d, theta


def llega(p, e, pose_recibida):
    """El robot declara la llegada: pose de este paso y distancia medida de 0,12 m o menos."""
    d, _ = objetivo(e)
    return bool(pose_recibida) and bool(d <= p.d_llegada)


def elegir(logits, bits):
    """La acción permitida con el logit más alto. Común a todas las políticas."""
    mejor = -1
    for a in range(ACC_N):
        if (bits >> a) & 1 and (mejor < 0 or logits[a] > logits[mejor]):
            mejor = a
    return mejor
