"""Los datos de la identificación del sistema (plan, 12.1): `sysid/crudos/` y `sysid/sysid.json`.

- `sysid/crudos/<fecha_hora>.jsonl`: un ensayo de `pc/sysid.py`. La primera línea es la cabecera (configuración
  del robot, pack, firmware, nominales del paquete, corrección del marcador); cada línea siguiente, una primitiva
  con la pose de la cámara antes y después.
- `sysid/sysid.json`: una entrada por ensayo con su resumen, y la sección «vigente»: para la configuración que
  tiene cargada el robot, los datos de todos los ensayos que la usaron, y la comparación con los rangos de
  aleatorización del simulador (la notebook los va a leer de acá: plan, 7.7 y apéndice A).

    python pc/sysid_datos.py                  recalcula «vigente» con la configuración actual del robot
"""
import json
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / "sysid"
CRUDOS = CARPETA / "crudos"
JSON = CARPETA / "sysid.json"
CONFIG_SIM = RAIZ / "runs" / "FULL_c9d1c8d2" / "config.json"
LINEALES, GIROS = ("AV", "AL", "RE"), ("GI", "GD")
CLAVES_CONFIG = ("primitiva.AV.pwm", "primitiva.AV.ms", "primitiva.AL.pwm", "primitiva.AL.ms", "primitiva.RE.pwm",
                 "primitiva.RE.ms", "giro.pwm", "giro.GI.ms_por_grado", "giro.GD.ms_por_grado", "giro.ms_0",
                 "giro.ms_min", "giro.ms_max", "freno.ms", "asentado.ms", "motor.rampa_ms", "motor.trim_izq",
                 "motor.trim_der", "motor.pwm_hz")


def leer_crudo(ruta):
    lineas = [json.loads(l) for l in Path(ruta).read_text(encoding="utf-8").splitlines() if l.strip()]
    cab = lineas[0] if lineas and lineas[0].get("tipo") == "cabecera" else {}
    return cab, [x for x in lineas if x.get("tipo") != "cabecera"]


def validas(filas):
    return [x for x in filas if x["respuesta"][0] == 0 and x["ms"] > 0]


def _est(v, dec=2):
    v = np.asarray(v, float)
    return {"media": round(float(v.mean()), dec), "desvio": round(float(v.std(ddof=1)) if len(v) > 1 else 0.0, dec),
            "n": int(len(v))}


def _ajuste(g):
    """ms = ms_0 + k_lado · grados medidos, descartando los giros a más de 3 desvíos del ajuste (una rueda que
    patina). Devuelve (ms_0, k_GI, k_GD), la máscara de los usados y los residuos en ms."""
    deg = np.array([abs(np.degrees(x["giro_rad"])) for x in g])
    gi = np.array([x["accion"] == "GI" for x in g])
    A = np.column_stack([np.ones(len(g)), deg * gi, deg * ~gi])
    y = np.array([x["ms"] for x in g], float)
    ok = np.ones(len(g), bool)
    for _ in range(3):
        sol, *_ = np.linalg.lstsq(A[ok], y[ok], rcond=None)
        res = y - A @ sol
        nuevo = np.abs(res) <= 3 * max(np.std(res[ok]), 1.0)
        if (nuevo == ok).all():
            break
        ok = nuevo
    return sol, ok, res


def ajuste_giros(filas):
    """La recta del giro (como en el firmware: ms_0 común y una pendiente por lado). None si no hay al menos dos
    ángulos y los dos lados."""
    g = [x for x in validas(filas) if x["accion"] in GIROS]
    if len({x["grados_pedidos"] for x in g}) < 2 or len({x["accion"] for x in g}) < 2:
        return None
    sol, ok, res = _ajuste(g)
    k_medio = (sol[1] + sol[2]) / 2
    return {"ms_0": round(float(sol[0]), 1), "GI_ms_por_grado": round(float(sol[1]), 3),
            "GD_ms_por_grado": round(float(sol[2]), 3), "residuo_ms": round(float(np.std(res[ok])), 1),
            "residuo_deg": round(float(np.std(res[ok]) / k_medio), 2), "n": int(ok.sum()),
            "descartados": [{"accion": g[i]["accion"], "grados_pedidos": g[i]["grados_pedidos"], "ms": g[i]["ms"],
                             "medido_deg": round(float(np.degrees(g[i]["giro_rad"])), 1)} for i in np.where(~ok)[0]]}


def resumir(filas, nominal):
    """Resumen de un ensayo. nominal: {"AV": 0.08, "AL": 0.24, "RE": -0.06} (m)."""
    r = {}
    for acc in LINEALES:
        f = [x for x in validas(filas) if x["accion"] == acc]
        if f:
            av = [x["avance_m"] * 100 for x in f]
            r[acc] = {"ms": float(np.mean([x["ms"] for x in f])), "nominal_cm": round(nominal[acc] * 100, 2),
                      "avance_cm": _est(av), "relacion": round(float(np.mean(av)) / (nominal[acc] * 100), 3),
                      "lateral_cm": _est([x["lateral_m"] * 100 for x in f]),
                      "giro_deg": _est(np.degrees([x["giro_rad"] for x in f]))}
    for acc in GIROS:
        f = [x for x in validas(filas) if x["accion"] == acc]
        if f:
            r[acc] = {}
            for gp in sorted({x["grados_pedidos"] for x in f}):
                sel = [x for x in f if x["grados_pedidos"] == gp]
                med = np.degrees([x["giro_rad"] for x in sel]) * (1 if acc == "GI" else -1)
                r[acc][f"{gp:g}"] = {"ms": float(np.mean([x["ms"] for x in sel])), "medido_deg": _est(med),
                                     "eje_movido_cm": _est([np.hypot(x["avance_m"], x["lateral_m"]) * 100 for x in sel])}
    aj = ajuste_giros(filas)
    if aj:
        r["ajuste_giros"] = aj
    return r


def _mismo(cfg_a, cfg_b, claves):
    return all(float(cfg_a.get(k, "nan")) == float(cfg_b.get(k, "nan")) for k in claves)


def _dentro_de_grupos(valores, grupos):
    """Desvío dentro de cada grupo (ensayo, acción), juntando los grupos: separa el ruido de cada ejecución de las
    diferencias entre ensayos."""
    v, gr = np.asarray(valores, float), np.asarray(grupos)
    dev = np.concatenate([v[gr == k] - v[gr == k].mean() for k in np.unique(gr)])
    gl = len(v) - len(np.unique(gr))
    return float(np.sqrt((dev ** 2).sum() / gl)) if gl > 0 else float("nan")


def calcular_vigente(entradas, cfg):
    """Junta, por primitiva, las filas de los ensayos hechos con la misma configuración que la actual (y la misma
    corrección del marcador que el último ensayo), y las compara con la aleatorización del simulador."""
    v = {"config_robot": {k: cfg[k] for k in CLAVES_CONFIG if k in cfg}, "primitivas": {}, "ensayos": {}}
    if not entradas:
        return v
    desp = entradas[-1]["localizador"].get("desplazamiento_m")
    entradas = [e for e in entradas if e["localizador"].get("desplazamiento_m") == desp]
    v["localizador_desplazamiento_m"] = desp
    filas = {e["id"]: leer_crudo(CARPETA / e["crudo"])[1] for e in entradas}
    lin = []   # (ensayo, acción, fila, nominal_m)
    for acc in LINEALES:
        claves = (f"primitiva.{acc}.pwm", f"primitiva.{acc}.ms")
        for e in entradas:
            if _mismo(e["config"], cfg, claves):
                lin += [(e["id"], acc, x, e["nominal_m"][acc]) for x in validas(filas[e["id"]]) if x["accion"] == acc]
        f = [x for (_, a, x, _) in lin if a == acc]
        if f:
            nom = entradas[-1]["nominal_m"][acc] * 100
            av = [x["avance_m"] * 100 for x in f]
            v["primitivas"][acc] = {"nominal_cm": round(nom, 2), "avance_cm": _est(av),
                                    "relacion": round(float(np.mean(av)) / nom, 3),
                                    "lateral_cm": _est([x["lateral_m"] * 100 for x in f]),
                                    "giro_deg": _est(np.degrees([x["giro_rad"] for x in f]))}
            v["ensayos"][acc] = sorted({i for (i, a, _, _) in lin if a == acc})
    giros = [(e["id"], x) for e in entradas if _mismo(e["config"], cfg, ("giro.pwm",))
             for x in validas(filas[e["id"]]) if x["accion"] in GIROS]
    aj = ajuste_giros([x for _, x in giros])
    if aj:
        aj["config_cargada"] = {"ms_0": float(cfg["giro.ms_0"]), "GI_ms_por_grado": float(cfg["giro.GI.ms_por_grado"]),
                                "GD_ms_por_grado": float(cfg["giro.GD.ms_por_grado"])}
        v["primitivas"]["giros"] = aj
        v["ensayos"]["giros"] = sorted({i for i, _ in giros})

    if not CONFIG_SIM.exists():
        return v
    al = json.loads(CONFIG_SIM.read_text(encoding="utf-8"))["aleatorizacion"]
    comp = {}
    if lin:
        rel = [x["avance_m"] / nom for (_, _, x, nom) in lin]
        grupo = [f"{i}/{a}" for (i, a, _, _) in lin]
        por_grupo = {k: np.mean([r for r, gk in zip(rel, grupo) if gk == k]) for k in set(grupo)}
        dpsi = np.degrees([x["giro_rad"] for (_, _, x, _) in lin])
        comp["g_avance"] = {
            "sim": f"ganancia del avance por episodio: 1 ± {al['g_avance']} (uniforme)",
            "medido": round(float(max(abs(r - 1) for r in por_grupo.values())), 3), "limite": al["g_avance"],
            "que_es": "mayor error del avance medio de un ensayo respecto del nominal (relativo)"}
        comp["ruido_mov_avance"] = {
            "sim": f"ruido del avance en cada paso: normal, desvío {al['ruido_mov']} relativo",
            "medido": round(_dentro_de_grupos(rel, grupo), 3), "limite": al["ruido_mov"],
            "que_es": "desvío del avance entre ejecuciones dentro de un ensayo (relativo)"}
        comp["desvio_avance_deg"] = {
            "sim": f"cambio de rumbo en cada avance: uniforme entre 0 y +{al['desvio_avance_deg']}° (siempre a la izquierda)",
            "medido": {"media": round(float(dpsi.mean()), 2), "desvio": round(float(dpsi.std(ddof=1)), 2),
                       "min": round(float(dpsi.min()), 1), "max": round(float(dpsi.max()), 1),
                       "negativos": round(float((dpsi < 0).mean()), 2)},
            "limite": [0.0, al["desvio_avance_deg"]],
            "que_es": "cambio de rumbo en avances y retrocesos (grados; incluye el ruido de la cámara)"}
        comp["desvio_avance_deg"]["cubierto"] = bool(dpsi.min() >= 0 and dpsi.max() <= al["desvio_avance_deg"])
    if aj:
        g = [x for _, x in giros]
        sol, ok, _ = _ajuste(g)
        ids = np.array([i for i, _ in giros])[ok]
        g = [x for x, o in zip(g, ok) if o]
        lado = np.array([x["accion"] for x in g])
        pred = np.array([(x["ms"] - sol[0]) / (sol[1] if x["accion"] == "GI" else sol[2]) for x in g])
        ratio = np.abs(np.degrees([x["giro_rad"] for x in g])) / pred
        gan = {(i, s): ratio[(ids == i) & (lado == s)].mean() for i in set(ids) for s in GIROS
               if ((ids == i) & (lado == s)).any()}
        por_ensayo = [(gan[(i, "GI")], gan[(i, "GD")]) for i in set(ids) if (i, "GI") in gan and (i, "GD") in gan]
        comp["g_giro"] = {
            "sim": f"ganancia del giro por episodio: 1 ± {al['g_giro']} (uniforme)",
            "medido": round(float(max(abs((a + b) / 2 - 1) for a, b in por_ensayo)), 3), "limite": al["g_giro"],
            "que_es": "mayor diferencia de un ensayo con la recta de todos (relativa)",
            "por_ensayo": {i: [round(float(gan[(i, s)]), 3) for s in GIROS] for i in sorted(set(ids))
                           if (i, "GI") in gan and (i, "GD") in gan}}
        comp["asimetria"] = {
            "sim": f"diferencia entre los dos lados por episodio: ± {al['asimetria']} (uniforme)",
            "medido": round(float(max(abs(a - b) / (a + b) for a, b in por_ensayo)), 3), "limite": al["asimetria"],
            "que_es": "mayor (GI − GD) / (GI + GD) de un ensayo, con la recta de cada lado ya calibrada"}
        comp["ruido_mov_giro"] = {
            "sim": f"ruido del giro en cada paso: normal, desvío {al['ruido_mov']} relativo",
            "medido": round(_dentro_de_grupos(ratio, [f"{i}/{s}" for i, s in zip(ids, lado)]), 3),
            "limite": al["ruido_mov"],
            "que_es": "desvío del giro entre ejecuciones dentro de un ensayo y un lado (relativo; los descartados del ajuste no entran)",
            "descartados": len(aj["descartados"])}
    for c in comp.values():
        if "cubierto" not in c:
            c["cubierto"] = bool(c["medido"] <= c["limite"])
    v["simulador"] = {"config": str(CONFIG_SIM.relative_to(RAIZ)).replace("\\", "/"), "comparacion": comp}
    return v


def cargar():
    if JSON.exists():
        return json.loads(JSON.read_text(encoding="utf-8"))
    return {"formato": 1,
            "descripcion": ("Identificación del sistema del robot (plan, 12.1). Una entrada por ensayo de pc/sysid.py, "
                            "con los datos crudos en sysid/crudos/. «vigente» junta los ensayos hechos con la "
                            "configuración que tiene cargada el robot y la compara con la aleatorización del simulador."),
            "unidades": "cm, grados y ms; avance en la dirección del rumbo inicial, lateral positivo a la izquierda",
            "ensayos": [], "vigente": None}


def guardar(d):
    CARPETA.mkdir(parents=True, exist_ok=True)
    JSON.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def registrar(ruta_crudo, nota="", cfg_actual=None):
    """Agrega (o reemplaza) la entrada del ensayo y recalcula «vigente»."""
    cab, filas = leer_crudo(ruta_crudo)
    d = cargar()
    eid = Path(ruta_crudo).stem
    entrada = {"id": eid, "crudo": str(Path(ruta_crudo).resolve().relative_to(CARPETA)).replace("\\", "/"),
               "fecha": cab.get("fecha"), "firmware": cab.get("firmware"), "pack_v": cab.get("pack_v"),
               "paquete": cab.get("paquete"), "nominal_m": cab["nominal_m"], "localizador": cab.get("localizador"),
               "config": cab["config"], "secuencia": cab.get("secuencia"), "nota": nota or cab.get("nota", ""),
               "resumen": resumir(filas, cab["nominal_m"])}
    d["ensayos"] = [e for e in d["ensayos"] if e["id"] != eid] + [entrada]
    d["ensayos"].sort(key=lambda e: e["id"])
    d["vigente"] = calcular_vigente(d["ensayos"], cfg_actual or cab["config"])
    guardar(d)
    return entrada


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from enlace import Http, resolver_robot
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    http = Http(resolver_robot())
    cfg = dict(l.split("=", 1) for l in http.config().splitlines() if "=" in l and not l.startswith("#"))
    d = cargar()
    d["vigente"] = calcular_vigente(d["ensayos"], cfg)
    guardar(d)
    print(json.dumps(d["vigente"], indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
