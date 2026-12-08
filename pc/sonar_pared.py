"""El sonar contra las paredes de la arena (versión corta del ensayo S4 del plan, 12.1).

En cada punto: varias mediciones del sonar con el robot quieto (comando MEDIR) y la pose de la cámara. Con la pose
y las paredes de la arena (el rectángulo ancho_m × alto_m de la calibración) calcula la distancia que debería
medir: del sonar a la pared en la dirección del rumbo, y la mínima dentro del cono. Al final, la relación entre lo
medido y lo esperado y un `sonar.factor_escala` sugerido. No cambia la configuración del robot.

    python pc/sonar_pared.py                      a mano: el robot se pone frente a la pared, Enter mide, q termina
    python pc/sonar_pared.py --puntos 6 --entre RE,RE    sin intervención: mide, retrocede dos RE, mide, ...
    python pc/sonar_pared.py --puntos 5 --entre GI90     desde el centro: mide, gira 90° a la izquierda, mide, ...

Con --entre el robot se mueve (modo SYSID) y se comprueba antes de cada movimiento que el centro quede dentro de
--caja. Hace falta que las esquinas estén medidas con cinta: si no, las paredes de la calibración no son las reales.
Registro en sysid/crudos/sonar_<fecha_hora>.jsonl (solo números).
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

from enlace import Enlace, Http, resolver_robot
from localizador import Camara, Geometria, Localizador, imprimir_informe
from protocolo import ACCIONES, Cmd, Modo
from sysid import envolver, medir
import sysid_datos

AQUI = Path(__file__).resolve().parent


def a_la_pared(x, y, psi, ancho, alto):
    """Distancia por el rayo desde (x, y) con rumbo psi hasta el borde del rectángulo, y el ángulo de incidencia
    (0° = de frente). inf si el punto está afuera."""
    c, s = np.cos(psi), np.sin(psi)
    mejor = (np.inf, None)
    for t, normal in (((ancho - x) / c if c > 1e-9 else np.inf, 0.0), ((0 - x) / c if c < -1e-9 else np.inf, np.pi),
                      ((alto - y) / s if s > 1e-9 else np.inf, np.pi / 2), ((0 - y) / s if s < -1e-9 else np.inf, -np.pi / 2)):
        if 0 <= t < mejor[0]:
            mejor = (t, normal)
    if mejor[1] is None:
        return np.inf, np.nan
    return float(mejor[0]), float(abs(np.degrees(envolver(psi - mejor[1]))))


def esperado(pose, ancho, alto, al_eje, semi_deg, inc_max_deg):
    x, y, psi = pose
    sx, sy = x + al_eje * np.cos(psi), y + al_eje * np.sin(psi)
    d0, inc0 = a_la_pared(sx, sy, psi, ancho, alto)
    rayos = [a_la_pared(sx, sy, psi + np.radians(a), ancho, alto) for a in np.linspace(-semi_deg, semi_deg, 7)]
    validos = [d for d, inc in rayos if inc <= inc_max_deg]
    return {"centro_m": d0, "incidencia_deg": inc0, "cono_min_m": min(validos) if validos else None}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--robot")
    ap.add_argument("--n", type=int, default=10, help="mediciones del sonar por punto")
    ap.add_argument("--puntos", type=int, default=0, help="sin intervención: cantidad de puntos (0 = a mano)")
    ap.add_argument("--entre", default="RE", help="primitivas entre un punto y el siguiente, con --puntos: AV, AL, RE "
                                                  "o un giro en el lugar con sus grados (GI90, GD45)")
    ap.add_argument("--caja", default="0.20,1.40,0.20,1.00", help="xmin,xmax,ymin,ymax del centro del robot (m)")
    ap.add_argument("--al-eje", type=float, default=0.08, help="del eje de giro al sonar, hacia adelante (m)")
    ap.add_argument("--semi", type=float, default=15.0, help="semiángulo del cono (grados)")
    ap.add_argument("--inc-max", type=float, default=35.0, help="incidencia máxima con eco (grados)")
    ap.add_argument("--camara", default="Logitech StreamCam")
    ap.add_argument("--arena", default=str(AQUI / "calibracion" / "arena_setup_A.json"))
    ap.add_argument("--nota", default="")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    entre = []
    for t in (t.strip().upper() for t in a.entre.split(",") if t.strip()):
        if t in ("AV", "AL", "RE"):
            entre.append((t, 0.0))
        elif t[:2] in ("GI", "GD") and t[2:].replace(".", "", 1).isdigit() and 0 < float(t[2:]) <= 180:
            entre.append((t[:2], float(t[2:])))
        else:
            raise SystemExit("--entre admite AV, AL, RE y giros con grados, como GI90 o GD45")
    xmin, xmax, ymin, ymax = (float(v) for v in a.caja.split(","))

    ip = resolver_robot(a.robot)
    http = Http(ip)
    e = http.estado()
    cfg = dict(l.split("=", 1) for l in http.config().splitlines() if "=" in l and not l.startswith("#"))
    if e["estado"] != "REPOSO":
        raise SystemExit("el robot no está en REPOSO")
    geo = Geometria(a.arena)
    ancho, alto = geo.arena["ancho_m"], geo.arena["alto_m"]
    cam = Camara(a.camara)
    loc = Localizador(cam, geo)
    inf = loc.calibrar()
    imprimir_informe(inf)
    if not inf["esquinas_con_cinta"]:
        print("  Las paredes salen de esquinas provisorias: las distancias esperadas pueden estar corridas.")
    enl = Enlace(ip)
    enl.al_pedido_pose = lambda ep, paso, intento: (lambda r: {
        "cuadro": r["cuadro"], "detectado": r["detectado"], "x": r.get("x", 0.0), "y": r.get("y", 0.0),
        "psi": r.get("psi", 0.0)})(loc.pedir_pose())
    enl.conectar()
    sysid_datos.CRUDOS.mkdir(parents=True, exist_ok=True)
    archivo = sysid_datos.CRUDOS / f"sonar_{time.strftime('%Y-%m-%d_%H%M%S')}.jsonl"
    cab = {"tipo": "cabecera", "ensayo": "sonar_pared", "fecha": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "firmware": e["version"], "pack_v": e["v_pack"], "arena_m": [ancho, alto],
           "esquinas_con_cinta": inf["esquinas_con_cinta"], "sonar_factor_escala": float(cfg["sonar.factor_escala"]),
           "al_eje_m": a.al_eje, "semi_deg": a.semi, "inc_max_deg": a.inc_max, "puntos": a.puntos,
           "entre": a.entre if a.puntos else None, "nota": a.nota}
    archivo.write_text(json.dumps(cab, ensure_ascii=False) + "\n", encoding="utf-8")
    filas = []
    print(f"{'#':>2} {'pose (x; y; rumbo)':>24} {'esperado':>9} {'incid.':>6} {'cono':>6} {'medido':>13} {'pérd.':>5}")
    try:
        k = 0
        while True:
            k += 1
            if a.puntos:
                if k > a.puntos:
                    break
            elif input("Enter mide aquí, q termina: ").strip().lower() == "q":
                break
            p = medir(loc, 5)
            if p is None:
                print(f"{k:2d} la cámara no ve al robot")
                if a.puntos:
                    break
                continue
            ex = esperado(p, ancho, alto, a.al_eje, a.semi, a.inc_max)
            lect, estados = [], []
            for _ in range(a.n):
                cod, txt = enl.comando(Cmd.MEDIR, espera=3.0)
                if cod == 0 and txt.startswith("sonar "):
                    v = txt.split()[1]
                    lect.append(float(v) if v != "-" else np.nan)
                    estados.append(txt.split("(")[1].split(")")[0] if "(" in txt else "?")
            v = np.array(lect, float)
            ok = v[~np.isnan(v)]
            fila = {"pose": p, "esperado": ex, "lecturas_m": [None if np.isnan(x) else x for x in v],
                    "estados": estados, "t": time.time()}
            filas.append(fila)
            with open(archivo, "a", encoding="utf-8") as f:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            med = f"{np.median(ok):.3f} ± {np.std(ok) * 100:.1f}c" if len(ok) else "sin eco"
            cono = f"{ex['cono_min_m']:.3f}" if ex["cono_min_m"] is not None else "-"
            print(f"{k:2d} ({p[0]:.3f}; {p[1]:.3f}; {np.degrees(p[2]):+6.1f}°) {ex['centro_m']:9.3f} "
                  f"{ex['incidencia_deg']:5.0f}° {cono:>6} {med:>13} {len(v) - len(ok):2d}/{len(v)}")
            if a.puntos and k < a.puntos:
                for acc, grados_giro in entre:
                    ia = ACCIONES.index(acc)
                    paso = {"AV": 0.08, "AL": 0.24, "RE": -0.06}.get(acc, 0.0)  # los giros son en el lugar
                    q = medir(loc, 3) or p
                    px, py = q[0] + paso * np.cos(q[2]), q[1] + paso * np.sin(q[2])
                    if not (xmin <= px <= xmax and ymin <= py <= ymax):
                        print(f"Corto: {acc} dejaría al robot en ({px:.2f}; {py:.2f}), fuera de la caja.")
                        raise StopIteration
                    cod, txt = enl.comando(Cmd.PRIMITIVA, espera=6.0, modo=int(Modo.SYSID), accion=ia,
                                           giro_deg=grados_giro)
                    if cod != 0:
                        print(f"Corto: {acc} sin respuesta o rechazado ({txt}).")
                        raise StopIteration
                time.sleep(0.3)
    except (KeyboardInterrupt, StopIteration, EOFError):
        pass
    finally:
        enl.parar()
        enl.cerrar()
        cam.cerrar()

    # Relación medido / esperado con los puntos de frente (incidencia hasta 20°) y con eco
    pares = [(np.nanmedian(np.array(f["lecturas_m"], float)), f["esperado"]["centro_m"]) for f in filas
             if f["esperado"]["incidencia_deg"] <= 20 and any(x is not None for x in f["lecturas_m"])]
    print(f"\nRegistro: {archivo.relative_to(AQUI.parent)}")
    if len(pares) >= 2:
        m, ee = np.array(pares).T
        pend, orde = np.polyfit(ee, m, 1)
        rel = m / ee
        print(f"Medido / esperado (n = {len(pares)}, de frente): {np.mean(rel):.3f} ± {np.std(rel):.3f}; "
              f"recta medido = {pend:.3f}·esperado {orde * 100:+.1f} cm. sonar.factor_escala sugerido ≈ "
              f"{cab['sonar_factor_escala'] / np.mean(rel):.3f} (hoy {cab['sonar_factor_escala']:.3f})")
    perd = [x is None for f in filas for x in f["lecturas_m"]]
    if perd:
        print(f"Lecturas sin eco: {sum(perd)} de {len(perd)}")


if __name__ == "__main__":
    main()
