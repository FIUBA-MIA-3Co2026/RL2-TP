"""¿Cuándo el sonar real no ve una caja que el modelo del simulador sí ve, y dónde estaba el robot respecto de la caja?
Compara la serie de una caja con la de dos cajas. Para cada paso: lectura real, modelo del simulador (7 rayos en ±15°,
incidencia ≤ 35°) y modelo especular (eco solo si el pie de la perpendicular cae sobre una cara y queda a ≤ 50° del eje).
Lee los episodios de pc/ensayos/2026-12-08, que no están en el repositorio: corre solo en la PC de los ensayos.
Los barridos del sonar en el lugar, con la caja blanca y con el estuche, están en sysid/crudos/sonar_barrido_*.txt.
Uso: python sim2real/reales/sonar_esquinas.py"""
import json
import math
from pathlib import Path

ENS = Path(__file__).resolve().parents[2] / "pc" / "ensayos" / "2026-12-08"
W, H = 1.58, 1.26
AL_EJE = 0.11
SEMI, RAYOS, INC = math.radians(15), 7, math.radians(35)
B_ESP = 50.0

SERIES = {
    "una caja (10)": ["175902_ep1796774342", "180336_ep1796774616", "180550_ep1796774750", "180741_ep1796774861",
                      "181227_ep1796775147", "182038_ep1796775638", "182244_ep1796775764", "182338_ep1796775818",
                      "182434_ep1796775874", "182617_ep1796775977"],
    "dos cajas, previas 1-3": ["183914_ep1796776754", "184722_ep1796777242", "185201_ep1796777521"],
    "dos cajas, serie 4-12": ["212718_ep1796786838", "213059_ep1796787059", "214048_ep1796787648",
                              "214348_ep1796787828", "214855_ep1796788135", "215218_ep1796788338",
                              "215800_ep1796788680", "220134_ep1796788894", "220355_ep1796789035"],
}


def segmentos(cajas):
    s = [((0, 0, W, 0), -1), ((W, 0, W, H), -1), ((W, H, 0, H), -1), ((0, H, 0, 0), -1)]
    for i, e in enumerate(cajas):
        for k in range(4):
            a, b = e[k], e[(k + 1) % 4]
            s.append(((a[0], a[1], b[0], b[1]), i))
    return s


def simulador(ox, oy, ang, segs):
    mejor = (math.inf, -1, None)
    for i in range(RAYOS):
        th = ang + (-1.0 + 2.0 * i / (RAYOS - 1)) * SEMI
        dx, dy = math.cos(th), math.sin(th)
        t_min, c_min, q = math.inf, 0.0, -1
        for (ax, ay, bx, by), quien in segs:
            ex, ey = bx - ax, by - ay
            den = dx * ey - dy * ex
            if abs(den) > 1e-9:
                t = ((ax - ox) * ey - (ay - oy) * ex) / den
                s = ((ax - ox) * dy - (ay - oy) * dx) / den
                if t > 0 and 0 <= s <= 1 and t < t_min:
                    t_min, c_min, q = t, abs(den) / math.hypot(ex, ey), quien
        if 0.03 <= t_min <= 1.5 and c_min > math.cos(INC) and t_min < mejor[0]:
            mejor = (t_min, q, (ox + t_min * dx, oy + t_min * dy))
    return mejor


def pie(ox, oy, a, b):
    """posición del pie de la perpendicular sobre el segmento ab (0..L) y la distancia"""
    ex, ey = b[0] - a[0], b[1] - a[1]
    L = math.hypot(ex, ey)
    s = ((ox - a[0]) * ex + (oy - a[1]) * ey) / L
    return s, L, (a[0] + s * ex / L, a[1] + s * ey / L)


def especular(ox, oy, ang, segs):
    mejor = math.inf
    for (ax, ay, bx, by), _ in segs:
        s, L, (px, py) = pie(ox, oy, (ax, ay), (bx, by))
        if not (0.01 <= s <= L - 0.01):
            continue
        d = math.hypot(px - ox, py - oy)
        rel = math.degrees(abs((math.atan2(py - oy, px - ox) - ang + math.pi) % (2 * math.pi) - math.pi))
        if 0.03 <= d <= 1.5 and rel <= B_ESP:
            mejor = min(mejor, d)
    return mejor


def donde(ox, oy, ang, caja, punto):
    """Respecto de la caja: frente a una cara (y a cuántos grados del eje queda la perpendicular) o en el cuadrante de
    una esquina (ninguna perpendicular cae sobre una cara). Y si el rayo tocó cerca de una esquina."""
    caras = []
    for k in range(4):
        s, L, (px, py) = pie(ox, oy, caja[k], caja[(k + 1) % 4])
        if 0 <= s <= L:
            rel = math.degrees(abs((math.atan2(py - oy, px - ox) - ang + math.pi) % (2 * math.pi) - math.pi))
            caras.append(rel)
    d_esq = min(math.hypot(punto[0] - e[0], punto[1] - e[1]) for e in caja)
    return (min(caras) if caras else None), d_esq


tot = {}
for nombre, carpetas in SERIES.items():
    n = inv = inv_cerca = 0
    episodios_inv = set()
    ok_sim = ok_esp = 0
    cuadrante = frente = 0
    rels, esq = [], 0
    cerca_caja = 0
    detalle = []
    for c in carpetas:
        meta = json.loads((ENS / c / "meta.json").read_text(encoding="utf-8"))
        obs = meta.get("obstaculos") or [meta["obstaculo"]]
        cajas = [[tuple(e) for e in o["esquinas"]] for o in obs]
        segs = segmentos(cajas)
        for l in open(ENS / c / "pasos.jsonl", encoding="utf-8"):
            p = json.loads(l)
            if p["accion"] >= 5 and p["paso"] == 0:
                continue
            if c == "213059_ep1796787059" and p["paso"] > 12:   # corrida 5: desde el paso 13 la caja blanca ya estaba movida
                continue
            x, y, psi = p["pose_rx"]
            ox, oy = x + AL_EJE * math.cos(psi), y + AL_EJE * math.sin(psi)
            real = p["sonar_m"] if p.get("sonar_estado", 0) == 0 else math.inf
            sim, q, punto = simulador(ox, oy, psi, segs)
            esp = especular(ox, oy, psi, segs)
            n += 1
            ok_sim += abs(sim - real) <= 0.04 or (sim > 1.4 and real > 1.4)
            ok_esp += abs(esp - real) <= 0.04 or (esp > 1.4 and real > 1.4)
            d_caja = min(math.dist((ox, oy), e) for cj in cajas for e in cj)
            cerca_caja += d_caja < 0.30
            if q >= 0 and sim < real - 0.08 and sim <= 0.40:
                inv += 1
                episodios_inv.add(c)
                rel, d_esq = donde(ox, oy, psi, cajas[q], punto)
                esq += d_esq <= 0.04
                if rel is None:
                    cuadrante += 1
                else:
                    frente += 1
                    rels.append(rel)
                detalle.append(f"{c[:6]} paso {p['paso']:3d}: real {real:4.2f} sim {sim:4.2f} esp {esp:4.2f}  "
                               + ("en diagonal a la esquina" if rel is None else f"frente a una cara, perpendicular a {rel:3.0f}° del eje")
                               + f", el rayo toca a {100 * d_esq:2.0f} cm de una esquina")
    print(f"=== {nombre}: {n} pasos")
    print(f"  acierto del modelo (±4 cm): simulador {100 * ok_sim / n:.0f} %, especular {100 * ok_esp / n:.0f} %")
    print(f"  pasos con el sonar a menos de 30 cm de una esquina de caja: {cerca_caja} ({100 * cerca_caja / n:.0f} %)")
    print(f"  pasos con una caja invisible (el simulador la ve a ≤ 40 cm, el real ≥ 8 cm más lejos): {inv} ({100 * inv / n:.1f} %),"
          f" en {len(episodios_inv)} de {len(carpetas)} episodios")
    if inv:
        print(f"    rayo a ≤ 4 cm de una esquina: {esq}; robot en diagonal a la esquina: {cuadrante}; frente a una cara: {frente}"
              + (f" (perpendicular a {', '.join(f'{r:.0f}' for r in sorted(rels))}° del eje)" if rels else ""))
        for d in detalle:
            print("     ", d)
