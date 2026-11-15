#!/usr/bin/env python3
"""Diagramas del plan de la notebook (plan_notebook_img/).
Uso: gen_svgs_notebook.py <carpeta de salida>. Reutiliza los ayudantes de gen_svgs.py."""
import math
import sys
from pathlib import Path

from gen_svgs import D, KIND, INK, SUB, LINE

AZUL, VIOLETA, VERDE, NARANJA = KIND["sim"][1], KIND["audit"][1], KIND["pc"][1], KIND["real"][1]


def n01():
    d = D("01_flujo_notebook", 1000, 600, "La notebook: cinco bloques, tres modos y lo que llega al informe",
          "Azul: código de la notebook · Violeta: evidencia que queda en disco · Verde: informe")
    xs, w, y, h = [28, 222, 416, 610, 804], 168, 88, 150
    bloques = [
        ("A · Preparar", "Secciones 0 a 2. Versiones, semillas, configuración única y su hash."),
        ("B · Construir y probar", "Secciones 3 a 8. Simulador, entorno, máscaras, mapas y líneas de base, "
         "con sus pruebas."),
        ("C · Entrenar", "Sección 9. Un bucle sobre agentes y semillas. Escribe un CSV por corrida."),
        ("D · Medir", "Secciones 10 a 13. Curvas, evaluación en 600 mapas, ablaciones y trayectorias."),
        ("E · Cerrar", "Secciones 14 y 15. Pesos exportados, manifiesto de hashes e informe de la corrida."),
    ]
    for x, (t, b) in zip(xs, bloques):
        d.box(x, y, w, h, t, b, "sim", size=12)
    for x in xs[:-1]:
        d.arrow([(x + w, y + h / 2), (x + w + 26, y + h / 2)])

    # modos: qué bloques corre cada uno
    d.text(28, 274, "Qué corre cada modo", 13.5, bold=True)
    modos = [
        ("SMOKE", "2 agentes, 1 semilla, pocos pasos. Minutos, en Colab o en CPU.", [1, 1, 1, 1, 1], AZUL),
        ("FULL", "Todos los experimentos, con la GPU. Produce los resultados.", [1, 1, 1, 1, 1], AZUL),
        ("INFORME", "No entrena: lee los CSV publicados y rehace figuras y tablas.", [1, 0, 0, 1, 0], VERDE),
    ]
    for i, (nombre, desc, usa, color) in enumerate(modos):
        yy = 290 + 44 * i
        for x, u in zip(xs, usa):
            if u:
                d.rect(x, yy, w, 30, fill=color, stroke=color, rx=6, op=0.16)
                d.text(x + w / 2, yy + 20, nombre, 12.5, bold=True, fill=color, anchor="middle")
            else:
                d.rect(x, yy, w, 30, fill="#ffffff", stroke="#d1d5db", rx=6, dash=True, sw=1.2)
                d.text(x + w / 2, yy + 20, "no corre", 12, fill="#9ca3af", anchor="middle")
    d.text(28, 438, "SMOKE: " + modos[0][1] + "  FULL: " + modos[1][1], 12.5, fill=SUB)
    d.text(28, 457, "INFORME: " + modos[2][1], 12.5, fill=SUB)

    # evidencia e informe
    yy, hh = 482, 92
    ev = [
        (28, 226, "Registros", "Un CSV por corrida y un CSV por episodio evaluado."),
        (270, 226, "Figuras y tablas", "F1 a F9 y T0 a T5, en SVG, PDF y Markdown."),
        (512, 226, "numeros.json", "Cada cifra que cita el informe, con el id de la corrida."),
    ]
    for x, ww, t, b in ev:
        d.box(x, yy, ww, hh, t, b, "audit", size=12)
    d.box(772, yy, 200, hh, "informe.pdf", "Se arma con esas figuras, tablas y cifras. Nada se copia a mano.",
          "pc", size=12)
    for x in (254, 496, 738):
        d.arrow([(x, yy + hh / 2), (x + 16 + (18 if x == 738 else 0), yy + hh / 2)], color=VIOLETA)
    return d


def _curva(x0, y0, w, h, f, n=120):
    pts = []
    for i in range(n + 1):
        t = i / n
        pts.append((round(x0 + t * w, 1), round(y0 + h - f(t) * h, 1)))
    return pts


def n02():
    d = D("02_curvas_convergencia", 1000, 500, "Dos curvas de recompensa: por qué hacen falta las dos",
          "Esquema ilustrativo de la forma esperada. No son resultados.")
    cambios = [0.05, 0.15, 0.35, 0.65]          # 0,5 · 1,5 · 3,5 · 6,5 millones sobre 10
    niveles = ["N0", "N1", "N2", "N3", "N4"]
    bordes = [0.0] + cambios + [1.0]

    def panel(x0, titulo, sub, f, color, banda):
        y0, w, h = 132, 400, 230
        d.text(x0, 100, titulo, 14.5, bold=True)
        d.text(x0, 119, sub, 12, fill=SUB)
        d.line([(x0, y0), (x0, y0 + h), (x0 + w, y0 + h)], color=INK, sw=1.4)
        for c in cambios:
            xx = round(x0 + c * w, 1)
            d.line([(xx, y0), (xx, y0 + h)], color="#9ca3af", dash=True, sw=1.1)
        for a, b, nom in zip(bordes[:-1], bordes[1:], niveles):
            d.text(round(x0 + (a + b) / 2 * w, 1), y0 + h + 17, nom, 11.5, fill=SUB, anchor="middle")
        d.text(x0 + w / 2, y0 + h + 38, "Pasos de decisión (0 a 10 millones)", 12, fill=SUB, anchor="middle")
        d.raw(f'<text x="{x0 - 14}" y="{y0 + h / 2}" font-size="12" fill="{SUB}" text-anchor="middle" '
              f'transform="rotate(-90 {x0 - 14} {y0 + h / 2})">Retorno medio por episodio</text>')
        arriba = _curva(x0, y0, w, h, lambda t: min(0.97, f(t) + banda(t)))
        abajo = _curva(x0, y0, w, h, lambda t: max(0.02, f(t) - banda(t)))
        poly = " ".join(f"{x},{y}" for x, y in arriba + abajo[::-1])
        d.raw(f'<polygon points="{poly}" fill="{color}" fill-opacity="0.14" stroke="none"/>')
        d.line(_curva(x0, y0, w, h, f), color=color, sw=2.2)
        return x0, y0, w, h

    def f_train(t):
        # sube dentro de cada nivel y cae cuando el nivel cambia
        base = [0.30, 0.42, 0.40, 0.36, 0.33]
        tope = [0.86, 0.84, 0.80, 0.76, 0.72]
        for k in range(5):
            if bordes[k] <= t <= bordes[k + 1]:
                u = (t - bordes[k]) / (bordes[k + 1] - bordes[k])
                return base[k] + (tope[k] - base[k]) * (1 - math.exp(-4.5 * u))
        return 0.7

    def f_val(t):
        return 0.12 + 0.70 * (1 - math.exp(-3.6 * t))

    x0, y0, w, h = panel(64, "F1 · Entrenamiento", "Episodios del nivel de turno, política con exploración",
                         f_train, AZUL, lambda t: 0.05)
    d.rect(x0 + 0.5 * w - 150, y0 + 0.82 * h - 15, 300, 38, fill="#ffffff", stroke="#ffffff", rx=4, op=0.92)
    d.text(x0 + 0.5 * w, y0 + 0.82 * h, "cada cambio de nivel baja la curva:", 11.5, fill=NARANJA,
           anchor="middle")
    d.text(x0 + 0.5 * w, y0 + 0.82 * h + 15, "la tarea se hizo más difícil, el agente no empeoró", 11.5,
           fill=NARANJA, anchor="middle")

    x0, y0, w, h = panel(560, "F2 · Validación", "Los mismos 120 mapas en toda la corrida, política determinista",
                         f_val, VIOLETA, lambda t: 0.09 * math.exp(-2.5 * t) + 0.025)
    yb = round(y0 + h - 0.50 * h, 1)
    d.line([(x0, yb), (x0 + w, yb)], color=VERDE, dash=True, sw=1.4)
    d.text(x0 + w - 4, yb - 6, "línea de base sin aprendizaje", 11.5, fill=VERDE, anchor="end")
    d.rect(x0 + 0.56 * w - 82, y0 + 0.78 * h - 15, 164, 38, fill="#ffffff", stroke="#ffffff", rx=4, op=0.92)
    d.text(x0 + 0.56 * w, y0 + 0.78 * h, "tarea fija: la curva se lee", 11.5, fill=NARANJA, anchor="middle")
    d.text(x0 + 0.56 * w, y0 + 0.78 * h + 15, "como convergencia", 11.5, fill=NARANJA, anchor="middle")

    d.text(28, 440, "Línea: media de las semillas. Banda: ± un desvío entre semillas. Líneas punteadas verticales: "
           "cambios de nivel del curriculum.", 12.5, fill=SUB)
    d.text(28, 460, "F1 es la curva que pide la consigna tal cual. F2 es la que permite comparar agentes, porque "
           "todos se miden en los mismos mapas.", 12.5, fill=SUB)
    d.text(28, 480, "En el informe van las dos, con los tres agentes de E1 superpuestos y un color fijo por agente.",
           12.5, fill=SUB)
    return d


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for fn in (n01, n02):
        dia = fn()
        dia.save(out)
        print("ok", dia.name)
