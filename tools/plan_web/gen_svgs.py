#!/usr/bin/env python3
"""Genera los diagramas SVG del plan del robot (plan_robot_img/). Uso: gen_svgs.py <carpeta de salida>."""
import html
import math
import sys
from pathlib import Path

INK, SUB, LINE, FRAME = "#111827", "#4b5563", "#6b7280", "#e5e7eb"
KIND = {  # relleno, borde
    "sim": ("#eff6ff", "#2563eb"),     # simulación y entrenamiento
    "real": ("#fff7ed", "#ea580c"),    # robot real
    "pc": ("#ecfdf5", "#059669"),      # PC y herramientas
    "audit": ("#f5f3ff", "#7c3aed"),   # evidencia de auditoría
    "plain": ("#ffffff", "#6b7280"),
    "soft": ("#f9fafb", "#9ca3af"),
}
FONT = "-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


def width(s, size, bold=False):
    return len(s) * size * (0.60 if bold else 0.555)


def wrap(s, w, size, bold=False):
    out, cur = [], ""
    for word in s.split():
        t = (cur + " " + word).strip()
        if width(t, size, bold) <= w or not cur:
            cur = t
        else:
            out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    return out


class D:
    def __init__(self, name, w, h, title, subtitle=None):
        self.name, self.w, self.h, self.p, self.markers = name, w, h, [], set()
        self.rect(0.75, 0.75, w - 1.5, h - 1.5, fill="#ffffff", stroke=FRAME, rx=10, sw=1.5)
        self.text(28, 40, title, 19, bold=True)
        if subtitle:
            self.text(28, 62, subtitle, 13, fill=SUB)

    def rect(self, x, y, w, h, kind=None, fill=None, stroke=None, rx=8, dash=False, sw=1.5, op=None):
        if kind:
            fill, stroke = KIND[kind]
        d = ' stroke-dasharray="6 4"' if dash else ""
        o = f' fill-opacity="{op}"' if op is not None else ""
        self.p.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{o} '
                      f'stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def text(self, x, y, s, size=13, bold=False, fill=INK, anchor="start", italic=False):
        fw = ' font-weight="600"' if bold else ""
        fs = ' font-style="italic"' if italic else ""
        self.p.append(f'<text x="{x}" y="{y}" font-size="{size}"{fw}{fs} fill="{fill}" text-anchor="{anchor}">'
                      f'{html.escape(s)}</text>')

    def box(self, x, y, w, h, title=None, body=None, kind="plain", dash=False, size=12.5, tsize=14, pad=12,
            center=False):
        self.rect(x, y, w, h, kind=kind, dash=dash)
        cy = y + pad + tsize * 0.8
        ax, anchor = (x + w / 2, "middle") if center else (x + pad, "start")
        if title:
            for line in wrap(title, w - 2 * pad, tsize, True):
                self.text(ax, cy, line, tsize, bold=True, anchor=anchor)
                cy += tsize + 4
            cy += 1
        if body:
            for para in ([body] if isinstance(body, str) else body):
                for line in wrap(para, w - 2 * pad, size):
                    self.text(ax, cy, line, size, fill=SUB, anchor=anchor)
                    cy += size + 4.5
        used = cy - size * 0.2 - y
        if used > h + 1:
            print(f"  ! {self.name}: caja '{title}' necesita {used:.0f} px y tiene {h}", file=sys.stderr)

    def container(self, x, y, w, h, label, kind):
        fill, stroke = KIND[kind]
        self.rect(x, y, w, h, fill=fill, stroke=stroke, rx=10, sw=1.5, op=0.55)
        self.text(x + 14, y + 23, label, 13.5, bold=True, fill=stroke)

    def arrow(self, pts, color=LINE, dash=False, both=False, sw=1.6):
        mid = color.replace("#", "m")
        if color not in self.markers:
            self.markers.add(color)
            self.p.insert(0, f'<defs><marker id="{mid}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
                             f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{color}"/>'
                             f'</marker></defs>')
        d = "M" + " L".join(f"{x} {y}" for x, y in pts)
        da = ' stroke-dasharray="5 4"' if dash else ""
        ms = f' marker-start="url(#{mid})"' if both else ""
        self.p.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da} marker-end="url(#{mid})"{ms}/>')

    def line(self, pts, color=LINE, dash=False, sw=1.6):
        d = "M" + " L".join(f"{x} {y}" for x, y in pts)
        da = ' stroke-dasharray="5 4"' if dash else ""
        self.p.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da}/>')

    def raw(self, s):
        self.p.append(s)

    def save(self, out):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" '
               f'height="{self.h}" font-family="{FONT}" role="img">\n' + "\n".join(self.p) + "\n</svg>\n")
        (out / f"{self.name}.svg").write_text(svg, encoding="utf-8")


def d01():
    d = D("01_vision_general", 1000, 420, "Del simulador al robot: cuatro etapas y un lazo de calibración",
          "Azul: simulación y entrenamiento · Violeta: evidencia de auditoría · Naranja: robot real")
    xs, w, y, h = [28, 272, 516, 760], 212, 90, 166
    data = [
        ("1 · Simulador 2D propio", "Cinemática diferencial, sonar por rayos, localización con ruido y mapas "
         "aleatorios. En PyTorch: miles de entornos a la vez en la GPU.", "sim"),
        ("2 · Entrenamiento auditable", "MaskablePPO de SB3 con curriculum y aleatorización de dominio. "
         "Cinco semillas por variante, en una sola notebook.", "sim"),
        ("3 · Exportación y paridad", "Pesos del actor a un header en C. Vectores dorados: mismos logits "
         "en la PC y en el ESP32.", "audit"),
        ("4 · Robot real", "ESP32-S3 con lazo de 10 Hz, telemetría por UDP y ensayos con una cámara "
         "cenital como árbitro.", "real"),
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
    d.box(760, 334, 212, 60, "Logs de cada ensayo", "Telemetría por tick + video", "real")
    return d


def d02():
    d = D("02_arquitectura_entrenamiento", 1000, 704,
          "Arquitectura de entrenamiento: el simulador corre en lote y SB3 hace el PPO",
          "N entornos en paralelo (objetivo: 1024) viven en tensores; el adaptador los presenta a SB3 como un VecEnv")
    d.container(28, 84, 350, 440, "Simulador en lote (PyTorch, GPU o CPU)", "sim")
    d.container(622, 84, 350, 440, "MaskablePPO (sb3-contrib)", "sim")
    left = [
        ("Mapas y curriculum", "Arena, obstáculos, pose inicial y objetivo según el nivel."),
        ("Aleatorización de dominio", "Motores, retardos, ruido y fallas, por episodio y por paso."),
        ("Dinámica y colisiones", "Primitiva → (v, ω) → pose; choque contra paredes y cajas."),
        ("Sensores", "Sonar por rayos con barrido; localización con ruido y retardo."),
        ("Recompensa y reinicio", "Recompensa, fin de episodio y auto-reset por entorno."),
    ]
    right = [
        ("Actor MLP 64-64", "Observación → 6 logits, uno por acción."),
        ("Máscara de acciones", "Los logits de acciones inválidas pasan a −∞."),
        ("Crítico MLP 64-64", "Estima V(s); solo se usa al entrenar."),
        ("Buffer de rollout + GAE", "N × n_steps transiciones con sus máscaras."),
        ("Actualización PPO-Clip", "Minilotes con Adam; ratio recortado en ε."),
    ]
    for i, (t, b) in enumerate(left):
        d.box(44, 120 + 80 * i, 318, 70, t, b, "plain", size=12, tsize=13.5, pad=9)
    for i, (t, b) in enumerate(right):
        d.box(638, 120 + 80 * i, 318, 70, t, b, "plain", size=12, tsize=13.5, pad=9)
    d.box(402, 210, 196, 188, "Adaptador VecEnv",
          ["Convierte tensores a numpy y expone action_masks() a SB3.",
           "→ observación, recompensa, fin, máscara", "← acciones"], "sim")
    d.arrow([(378, 250), (402, 250)])
    d.arrow([(598, 250), (622, 250)])
    d.arrow([(622, 358), (598, 358)])
    d.arrow([(402, 358), (378, 358)])
    d.container(28, 548, 944, 128, "Callbacks y registro (todo queda en runs/<run_id>/)", "audit")
    cb = [
        ("Evaluación periódica", "Mapas fijos, política determinista."),
        ("Checkpoints", "Cada K pasos, con SHA-256."),
        ("Curriculum por pasos", "Cambio de nivel en pasos fijados."),
        ("Logs", "CSV y TensorBoard por semilla."),
    ]
    for i, (t, b) in enumerate(cb):
        d.box(44 + 228 * i, 584, 214, 76, t, b, "plain", size=12, tsize=13.5, pad=10)
    d.arrow([(797, 524), (797, 548)], color=KIND["audit"][1])
    return d


def d03():
    d = D("03_modelo", 1000, 540, "Modelo: 36 entradas, dos capas de 64 y una máscara antes de elegir",
          "Configuración base H1 + L1. El actor tiene 6.918 parámetros (~27 KB en float32); el crítico no se exporta")
    obs = [
        ("Objetivo (4)", "d, sen θ, cos θ, visible"),
        ("Sonar (6)", "3 distancias + 3 antigüedades"),
        ("Paragolpes (2)", "izquierdo y derecho (0 si no hay)"),
        ("Acción previa (6)", "one-hot de la última acción"),
    ]
    for i, (t, b) in enumerate(obs):
        d.box(28, 96 + 68 * i, 250, 58, t, b, "real", size=12, tsize=13.5, pad=9)
    d.arrow([(153, 358), (153, 384)])
    d.box(28, 384, 250, 72, "Dos instantes: t y t − 1 s", "18 valores × 2 = observación de 36, en [−1, 1]", "real",
          size=12, tsize=13.5, pad=9)
    d.container(330, 84, 300, 290, "Actor (se exporta al ESP32)", "sim")
    for i, (t, b) in enumerate([("Lineal 36 → 64 + tanh", "2.368 parámetros"),
                                ("Lineal 64 → 64 + tanh", "4.160 parámetros"),
                                ("Lineal 64 → 6", "390 parámetros; salida: logits")]):
        d.box(346, 122 + 74 * i, 268, 58, t, b, "plain", size=12, tsize=13.5, pad=9)
    d.arrow([(480, 180), (480, 196)])
    d.arrow([(480, 254), (480, 270)])
    d.line([(278, 417), (304, 417)])
    d.arrow([(304, 417), (304, 151), (346, 151)])
    d.arrow([(304, 417), (304, 455), (330, 455)])
    d.box(330, 400, 300, 110, "Crítico (solo entrenamiento)",
          "MLP aparte 36 → 64 → 64 → 1 que estima V(s) para calcular la ventaja con GAE. No va al robot.", "soft",
          dash=True)
    d.box(682, 96, 290, 84, "Máscara por reglas", "Sonar, paragolpes y ángulo al objetivo → 6 bits (1 = permitida).",
          "audit")
    d.box(682, 214, 290, 64, "Logits enmascarados", "logit ← −∞ donde la máscara vale 0", "plain")
    d.box(682, 312, 290, 94, "Acción", "Entrenamiento: muestreo de la categórica. Robot: argmax, determinista.",
          "plain")
    d.arrow([(614, 299), (656, 299), (656, 246), (682, 246)])
    d.arrow([(827, 180), (827, 214)], color=KIND["audit"][1])
    d.arrow([(827, 278), (827, 312)])
    d.box(682, 420, 290, 90, "Lo que va al ESP32",
          "El actor y las reglas de la máscara, portados a C y verificados con vectores dorados.", "audit")
    return d


def d04():
    d = D("04_hardware", 1000, 590, "Hardware: lo que ya tenés, lo que conviene sumar y el rol de la PC",
          "Borde continuo: disponible · Borde punteado: recomendado sumar · Flechas: señales y alimentación")
    d.container(28, 84, 600, 478, "Robot", "real")
    d.container(668, 84, 304, 478, "PC (no va sobre el robot)", "pc")
    d.box(44, 120, 200, 80, "Sonar HC-SR04", "Eco de 5 V: divisor resistivo a 3,3 V", "plain", size=12)
    d.box(260, 120, 170, 80, "Servo SG90", "Barre el sonar: −45°, 0°, +45°", "plain", dash=True, size=12)
    d.box(446, 120, 166, 80, "2 microswitches", "Paragolpes izq. y der.", "plain", dash=True, size=12)
    d.box(248, 250, 180, 110, "ESP32-S3", "Lazo de control de 10 Hz: observación, máscara, red y PWM. WiFi.",
          "real", size=12)
    d.box(44, 250, 160, 76, "Driver puente H", "2 canales: PWM + dirección", "plain", size=12)
    d.box(44, 350, 74, 56, "Motor izq.", None, "plain", tsize=12.5, pad=8)
    d.box(130, 350, 74, 56, "Motor der.", None, "plain", tsize=12.5, pad=8)
    d.box(462, 384, 150, 76, "Cámara a bordo", "Solo en la variante L2", "soft", size=12)
    d.box(44, 450, 160, 76, "Batería de motores", "2S Li-ion o 4 a 6 AA", "plain", size=12)
    d.box(248, 450, 180, 76, "Regulador 5 V y 3,3 V", "ESP32, servo y sonar", "plain", size=12)
    for line_y, s in ((478, "Masa común entre todas"), (494, "las fuentes. Capacitor"), (510, "cerca del servo.")):
        d.text(462, line_y, s, 12, fill=SUB)
    d.arrow([(144, 200), (144, 225), (290, 225), (290, 250)])
    d.arrow([(345, 250), (345, 200)])
    d.arrow([(529, 200), (529, 225), (400, 225), (400, 250)])
    d.arrow([(248, 285), (204, 285)])
    d.arrow([(81, 326), (81, 350)])
    d.arrow([(167, 326), (167, 350)])
    d.arrow([(462, 419), (445, 419), (445, 340), (428, 340)])
    d.arrow([(124, 450), (124, 326)], dash=True)
    d.arrow([(204, 485), (248, 485)], dash=True)
    d.arrow([(338, 450), (338, 360)], dash=True)
    d.box(684, 120, 272, 76, "Cámara cenital", "USB o teléfono, fija sobre la arena", "plain", size=12)
    d.box(684, 226, 272, 92, "Localizador AprilTag", "OpenCV: pose del robot y del objetivo → distancia d y ángulo θ",
          "plain", size=12)
    d.box(684, 348, 272, 92, "Registrador y árbitro", "Guarda la telemetría y detecta llegada, choque y tiempo agotado",
          "plain", size=12)
    d.box(684, 470, 272, 70, "Notebook de análisis", "Compara simulación contra real", "plain", size=12)
    d.arrow([(820, 196), (820, 226)])
    d.arrow([(684, 272), (428, 272)], color=KIND["pc"][1])
    d.text(556, 264, "UDP: d, θ (20 a 30 Hz)", 12, fill=KIND["pc"][1], anchor="middle")
    d.arrow([(428, 312), (660, 312), (660, 394), (684, 394)], color=KIND["real"][1])
    d.text(540, 328, "UDP: telemetría por tick", 12, fill=KIND["real"][1], anchor="middle")
    d.arrow([(820, 440), (820, 470)])
    d.text(44, 549, "Línea punteada: alimentación.", 12, fill=SUB)
    return d


def sector(cx, cy, ang, half, r):
    a0, a1 = math.radians(ang - half), math.radians(ang + half)
    x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
    x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
    return f"M{cx:.1f} {cy:.1f}L{x0:.1f} {y0:.1f}A{r} {r} 0 0 1 {x1:.1f} {y1:.1f}Z"


def d05():
    d = D("05_arena_y_sensores", 1000, 560, "Arena vista desde arriba: lo que simula el entorno",
          "Medidas de diseño, a confirmar con el robot armado. La cámara cenital ve toda la arena y los cuatro tags")
    ax, ay, aw, ah = 40, 92, 560, 420
    d.rect(ax, ay, aw, ah, fill="#fafaf9", stroke=INK, rx=2, sw=3)
    for x, y in ((ax + 8, ay + 8), (ax + aw - 30, ay + 8), (ax + 8, ay + ah - 30), (ax + aw - 30, ay + ah - 30)):
        d.rect(x, y, 22, 22, fill="#ffffff", stroke=KIND["pc"][1], rx=1, sw=1.5)
        d.rect(x + 6, y + 6, 10, 10, fill=KIND["pc"][1], stroke=KIND["pc"][1], rx=0, sw=0)
    for x, y, w, h in ((235, 140, 90, 64), (395, 285, 62, 118), (120, 395, 96, 52)):
        d.rect(x, y, w, h, fill="#d6d3d1", stroke="#57534e", rx=2, sw=1.5)
    d.raw('<circle cx="490" cy="165" r="34" fill="#d6d3d1" stroke="#57534e" stroke-width="1.5"/>')
    rx_, ry_, head = 130, 265, -18
    blue = KIND["sim"][1]
    for off, op in ((-45, 0.13), (45, 0.13), (0, 0.30)):
        d.raw(f'<path d="{sector(rx_, ry_, head + off, 15, 100)}" fill="{blue}" fill-opacity="{op}" stroke="{blue}" '
              f'stroke-width="1" stroke-opacity="0.6"/>')
    tx, ty = 500, 455
    org = KIND["real"][1]
    d.raw(f'<circle cx="{tx}" cy="{ty}" r="34" fill="{org}" fill-opacity="0.12" stroke="{org}" stroke-width="1.5" '
          f'stroke-dasharray="5 4"/>')
    d.rect(tx - 10, ty - 10, 20, 20, fill="#ffffff", stroke=org, rx=1, sw=1.5)
    d.rect(tx - 5, ty - 5, 10, 10, fill=org, stroke=org, rx=0, sw=0)
    d.line([(rx_, ry_), (tx, ty)], color=org, dash=True)
    d.raw(f'<circle cx="{rx_}" cy="{ry_}" r="24" fill="#ffffff" stroke="{INK}" stroke-width="2"/>')
    hx, hy = rx_ + 24 * math.cos(math.radians(head)), ry_ + 24 * math.sin(math.radians(head))
    d.line([(rx_, ry_), (round(hx, 1), round(hy, 1))], color=INK, sw=2.5)
    ang_t = math.degrees(math.atan2(ty - ry_, tx - rx_))
    a0, a1 = math.radians(head), math.radians(ang_t)
    r = 58
    d.raw(f'<path d="M{rx_ + r * math.cos(a0):.1f} {ry_ + r * math.sin(a0):.1f}A{r} {r} 0 0 1 '
          f'{rx_ + r * math.cos(a1):.1f} {ry_ + r * math.sin(a1):.1f}" fill="none" stroke="{org}" stroke-width="1.8"/>')
    d.text(200, 292, "θ", 15, bold=True, fill=org)
    d.text(318, 376, "d", 15, bold=True, fill=org)
    d.text(rx_, ry_ + 46, "robot", 12, fill=INK, anchor="middle")
    d.text(tx, ty - 42, "objetivo", 12, fill=org, anchor="middle")
    d.text(168, 426, "caja", 12, fill="#44403c", anchor="middle")
    d.text(320, 538, "1,6 m (a confirmar)", 12, fill=SUB, anchor="middle")
    items = [
        ("sim", "Sonar", "Cono de ±15°. Devuelve el eco más cercano dentro del cono; falla si la superficie está "
         "muy oblicua. Con servo mira al centro y a ±45°."),
        ("real", "Objetivo", "Tag en el piso. Llegar es entrar al círculo de 10 cm. La política recibe la "
         "distancia d y el ángulo θ respecto del frente del robot."),
        ("pc", "Tags de esquina", "Dan la escala y la homografía: la cámara cenital convierte píxeles en metros."),
        ("soft", "Obstáculos", "Cajas y cilindros de 10 a 30 cm, altos y rígidos para que el sonar los vea."),
    ]
    y = 92
    for kind, t, b in items:
        d.box(630, y, 342, 96, t, b, kind, size=12, tsize=13.5, pad=10)
        y += 108
    return d


def d06():
    d = D("06_mascara", 1000, 650, "Máscara de acciones: reglas fijas que la red no puede violar",
          "Se evalúan en orden, de arriba hacia abajo. Los umbrales son valores iniciales, a ajustar con el robot real")
    rows = [
        ("Paragolpes activo (solo con microswitches, nivel H2)",
         "Bloquea AV, AI y AD. Habilita RE. Bloquea el giro hacia el lado tocado. No sigue evaluando.", "real"),
        ("Frente a menos de d_freno (12 cm)", "Bloquea AV, AI y AD. Habilita RE.", "plain"),
        ("Frente entre d_freno y d_lento (25 cm)", "Bloquea AV: obliga a desviar con un arco o un giro.", "plain"),
        ("Lateral a menos de d_lado (15 cm), con lectura fresca",
         "Bloquea el arco y el giro hacia ese lado.", "plain"),
        ("Todo libre y objetivo visible",
         "Poda por objetivo: si |θ| < 10°, bloquea GI y GD. Si el objetivo está a un lado, bloquea los giros hacia "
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
    d.text(28, 612, "Acciones: AV avanzar · AI arco izquierdo · AD arco derecho · GI giro izquierdo · GD giro derecho "
           "· RE retroceso.", 12.5, fill=SUB)
    d.text(28, 632, "RE arranca bloqueada: el sonar mira hacia adelante y retroceder es ir a ciegas. Solo la habilitan "
           "las reglas 1 y 2.", 12.5, fill=SUB)
    return d


def d07():
    d = D("07_lazo_control", 1000, 470, "Un tick de control de 100 ms: el simulador replica este mismo calendario",
          "Tiempos de diseño, a medir en el robot. El sonar entrega una sola dirección por tick")
    x0, sc = 190, 7.5

    def X(ms):
        return x0 + ms * sc

    lanes = ["Servo", "Sonar", "Localización", "Control", "Motores", "Telemetría"]
    for i, name in enumerate(lanes):
        y = 104 + 48 * i
        d.text(28, y + 18, name, 13.5, bold=True)
        d.line([(x0, y + 34), (X(100), y + 34)], color=FRAME, sw=1)
    for ms in range(0, 101, 20):
        d.line([(X(ms), 96), (X(ms), 392)], color=FRAME, sw=1)
        d.text(X(ms), 410, f"{ms} ms", 12, fill=SUB, anchor="middle")

    def bar(lane, a, b, label, kind, inside=True, left=False):
        y = 104 + 48 * lane
        d.rect(X(a), y, (b - a) * sc, 26, kind=kind, rx=5)
        if inside:
            d.text(X(a) + (b - a) * sc / 2, y + 17.5, label, 12, anchor="middle")
        elif left:
            d.text(X(a) - 8, y + 17.5, label, 12, fill=SUB, anchor="end")
        else:
            d.text(X(b) + 8, y + 17.5, label, 12, fill=SUB)

    bar(0, 0, 65, "mover a la posición siguiente y asentar", "real")
    bar(1, 68, 82, "disparo + eco", "real")
    for ms in (5, 38, 71):
        y = 104 + 48 * 2
        d.raw(f'<path d="M{X(ms)} {y + 24}l-7 -14h14z" fill="{KIND["pc"][1]}"/>')
    d.text(X(71) + 14, 104 + 48 * 2 + 17.5, "UDP asíncrono: vale el último", 12,
           fill=SUB)
    bar(3, 84, 90, "observación → máscara → red → PWM", "sim", inside=False, left=True)
    bar(4, 0, 90, "PWM de la acción anterior", "plain")
    bar(4, 90, 100, "nueva", "real")
    bar(5, 90, 96, "envío del registro del tick", "audit", inside=False, left=True)
    d.text(28, 440, "Barrido del sonar por ticks: I · C · D · C · I · C · D · C …  El centro nunca tiene más de "
           "200 ms; los lados, hasta 400 ms.", 12.5, fill=SUB)
    d.text(28, 458, "La observación incluye la antigüedad de cada lectura, y el simulador genera las lecturas con "
           "este mismo calendario.", 12.5, fill=SUB)
    return d


def d08():
    d = D("08_auditoria", 1000, 556, "Qué queda registrado en cada corrida y cómo lo verifica un tercero",
          "Nada se elige a mano después de ver los resultados: métricas, mapas de evaluación y semillas se fijan antes")
    d.container(28, 84, 290, 332, "Entradas fijadas", "audit")
    d.container(682, 84, 290, 332, "Artefactos del run", "audit")
    ins = ["Código: commit de git + hash de la notebook", "Config única: config.json + SHA-256",
           "Semillas: lista fija, declarada", "Entorno: imagen Docker o pip freeze",
           "Mapas de evaluación: archivo + hash"]
    outs = ["Logs por semilla: CSV + TensorBoard", "Checkpoints con su SHA-256", "Tablas y curvas (SVG)",
            "Pesos exportados + vectores dorados", "MANIFEST.sha256 + RUN_REPORT.md"]
    for i, s in enumerate(ins):
        d.box(42, 116 + 58 * i, 262, 52, None, s, "plain", size=12, pad=9)
    for i, s in enumerate(outs):
        d.box(696, 116 + 58 * i, 262, 52, None, s, "plain", size=12, pad=9)
    d.box(350, 175, 300, 150, "Notebook ejecutada de punta a punta",
          "papermill la corre con los parámetros del run y guarda la copia ejecutada (.ipynb y HTML), con todas "
          "las salidas adentro.", "sim")
    d.arrow([(318, 250), (350, 250)], color=KIND["audit"][1])
    d.arrow([(650, 250), (682, 250)], color=KIND["audit"][1])
    lv = [
        ("Nivel 1 · Lectura", "Leer el HTML ejecutado y verificar los hashes del manifiesto. Unos 30 min, sin GPU."),
        ("Nivel 2 · Re-evaluación", "Cargar los checkpoints y repetir la evaluación en los mapas fijos. Minutos, "
         "en CPU."),
        ("Nivel 3 · Re-entrenamiento", "Modo smoke en minutos. El modo completo reproduce la estadística, no los "
         "bits."),
    ]
    for i, (t, b) in enumerate(lv):
        d.box(28 + 322 * i, 440, 300, 92, t, b, "plain", size=12)
    return d


def d09():
    d = D("09_sim2real", 1000, 412, "Sim2real como lazo: cada ensayo real corrige el simulador",
          "Naranja: se hace con el robot · Azul: simulación · Violeta: verificación · Verde: análisis en la PC")
    xs, w, h = [28, 272, 516, 760], 212, 108
    r1 = [("1 · Medir el robot", "Velocidad de cada primitiva, retardos, ruido del sonar y de la cámara.", "real"),
          ("2 · Ajustar el simulador", "Valores nominales y rangos de aleatorización salen de las mediciones.",
           "sim"),
          ("3 · Entrenar y evaluar", "Notebook auditable; mapas fijos que copian la arena real.", "sim"),
          ("4 · Exportar y verificar", "Pesos a C; vectores dorados; mismos logits que en la PC.", "audit")]
    r2 = [("8 · Medir la brecha", "Éxito y trayectorias, simulación contra real, por disposición.", "pc"),
          ("7 · Ensayos reales", "30 intentos por configuración, con árbitro cenital.", "real"),
          ("6 · Red en el ESP32", "Inferencia a bordo; se mide el tiempo de ciclo.", "real"),
          ("5 · PC en el lazo", "La red corre en la PC; el robot solo actúa y reporta.", "real")]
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
    d = D("10_cronograma", 1000, 450, "Cuatro semanas: la simulación asegura la entrega; el robot tiene un corte el 30/11",
          "Del sábado 14/11 al domingo 13/12/2026. Rombos: puntos de control")
    x0, pd = 214, 25.2  # 30 días

    def X(day):  # day 0 = 14/11
        return x0 + day * pd

    cols = [(0, 7, "14–20/11"), (7, 14, "21–27/11"), (14, 21, "28/11–4/12"), (21, 28, "5–11/12"), (28, 30, "12–13")]
    for a, b, lab in cols:
        d.rect(X(a) + 1, 84, (b - a) * pd - 2, 24, fill="#f3f4f6", stroke="#f3f4f6", rx=4, sw=0)
        d.text(X(a) + (b - a) * pd / 2, 101, lab, 12, bold=True, anchor="middle")
        d.line([(X(a), 84), (X(a), 356)], color=FRAME, sw=1)
    d.line([(X(30), 84), (X(30), 356)], color=FRAME, sw=1)
    lanes = ["Simulación y entrenamiento", "Hardware y firmware", "Sim2real", "Informe y entrega"]
    for i, name in enumerate(lanes):
        y = 124 + 56 * i
        for j, line in enumerate(wrap(name, 176, 13, True)):
            d.text(28, y + 14 + 16 * j, line, 13, bold=True)

    def bar(lane, a, b, label, kind):
        y = 124 + 56 * lane
        d.rect(X(a) + 2, y, (b - a) * pd - 4, 34, kind=kind, rx=6)
        lines = wrap(label, (b - a) * pd - 12, 11.5)
        yy = y + (21 if len(lines) == 1 else 14)
        for line in lines[:2]:
            d.text(X(a) + (b - a) * pd / 2, yy, line, 11.5, anchor="middle")
            yy += 13.5

    bar(0, 0, 7, "Simulador + notebook + baseline", "sim")
    bar(0, 7, 14, "Experimentos E1 a E4", "sim")
    bar(0, 17, 21, "Reentrenar con sysID", "sim")
    bar(1, 0, 7, "Decisiones, piezas y armado", "real")
    bar(1, 7, 17, "Firmware base + localizador cenital", "real")
    bar(2, 12, 17, "sysID", "real")
    bar(2, 17, 21, "PC en el lazo", "real")
    bar(2, 21, 26, "Red a bordo + ensayos", "real")
    bar(3, 0, 3, "Mail al docente", "audit")
    bar(3, 21, 28, "Informe PDF", "audit")
    bar(3, 28, 30, "Entrega", "audit")
    gates = [(7, "G1 · 20/11", "baseline entrenada en sim"), (17, "G2 · 30/11", "¿sigue el robot real?"),
             (24, "G3 · 7/12", "ensayos reales cerrados"), (30, "13/12", "entrega")]
    for day, t, s in gates:
        x = X(day)
        d.raw(f'<path d="M{x} 362l9 9l-9 9l-9 -9z" fill="{INK}"/>')
        anchor = "end" if day == 30 else "middle"
        tx = x + 9 if day == 30 else x
        d.text(tx, 398, t, 12.5, bold=True, anchor=anchor)
        d.text(tx, 414, s, 12, fill=SUB, anchor=anchor)
    d.text(28, 436, "Si en G2 el hardware no está andando, se entrega solo la simulación, que ya cumple la consigna, "
           "y el robot queda como anexo.", 12.5, fill=SUB)
    return d


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for fn in (d01, d02, d03, d04, d05, d06, d07, d08, d09, d10):
        dia = fn()
        dia.save(out)
        print("ok", dia.name)
