#!/usr/bin/env python3
"""Diagramas de la revisión 3: cámara cenital, sonar fijo y giro del chasis para mirar.
Uso: gen_svgs_v2.py <carpeta de salida>. Reutiliza los ayudantes de gen_svgs.py."""
import inspect
import math
import sys
from pathlib import Path

import gen_svgs
from gen_svgs import D, KIND, INK, SUB, LINE, FRAME, sector, wrap, d08


def d01():
    d = D("01_vision_general", 1000, 420, "Del simulador al robot: cuatro etapas y un lazo de calibración",
          "Azul: simulación y entrenamiento · Violeta: evidencia de auditoría · Naranja: robot real")
    xs, w, y, h = [28, 272, 516, 760], 212, 90, 166
    data = [
        ("1 · Simulador 2D propio", "Movimiento por pasos, sonar por rayos, cámara cenital con ruido y mapas "
         "aleatorios. En PyTorch: miles de entornos a la vez en la GPU.", "sim"),
        ("2 · Entrenamiento auditable", "MaskablePPO de SB3 con curriculum y aleatorización de dominio. "
         "Cinco semillas por variante, en una sola notebook.", "sim"),
        ("3 · Exportación y paridad", "Pesos del actor a un header en C. Vectores dorados: mismos logits "
         "en la PC y en el ESP32.", "audit"),
        ("4 · Robot real", "ESP32-S3 con sonar fijo; la cámara cenital le da su pose. Gira para mirar; en cada "
         "paso mueve, frena, mide y decide.", "real"),
    ]
    for x, (t, b, k) in zip(xs, data):
        d.box(x, y, w, h, t, b, k)
    for x in xs[:-1]:
        d.arrow([(x + w, 173), (x + w + 32, 173)])
    d.arrow([(866, 256), (866, 304), (134, 304), (134, 256)], color=KIND["real"][1])
    d.text(500, 297, "Identificación del sistema: se mide el robot real y se ajustan los rangos de aleatorización",
           12.5, fill=KIND["real"][1], anchor="middle")
    d.box(28, 334, 700, 60, "Evidencia de auditoría",
          "Config única · semillas · versiones · hashes · logs por semilla · notebook ejecutada", "audit")
    d.box(760, 334, 212, 60, "Logs de cada ensayo", "Telemetría, poses y video", "real")
    return d


def d02():
    src = inspect.getsource(gen_svgs.d02)
    for a, b in [
        ("Motores, retardos, ruido y fallas, por episodio y por paso.",
         "Tamaño de los pasos, sonar, cámara cenital y fallas, por episodio y paso."),
        ("Primitiva → (v, ω) → pose; choque contra paredes y cajas.",
         "Primitiva → desplazamiento con ruido; choque contra paredes y cajas."),
        ("Sonar por rayos con barrido; localización con ruido y retardo.",
         "Sonar al frente, pose de la cámara cenital y memoria por sectores."),
        ("Observación → 6 logits, uno por acción.", "Observación → 5 logits, uno por acción."),
    ]:
        assert a in src, a
        src = src.replace(a, b)
    ns = dict(vars(gen_svgs))
    exec(src, ns)
    return ns["d02"]()


def d03():
    d = D("03_modelo", 1000, 540, "Modelo: 36 entradas, dos capas de 64 y una máscara antes de elegir",
          "Configuración base H0. El actor tiene 6.853 parámetros (~27 KB en float32); el crítico no se exporta")
    obs = [
        ("Objetivo (5)", "d, sen θ, cos θ, vigente, edad"),
        ("Sonar (24)", "12 sectores: distancia y edad"),
        ("Paragolpes (2)", "izquierdo y derecho (0 si no hay)"),
        ("Acción previa (5)", "one-hot de la última acción"),
    ]
    for i, (t, b) in enumerate(obs):
        d.box(28, 96 + 68 * i, 250, 58, t, b, "real", size=12, tsize=13.5, pad=9)
    d.arrow([(153, 358), (153, 384)])
    d.box(28, 384, 250, 88, "Un solo instante: 36 valores", "La memoria por sectores cumple el papel de los dos "
          "instantes del paper. Todo en [−1, 1]", "real", size=12, tsize=13.5, pad=9)
    d.container(330, 84, 300, 290, "Actor (se exporta al ESP32)", "sim")
    for i, (t, b) in enumerate([("Lineal 36 → 64 + tanh", "2.368 parámetros"),
                                ("Lineal 64 → 64 + tanh", "4.160 parámetros"),
                                ("Lineal 64 → 5", "325 parámetros; salida: logits")]):
        d.box(346, 122 + 74 * i, 268, 58, t, b, "plain", size=12, tsize=13.5, pad=9)
    d.arrow([(480, 180), (480, 196)])
    d.arrow([(480, 254), (480, 270)])
    d.line([(278, 417), (304, 417)])
    d.arrow([(304, 417), (304, 151), (346, 151)])
    d.arrow([(304, 417), (304, 455), (330, 455)])
    d.box(330, 400, 300, 110, "Crítico (solo entrenamiento)",
          "MLP aparte 36 → 64 → 64 → 1 que estima V(s) para calcular la ventaja con GAE. No va al robot.", "soft",
          dash=True)
    d.box(682, 96, 290, 84, "Máscara por reglas", "Sonar, memoria, paragolpes y objetivo → 5 bits "
          "(1 = permitida).", "audit")
    d.box(682, 214, 290, 64, "Logits enmascarados", "logit ← −∞ donde la máscara vale 0", "plain")
    d.box(682, 312, 290, 94, "Acción", "Entrenamiento: muestreo de la categórica. Robot: argmax, determinista.",
          "plain")
    d.arrow([(614, 299), (656, 299), (656, 246), (682, 246)])
    d.arrow([(827, 180), (827, 214)], color=KIND["audit"][1])
    d.arrow([(827, 278), (827, 312)])
    d.box(682, 420, 290, 90, "Lo que va al ESP32",
          "El actor, la máscara, el estimador de pose y la memoria, portados a C y verificados con vectores "
          "dorados.", "audit")
    return d


def d04():
    d = D("04_hardware", 1000, 590, "Hardware: el robot lleva solo el sonar; la cámara va sobre la arena",
          "Borde continuo: lo que ya tenés o se imprime · Borde punteado: opcional · La PC y la cámara son parte del lazo")
    d.container(28, 84, 600, 478, "Robot (chasis de 3 ruedas: 2 motrices y una rueda loca)", "real")
    d.container(668, 84, 304, 478, "PC + cámara cenital (fuera del robot)", "pc")
    d.box(44, 120, 200, 80, "Sonar HC-SR04", "Fijo al frente. Eco: divisor a 3,3 V", "plain", size=12)
    d.box(260, 120, 170, 80, "Marcador impreso", "Arriba del robot. Lo ve la cámara", "plain", size=12)
    d.box(446, 120, 166, 80, "2 microswitches", "Paragolpes izq. y der. (H1)", "plain", dash=True, size=12)
    d.box(248, 250, 180, 126, "ESP32-S3", "En cada paso: mover, frenar, medir y decidir. Memoria, máscara y red "
          "a bordo. WiFi.", "real", size=12)
    d.box(44, 250, 160, 76, "Driver puente H", "2 canales: PWM + dirección", "plain", size=12)
    d.box(44, 350, 74, 56, "Motor izq.", None, "plain", tsize=12.5, pad=8)
    d.box(130, 350, 74, 56, "Motor der.", None, "plain", tsize=12.5, pad=8)
    d.box(44, 450, 160, 76, "Batería de motores", "2S Li-ion o 4 a 6 AA", "plain", size=12)
    d.box(248, 450, 180, 76, "Regulador 5 V y 3,3 V", "ESP32 y sonar", "plain", size=12)
    for line_y, s in ((400, "El robot no lleva cámara"), (416, "ni servo: gira sobre su"), (432, "eje para mirar."),
                      (478, "Masa común entre todas"), (494, "las fuentes. Capacitor"), (510, "cerca del ESP32.")):
        d.text(462, line_y, s, 12, fill=SUB)
    d.arrow([(144, 200), (144, 225), (290, 225), (290, 250)])
    d.arrow([(529, 200), (529, 225), (400, 225), (400, 250)])
    d.arrow([(248, 285), (204, 285)])
    d.arrow([(81, 326), (81, 350)])
    d.arrow([(167, 326), (167, 350)])
    d.arrow([(124, 450), (124, 326)], dash=True)
    d.arrow([(204, 485), (248, 485)], dash=True)
    d.arrow([(338, 450), (338, 376)], dash=True)
    d.box(684, 116, 272, 74, "Cámara cenital", "Fija sobre la arena, conectada a la PC", "plain", size=12)
    d.box(684, 204, 272, 84, "Localizador", "OpenCV: pose del robot (x, y, rumbo) y posición del objetivo",
          "plain", size=12)
    d.box(684, 302, 272, 84, "Registrador y árbitro", "Guarda telemetría, poses y video; decide llegada, choque "
          "y tiempo", "plain", size=12)
    d.box(684, 400, 272, 74, "PC en el lazo (etapa 1)", "Corre la política con el sonar del robot", "plain", size=12)
    d.box(684, 488, 272, 58, "Notebook de análisis", "Simulación contra real", "plain", size=12)
    grn, org = KIND["pc"][1], KIND["real"][1]
    d.arrow([(820, 190), (820, 204)])
    d.arrow([(684, 262), (428, 262)], color=grn)
    d.text(556, 254, "WiFi: pose en cada paso", 12, fill=grn, anchor="middle")
    d.arrow([(428, 340), (684, 340)], color=org)
    d.text(556, 358, "WiFi: pedido de pose y telemetría", 12, fill=org, anchor="middle")
    d.text(44, 549, "Línea punteada: alimentación. El marcador no se conecta: la cámara lo ve desde arriba.", 12, fill=SUB)
    return d


def d05():
    d = D("05_arena_y_sensores", 1000, 580, "Arena vista desde arriba: lo que simula el entorno",
          "Es también lo que ve la cámara cenital. Esquema fuera de escala; las medidas se confirman con el robot armado")
    ax, ay, aw, ah = 40, 92, 560, 420
    grn = KIND["pc"][1]
    d.rect(ax, ay, aw, ah, fill="#fafaf9", stroke=INK, rx=2, sw=3)
    for x, y in ((ax + 8, ay + 8), (ax + aw - 30, ay + 8), (ax + 8, ay + ah - 30), (ax + aw - 30, ay + ah - 30)):
        d.rect(x, y, 22, 22, fill="#ffffff", stroke=grn, rx=1, sw=1.5)
        d.rect(x + 6, y + 6, 10, 10, fill=grn, stroke=grn, rx=0, sw=0)
    for x, y, w, h in ((235, 140, 90, 64), (395, 255, 62, 118), (120, 395, 96, 52)):
        d.rect(x, y, w, h, fill="#d6d3d1", stroke="#57534e", rx=2, sw=1.5)
    d.raw('<circle cx="490" cy="165" r="34" fill="#d6d3d1" stroke="#57534e" stroke-width="1.5"/>')
    rx_, ry_, head = 130, 265, 8
    blue, org = KIND["sim"][1], KIND["real"][1]
    d.raw(f'<path d="{sector(rx_, ry_, head, 15, 105)}" fill="{blue}" fill-opacity="0.28" stroke="{blue}" '
          f'stroke-width="1" stroke-opacity="0.7"/>')
    tx, ty = 500, 450
    d.raw(f'<circle cx="{tx}" cy="{ty}" r="30" fill="{org}" fill-opacity="0.12" stroke="{org}" stroke-width="1.5" '
          f'stroke-dasharray="5 4"/>')
    d.rect(tx - 10, ty - 10, 20, 20, fill="#ffffff", stroke=org, rx=1, sw=1.5)
    d.rect(tx - 5, ty - 5, 10, 10, fill=org, stroke=org, rx=0, sw=0)
    d.line([(rx_, ry_), (tx - 12, ty - 6)], color=org, dash=True)
    d.raw(f'<circle cx="{rx_}" cy="{ry_}" r="26" fill="#ffffff" stroke="{INK}" stroke-width="2"/>')
    hx, hy = rx_ + 26 * math.cos(math.radians(head)), ry_ + 26 * math.sin(math.radians(head))
    d.line([(rx_ + 13 * math.cos(math.radians(head)), ry_ + 13 * math.sin(math.radians(head))),
            (round(hx, 1), round(hy, 1))], color=INK, sw=2.5)
    d.raw(f'<rect x="{rx_ - 9}" y="{ry_ - 9}" width="18" height="18" fill="#ffffff" stroke="{grn}" stroke-width="1.5" '
          f'transform="rotate({head} {rx_} {ry_})"/>')
    d.raw(f'<rect x="{rx_ - 4}" y="{ry_ - 4}" width="8" height="8" fill="{grn}" '
          f'transform="rotate({head} {rx_} {ry_})"/>')
    ang_t = math.degrees(math.atan2(ty - ry_, tx - rx_))
    a0, a1 = math.radians(head), math.radians(ang_t)
    r = 64
    d.raw(f'<path d="M{rx_ + r * math.cos(a0):.1f} {ry_ + r * math.sin(a0):.1f}A{r} {r} 0 0 1 '
          f'{rx_ + r * math.cos(a1):.1f} {ry_ + r * math.sin(a1):.1f}" fill="none" stroke="{org}" stroke-width="1.8"/>')
    d.text(204, 293, "θ", 15, bold=True, fill=org)
    d.text(300, 372, "d", 15, bold=True, fill=org)
    d.text(rx_, ry_ + 48, "robot", 12, fill=INK, anchor="middle")
    d.text(tx, ty - 38, "objetivo", 12, fill=org, anchor="middle")
    d.text(168, 426, "caja", 12, fill="#44403c", anchor="middle")
    d.text(252, 222, "sonar", 12, fill=blue, anchor="middle")
    d.text(320, 538, "1,6 m (a confirmar)", 12, fill=SUB, anchor="middle")
    items = [
        ("sim", "Sonar fijo", "Cono de ±15° hacia adelante. Devuelve el eco más cercano; falla si la superficie "
         "está muy oblicua. Para mirar a un lado, el robot gira."),
        ("pc", "Cámara cenital", "Ve los marcadores: cuatro en las esquinas, uno sobre el robot y uno en el "
         "objetivo. Da posición y rumbo del robot. No informa obstáculos."),
        ("real", "Objetivo", "Marcador plano en el piso. Llegar es quedar a 12 cm o menos de su centro: el "
         "robot termina encima."),
        ("soft", "Obstáculos", "Cajas y cilindros de 10 a 30 cm, rígidos y apenas más altos que el sonar, para "
         "que no tapen el marcador del robot."),
    ]
    y = 92
    for kind, t, b in items:
        d.box(630, y, 342, 104, t, b, kind, size=12, tsize=13.5, pad=10)
        y += 116
    return d


def d06():
    d = D("06_mascara", 1000, 674, "Máscara de acciones: reglas fijas que la red no puede violar",
          "Se evalúan en orden, de arriba hacia abajo. Los umbrales son valores iniciales, a ajustar con el robot real")
    rows = [
        ("Paragolpes activo (solo con microswitches, nivel H1)",
         "Bloquea AV y AL. Habilita RE. Bloquea el giro hacia el lado tocado. No sigue evaluando.", "real"),
        ("Frente a menos de d_freno (15 cm)", "Bloquea AV y AL. Habilita RE, como máximo dos veces seguidas.",
         "plain"),
        ("Costados a ±30° sin mirar, o algo cerca a ±30° o a ±60°",
         "Bloquea AV y AL: antes de avanzar hay que girar y mirar los hombros.", "plain"),
        ("Frente a menos de d_largo (45 cm), o costados justos",
         "Bloquea AL: solo se avanza de a pasos cortos.", "plain"),
        ("Se puede avanzar y hay pose de la cámara de hace 10 pasos o menos",
         "Poda por objetivo: si |θ| ≤ 15°, bloquea GI y GD. Si el objetivo está a un lado, bloquea el giro hacia "
         "el otro.", "sim"),
        ("Quedó todo bloqueado", "Habilita el giro hacia el lado del objetivo. La máscara nunca queda vacía: hay un "
         "test de propiedad que lo comprueba.", "audit"),
    ]
    y = 92
    for i, (c, e, k) in enumerate(rows):
        d.raw(f'<circle cx="46" cy="{y + 35}" r="15" fill="#ffffff" stroke="{LINE}" stroke-width="1.5"/>')
        d.text(46, y + 40, str(i + 1), 14, bold=True, anchor="middle")
        d.box(78, y, 372, 70, "Si…", c, k, size=13, tsize=12.5, pad=10)
        d.arrow([(450, y + 35), (490, y + 35)])
        d.box(490, y, 482, 70, "Entonces…", e, k, size=13, tsize=12.5, pad=10)
        if i < len(rows) - 1:
            d.arrow([(46, y + 50), (46, y + 69)])
        y += 84
    d.text(28, 614, "Acciones: AV avance corto (8 cm) · AL avance largo (24 cm) · GI giro de 30° a la izquierda · "
           "GD giro de 30° a la derecha · RE retroceso (6 cm).", 12.5, fill=SUB)
    d.text(28, 634, "Ninguna lectura del sonar bloquea un giro: al girar en el lugar el robot no sale de su círculo "
           "de barrido. Mirar es siempre seguro.", 12.5, fill=SUB)
    d.text(28, 654, "RE arranca bloqueada: retroceder es ir a ciegas. Solo la habilitan las reglas 1 y 2.", 12.5,
           fill=SUB)
    return d


def d07():
    d = D("07_lazo_control", 1000, 430, "Un paso de decisión: mover, frenar, medir y decidir",
          "Tiempos de diseño para un avance corto, a medir en el robot. El simulador usa este mismo paso")
    x0, sc = 150, 1.14

    def X(ms):
        return x0 + ms * sc

    lanes = ["Motores", "Sonar", "Pose (PC)", "Control", "Telemetría"]
    for i, name in enumerate(lanes):
        y = 104 + 48 * i
        d.text(28, y + 18, name, 13.5, bold=True)
        d.line([(x0, y + 34), (X(700), y + 34)], color=FRAME, sw=1)
    for ms in range(0, 701, 100):
        d.line([(X(ms), 96), (X(ms), 344)], color=FRAME, sw=1)
        d.text(X(ms), 362, f"{ms} ms", 12, fill=SUB, anchor="middle")

    def bar(lane, a, b, label, kind, inside=True, left=False):
        y = 104 + 48 * lane
        d.rect(X(a), y, (b - a) * sc, 26, kind=kind, rx=5)
        if inside:
            d.text(X(a) + (b - a) * sc / 2, y + 17.5, label, 12, anchor="middle")
        elif left:
            d.text(X(a) - 8, y + 17.5, label, 12, fill=SUB, anchor="end")
        else:
            d.text(X(b) + 8, y + 17.5, label, 12, fill=SUB)

    bar(0, 0, 320, "primitiva: avance corto de 8 cm", "real")
    bar(0, 320, 470, "freno y asentado", "plain")
    bar(1, 470, 620, "3 disparos, mediana", "real")
    bar(2, 470, 640, "pedido y respuesta", "pc")
    bar(3, 640, 660, "pose → memoria → observación → máscara → red", "sim", inside=False, left=True)
    bar(4, 660, 700, "registro del paso", "audit", inside=False, left=True)
    d.text(28, 394, "Se mide con el robot quieto: el sonar apunta a un rumbo conocido y el retardo de la cámara no "
           "importa.", 12.5, fill=SUB)
    d.text(28, 412, "Un avance largo o un giro solo cambian la duración del primer tramo. El paso completo dura "
           "entre 0,6 y 1,4 s.", 12.5, fill=SUB)
    return d


def d09():
    d = D("09_sim2real", 1000, 412, "Sim2real como lazo: cada ensayo real corrige el simulador",
          "Naranja: se hace con el robot · Azul: simulación · Violeta: verificación · Verde: análisis en la PC")
    xs, w, h = [28, 272, 516, 760], 212, 108
    r1 = [("1 · Medir el robot", "Desplazamiento de cada primitiva, ruido del sonar y error de la cámara cenital.", "real"),
          ("2 · Ajustar el simulador", "Valores nominales y rangos de aleatorización salen de las mediciones.",
           "sim"),
          ("3 · Entrenar y evaluar", "Notebook auditable; mapas fijos que copian la arena real.", "sim"),
          ("4 · Exportar y verificar", "Pesos a C; vectores dorados; mismos logits que en la PC.", "audit")]
    r2 = [("8 · Medir la brecha", "Éxito y trayectorias, simulación contra real.", "pc"),
          ("7 · Ensayos reales", "30 intentos por política; la cámara cenital hace de árbitro.", "real"),
          ("6 · Red en el ESP32", "Memoria, máscara y red a bordo; la PC solo manda la pose.", "real"),
          ("5 · PC en el lazo", "La red corre en la PC con el sonar que manda el robot.", "real")]
    for x, (t, b, k) in zip(xs, r1):
        d.box(x, 92, w, h, t, b, k, size=12)
    for x, (t, b, k) in zip(xs, r2):
        d.box(x, 274, w, h, t, b, k, size=12)
    for x in xs[:-1]:
        d.arrow([(x + w, 146), (x + w + 32, 146)])
        d.arrow([(x + w + 32, 328), (x + w, 328)])
    d.arrow([(866, 200), (866, 274)])
    d.arrow([(134, 274), (134, 238), (378, 238), (378, 200)], color=KIND["pc"][1])
    d.text(256, 231, "repetir hasta cerrar la brecha", 12, fill=KIND["pc"][1], anchor="middle")
    return d


def d10():
    return gen_svgs.d10()


def d11():
    d = D("11_girar_para_mirar", 1000, 470, "Girar para mirar: el chasis hace de servo y la memoria guarda lo visto",
          "Vista desde arriba. Cada cuña es una lectura del sonar; el número es su antigüedad en pasos")
    blue = KIND["sim"][1]
    panels = [
        (170, "Paso 1 · mira al frente", [(-90, 0, 100)], -90),
        (500, "Paso 2 · GI: gira 30° a la izquierda", [(-90, 1, 100), (-120, 0, 60)], -120),
        (830, "Paso 3 · GI otra vez", [(-90, 2, 100), (-120, 1, 60), (-150, 0, 100)], -150),
    ]
    cy, R = 262, 112
    for cx, title, wedges, head in panels:
        d.text(cx, 100, title, 13.5, bold=True, anchor="middle")
        d.raw(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="#ffffff" stroke="{FRAME}" stroke-width="1.5"/>')
        for k in range(12):
            a = math.radians(-90 + 15 + 30 * k)
            d.line([(cx, cy), (round(cx + R * math.cos(a), 1), round(cy + R * math.sin(a), 1))], color=FRAME, sw=1)
        for ang, age, r in wedges:
            op = {0: 0.42, 1: 0.24, 2: 0.12}[age]
            d.raw(f'<path d="{sector(cx, cy, ang, 15, r)}" fill="{blue}" fill-opacity="{op}" stroke="{blue}" '
                  f'stroke-width="1" stroke-opacity="0.7"/>')
        ox, oy = cx + 84 * math.cos(math.radians(-120)), cy + 84 * math.sin(math.radians(-120))
        d.raw(f'<rect x="{ox - 27:.1f}" y="{oy - 19:.1f}" width="54" height="38" rx="2" fill="#d6d3d1" '
              f'stroke="#57534e" stroke-width="1.5" transform="rotate(-30 {ox:.1f} {oy:.1f})"/>')
        for ang, age, r in wedges:
            rr = r * 0.62 if r > 80 else r * 0.70
            if r > 80:
                rr = 92
            lx, ly = cx + rr * math.cos(math.radians(ang)), cy + rr * math.sin(math.radians(ang))
            if r <= 80:
                lx, ly = cx + 44 * math.cos(math.radians(ang)), cy + 44 * math.sin(math.radians(ang))
            d.text(round(lx, 1), round(ly + 4.5, 1), str(age), 13, bold=True, fill=blue, anchor="middle")
        d.raw(f'<circle cx="{cx}" cy="{cy}" r="22" fill="#ffffff" stroke="{INK}" stroke-width="2"/>')
        hx, hy = cx + 22 * math.cos(math.radians(head)), cy + 22 * math.sin(math.radians(head))
        d.line([(cx, cy), (round(hx, 1), round(hy, 1))], color=INK, sw=2.5)
    for x in (300, 630):
        d.arrow([(x, cy), (x + 70, cy)])
    d.text(28, 414, "La memoria está fija a la arena: girar no la mueve. Avanzar le resta a cada sector la proyección del "
           "paso. A los 8 pasos una lectura se descarta.", 12.5, fill=SUB)
    d.text(28, 434, "El sector del frente siempre es fresco: el robot nunca avanza hacia donde no acaba de mirar.",
           12.5, fill=SUB)
    d.text(28, 454, "La cámara cenital mide el rumbo en cada paso: el sector de cada lectura sale de esa medición, no de "
           "contar giros.", 12.5, fill=SUB)
    return d


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for fn in (d01, d02, d03, d04, d05, d06, d07, d08, d09, d10, d11):
        dia = fn()
        dia.save(out)
        print("ok", dia.name)
