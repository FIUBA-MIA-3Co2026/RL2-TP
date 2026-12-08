"""Identificación del sistema con la cámara (plan, 12.1; ensayos S1 y S3 en versión corta): ejecuta primitivas
sueltas y mide con la cámara la pose antes y después de cada una.

    python pc/sysid.py                                        la secuencia por defecto (vuelve cerca del inicio)
    python pc/sysid.py --secuencia AV,AV,RE,RE --grados 30

Por primitiva: avance en la dirección del rumbo inicial, desvío lateral y giro, contra lo nominal del paquete
activo del robot (ds de AV, AL y RE; ±30° de los giros). Al final, un resumen por acción con una duración
sugerida (aproximada: supone velocidad constante después de la rampa). No cambia la configuración del robot.

Seguridad: antes de cada avance o retroceso se comprueba que la posición prevista quede dentro de --caja (por
defecto, lejos de los marcadores de las esquinas). Si no, o si la cámara no ve al robot, se corta la secuencia.
Ctrl+C para al robot.

Registro (plan, 12.1): los datos crudos van a sysid/crudos/<fecha_hora>.jsonl, con la configuración del robot en
la cabecera, y el resumen se agrega a sysid/sysid.json (ver pc/sysid_datos.py). Son solo números.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import contrato as C
from enlace import Enlace, Http, resolver_robot
from localizador import Camara, Geometria, Localizador, imprimir_informe
from pc_en_el_lazo import buscar_paquete
from protocolo import ACCIONES, Cmd, Modo
import sysid_datos

AQUI = Path(__file__).resolve().parent
SECUENCIA = "RE,AV,RE,AV,GI,GD,GI,GD,GI,GD,RE,RE,RE,RE,AL"


def envolver(a):
    return float(np.arctan2(np.sin(a), np.cos(a)))


def medir(loc, n):
    """Mediana de n poses (el robot quieto). None si no se ve en la mitad o más."""
    v = [loc.pedir_pose() for _ in range(n)]
    v = [p for p in v if p["detectado"]]
    if len(v) < (n + 1) // 2:
        return None
    psi = np.arctan2(np.mean([np.sin(p["psi"]) for p in v]), np.mean([np.cos(p["psi"]) for p in v]))
    return float(np.median([p["x"] for p in v])), float(np.median([p["y"] for p in v])), float(psi)


def ajustar_giros(filas, cfg):
    """Con giros de dos ángulos o más: ajusta ms = ms_0 + k_lado · grados_medidos (ms_0 común, como en el firmware)."""
    g = [x for x in filas if x["accion"] in ("GI", "GD") and x["respuesta"][0] == 0 and x["ms"] > 0]
    if len({(x["accion"], x["grados_pedidos"]) for x in g}) < 3 or len({x["grados_pedidos"] for x in g}) < 2:
        return
    A = np.array([[1.0, abs(np.degrees(x["giro_rad"])) * (x["accion"] == "GI"),
                   abs(np.degrees(x["giro_rad"])) * (x["accion"] == "GD")] for x in g])
    y = np.array([x["ms"] for x in g], float)
    (ms0, k_gi, k_gd), *_ = np.linalg.lstsq(A, y, rcond=None)
    res = y - A @ [ms0, k_gi, k_gd]
    print(f"  Ajuste de los giros (n = {len(g)}): giro.ms_0 ≈ {ms0:.0f}, giro.GI.ms_por_grado ≈ {k_gi:.2f}, "
          f"giro.GD.ms_por_grado ≈ {k_gd:.2f} (residuo {np.std(res):.0f} ms; hoy {cfg.get('giro.ms_0', '?')}, "
          f"{cfg.get('giro.GI.ms_por_grado', '?')}, {cfg.get('giro.GD.ms_por_grado', '?')})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--robot")
    ap.add_argument("--secuencia", default=SECUENCIA)
    ap.add_argument("--grados", type=float, default=30.0)
    ap.add_argument("--caja", default="0.35,1.30,0.35,0.95", help="xmin,xmax,ymin,ymax del centro del robot (m)")
    ap.add_argument("--cuadros", type=int, default=5)
    ap.add_argument("--camara", default="Logitech StreamCam")
    ap.add_argument("--arena", default=str(AQUI / "calibracion" / "arena_setup_A.json"))
    ap.add_argument("--nota", default="", help="condiciones del ensayo (piso, batería, ...) para sysid.json")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    secuencia = []
    for tok in (t.strip().upper() for t in a.secuencia.split(",") if t.strip()):
        m = re.fullmatch(r"(AV|AL|GI|GD|RE)(\d+(?:\.\d+)?)?", tok)
        if not m:
            raise SystemExit(f"acción desconocida: {tok} (AV, AL, RE, o GI/GD con los grados opcionales: GI15)")
        secuencia.append((m.group(1), float(m.group(2)) if m.group(2) else a.grados))
    xmin, xmax, ymin, ymax = (float(v) for v in a.caja.split(","))

    ip = resolver_robot(a.robot)
    http = Http(ip)
    e = http.estado()
    _, paq = buscar_paquete(e["paquete"].get("id", "")) if e["paquete"]["hay"] else (None, None)
    ds = C.Params(paq.params_texto).ds if paq else np.array([0.08, 0.24, 0.0, 0.0, -0.06], np.float32)
    cfg = dict(l.split("=", 1) for l in http.config().splitlines() if "=" in l and not l.startswith("#"))
    print(f"Robot {ip}: {e['estado']}, pack {e['v_pack']:.2f} V. Nominal: AV {ds[0]:.2f}, AL {ds[1]:.2f}, "
          f"RE {ds[4]:.2f} m; giros ±{a.grados:.0f}°")
    if e["estado"] != "REPOSO":
        raise SystemExit("el robot no está en REPOSO")

    cam = Camara(a.camara)
    geo = Geometria(a.arena)
    loc = Localizador(cam, geo)
    inf = loc.calibrar()
    imprimir_informe(inf)
    enl = Enlace(ip)

    def al_pedido_pose(ep, paso, intento):
        r = loc.pedir_pose()
        return {"cuadro": r["cuadro"], "detectado": r["detectado"], "x": r.get("x", 0.0), "y": r.get("y", 0.0),
                "psi": r.get("psi", 0.0)}

    enl.al_pedido_pose = al_pedido_pose
    enl.conectar()
    sysid_datos.CRUDOS.mkdir(parents=True, exist_ok=True)
    archivo = sysid_datos.CRUDOS / f"{time.strftime('%Y-%m-%d_%H%M%S')}.jsonl"
    cabecera = {"tipo": "cabecera", "fecha": time.strftime("%Y-%m-%dT%H:%M:%S"), "firmware": e["version"],
                "pack_v": e["v_pack"], "paquete": e["paquete"].get("id"),
                "nominal_m": {"AV": float(ds[0]), "AL": float(ds[1]), "RE": float(ds[4])},
                "localizador": {"desplazamiento_m": geo.arena["robot"].get("desplazamiento_m"),
                                "esquinas_con_cinta": inf["esquinas_con_cinta"], "error_rms_px": round(inf["error_rms_px"], 2)},
                "config": cfg, "secuencia": a.secuencia, "caja": a.caja, "nota": a.nota}
    archivo.write_text(json.dumps(cabecera, ensure_ascii=False) + "\n", encoding="utf-8")
    filas = []
    try:
        p0 = medir(loc, a.cuadros)
        if p0 is None:
            raise SystemExit("la cámara no ve al robot")
        print(f"Inicio: ({p0[0]:.3f}; {p0[1]:.3f}) m, {np.degrees(p0[2]):+.1f}°   caja x {xmin}–{xmax}, y {ymin}–{ymax}")
        print(f"{'#':>2} {'acc':3} {'nominal':>9} {'avance':>8} {'lateral':>8} {'giro':>7} {'ms':>5}  respuesta")
        for k, (acc, grados) in enumerate(secuencia, 1):
            ia = ACCIONES.index(acc)
            giro = 0.0
            if acc in ("GI", "GD"):
                giro = grados
                nominal = f"{grados if acc == 'GI' else -grados:+.0f}°"
            else:
                # lo nominal o lo último medido para esa acción, lo que sea mayor
                paso_m = max([abs(float(ds[ia]))] + [abs(x["avance_m"]) for x in filas if x["accion"] == acc])
                paso_m *= np.sign(ds[ia])
                px, py = p0[0] + paso_m * np.cos(p0[2]), p0[1] + paso_m * np.sin(p0[2])
                if not (xmin <= px <= xmax and ymin <= py <= ymax):
                    print(f"Corto la secuencia: {acc} dejaría al robot en ({px:.2f}; {py:.2f}), fuera de la caja.")
                    break
                nominal = f"{ds[ia] * 100:+.1f} cm"
            cod, txt = enl.comando(Cmd.PRIMITIVA, espera=6.0, modo=int(Modo.SYSID), accion=ia, giro_deg=giro)
            if cod is None:
                # La respuesta se perdió (UDP). Por HTTP: esperar a que el robot vuelva a REPOSO y tomar la
                # duración del último registro de /log.
                for _ in range(20):
                    if http.estado()["estado"] == "REPOSO":
                        break
                    time.sleep(0.25)
                ult = http.log()[-1]
                if ult["accion_previa"] == ia:
                    cod, txt = 0, f"{acc} {ult['dur_ms']}ms (respuesta perdida; datos de /log)"
                else:
                    print(f"{k:2d} {acc:3} sin respuesta y sin registro en /log: corto la secuencia")
                    break
            time.sleep(0.2)
            p1 = medir(loc, a.cuadros)
            if p1 is None:
                print(f"{k:2d} {acc:3} la cámara no ve al robot: corto la secuencia")
                break
            d = np.array(p1[:2]) - np.array(p0[:2])
            av = float(d @ [np.cos(p0[2]), np.sin(p0[2])])
            lat = float(d @ [-np.sin(p0[2]), np.cos(p0[2])])
            dpsi = envolver(p1[2] - p0[2])
            ms = int(txt.split("ms")[0].split()[-1]) if cod == 0 and "ms" in txt else 0
            print(f"{k:2d} {acc:3} {nominal:>9} {av * 100:+7.1f}c {lat * 100:+7.1f}c {np.degrees(dpsi):+6.1f}° "
                  f"{ms:5d}  {'' if cod == 0 else 'RECHAZADO: '}{txt}")
            fila = {"accion": acc, "grados_pedidos": giro, "respuesta": [cod, txt], "ms": ms, "antes": p0,
                    "despues": p1, "avance_m": av, "lateral_m": lat, "giro_rad": dpsi, "t": time.time()}
            filas.append(fila)
            with open(archivo, "a", encoding="utf-8") as f:
                f.write(json.dumps(fila, ensure_ascii=False) + "\n")
            p0 = p1
            if cod != 0:
                break
    except KeyboardInterrupt:
        print("\nParando...")
    finally:
        enl.parar()
        enl.cerrar()
        cam.cerrar()

    if not filas:
        archivo.unlink()
        return
    sysid_datos.registrar(archivo, a.nota)
    print(f"\nResumen ({archivo.relative_to(AQUI.parent)}; agregado a sysid/sysid.json):")
    ajustar_giros(filas, cfg)
    rampa = float(cfg.get("motor.rampa_ms", 100))
    for acc in ACCIONES:
        f = [x for x in filas if x["accion"] == acc and x["respuesta"][0] == 0]
        if not f:
            continue
        ms = np.mean([x["ms"] for x in f])
        if acc in ("GI", "GD"):
            for gp in sorted({x["grados_pedidos"] for x in f}):
                sel = [x for x in f if x["grados_pedidos"] == gp]
                g = np.degrees([x["giro_rad"] for x in sel]) * (1 if acc == "GI" else -1)
                print(f"  {acc} {gp:.0f}°: medido {np.mean(g):.1f} ± {np.std(g):.1f}° en "
                      f"{np.mean([x['ms'] for x in sel]):.0f} ms; n = {len(sel)}")
            if len({x["grados_pedidos"] for x in f}) > 1:
                continue
            g = np.degrees([x["giro_rad"] for x in f]) * (1 if acc == "GI" else -1)
            lat = [np.hypot(x["avance_m"], x["lateral_m"]) * 100 for x in f]
            k_sug = ((ms - rampa / 2) * a.grados / np.mean(g) + rampa / 2) / a.grados if np.mean(g) > 1 else float("nan")
            print(f"  {acc}: giro {np.mean(g):.1f}° ± {np.std(g):.1f}° (pedido {a.grados:.0f}°) en {ms:.0f} ms, "
                  f"el eje se corrió {np.mean(lat):.1f} cm; n = {len(f)}. giro.{acc}.ms_por_grado sugerido ≈ {k_sug:.1f} "
                  f"(hoy {cfg.get(f'giro.{acc}.ms_por_grado', '?')})")
        else:
            ia = ACCIONES.index(acc)
            av = np.array([x["avance_m"] for x in f]) * 100
            lat = np.array([x["lateral_m"] for x in f]) * 100
            g = np.degrees([x["giro_rad"] for x in f])
            nom = ds[ia] * 100
            ms_sug = (ms - rampa / 2) * nom / np.mean(av) + rampa / 2 if abs(np.mean(av)) > 0.5 else float("nan")
            print(f"  {acc}: avance {np.mean(av):+.1f} ± {np.std(av):.1f} cm (nominal {nom:+.1f}), lateral "
                  f"{np.mean(lat):+.1f} cm, giro {np.mean(g):+.1f}° en {ms:.0f} ms; n = {len(f)}. "
                  f"primitiva.{acc}.ms sugerido ≈ {ms_sug:.0f}")


if __name__ == "__main__":
    main()
