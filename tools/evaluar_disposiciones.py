"""Evalúa políticas ya entrenadas, en simulación, sobre las tres disposiciones de los ensayos reales.

Las disposiciones son las de la sección 12.5 del plan:
- A: arena vacía.
- B: tres obstáculos.
- C: pared con hueco.

Cada una tiene 10 pares de pose inicial y objetivo. Cada par se corre R veces, con ruido y aleatorización
distintos en cada repetición.

No entrena nada. Toma de `entrenamiento_auditable.py` solo las definiciones: configuración, mapas, simulador,
entorno y políticas. Las ejecuta sin correr ninguna celda de la notebook, y no escribe nada en `runs/`.

Antes de evaluar, comprueba que reproduce `eval_episodios.csv` de la corrida en un agente ya publicado. Si no
coincide, se detiene: querría decir que el código de la notebook cambió desde la corrida.

    python tools/evaluar_disposiciones.py [--corrida FULL_c9d1c8d2] [--repeticiones 100] [--salida sim2real/...]
"""
import argparse
import ast
import csv
import json
import math
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = RAIZ / "entrenamiento_auditable.py"


def cargar_notebook(run_dir):
    """Ejecuta las definiciones de la notebook (imports, constantes, funciones y clases) en un espacio propio."""
    arbol = ast.parse(FUENTE.read_text(encoding="utf-8"))
    nombres_asig = {"AV", "NOMBRES_ACC", "EXITO", "NOMBRES_RES", "CONFIG_BASE", "CAMBIOS_MODO", "HASH_MAPAS",
                    "AGENTES", "ALIAS", "GRUPOS", "LEJOS_MM", "SEG_MAX", "COLUMNAS_EVAL"}
    nodos = []
    for n in arbol.body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            nodos.append(n)
        elif isinstance(n, (ast.Import, ast.ImportFrom)) and "IPython" not in ast.unparse(n):
            nodos.append(n)
        elif isinstance(n, ast.Assign):
            destinos = {x.id for t in n.targets for x in ast.walk(t) if isinstance(x, ast.Name)}
            if destinos & nombres_asig:
                nodos.append(n)
    ns = {"__name__": "notebook", "MODO": "INFORME", "ENTRENA": False, "HILOS": 0}
    exec(compile(ast.Module(nodos, []), str(FUENTE), "exec"), ns)
    ns["CFG"] = ns["congelar"](json.loads((run_dir / "config.json").read_text(encoding="utf-8")))
    return ns


# --- disposiciones (milímetros, en el marco de la arena de 1600 x 1200 del simulador) ---
def caja(cx, cy, w, h, ang_deg):
    """Los 4 lados de una caja girada, como segmentos [x1, y1, x2, y2] redondeados a mm."""
    c, s = math.cos(math.radians(ang_deg)), math.sin(math.radians(ang_deg))
    esq = [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]
    p = [(round(cx + x * c - y * s), round(cy + x * s + y * c)) for x, y in esq]
    return [[*p[i], *p[(i + 1) % 4]] for i in range(4)]


DISPOSICIONES = {
    "A": {"nombre": "arena vacía", "obstaculos": []},
    # Tres cajas de caras planas (sección 15, riesgo 1): dos de 20 x 20 cm en diagonal en el centro y una de
    # 30 x 20 cm pegada a las dos paredes en la esquina (0, 0). Todos los pasos abiertos miden 27 cm o más (el robot mide 24), así que no
    # hay pasos que parezcan transitables y no lo sean. Con 3 cajas en el centro no queda lugar para objetivos a
    # 30 cm de todo, que es la regla del banco de mapas. Salió de una búsqueda con esas reglas (ver sim2real/LEEME.md).
    "B": {"nombre": "tres obstáculos", "cajas": [(150, 100, 300, 200, 0), (1100, 450, 200, 200, 0), (550, 800, 200, 200, 0)]},
    # Pared de lado a lado en x = 80 cm, con un hueco de 45 cm centrado en y = 60 cm. Sin más obstáculos.
    "C": {"nombre": "pared con hueco", "obstaculos": [[800, 0, 800, 375], [800, 825, 800, 1200]]},
}
DISPOSICIONES["B"]["obstaculos"] = [s for c in DISPOSICIONES["B"]["cajas"] for s in caja(*c)]


def _pares_validos(nb, segs_obst, B, rng, solo_cruzan=False, device="cpu"):
    """B pares al azar sobre unos obstáculos fijos. Devuelve los candidatos, cuáles valen y el camino más corto."""
    import numpy as np
    M, LEJOS, SEG_MAX = nb["CFG"].mapas, nb["LEJOS_MM"], nb["SEG_MAX"]
    W, H = 1600, 1200
    segs = [[0, 0, W, 0], [W, 0, W, H], [W, H, 0, H], [0, H, 0, 0]] + segs_obst
    segs += [[LEJOS, LEJOS, LEJOS, LEJOS + 1]] * (SEG_MAX - len(segs))
    r5 = lambda a: (np.rint(a / 50) * 50).astype(np.int64)
    ini = np.stack([r5(rng.integers(M.despeje_inicio_mm, W - M.despeje_inicio_mm + 1, B)),
                    r5(rng.integers(M.despeje_inicio_mm, H - M.despeje_inicio_mm + 1, B)),
                    rng.integers(0, 24, B) * 15], -1)
    obj = np.stack([r5(rng.integers(M.despeje_objetivo_mm, W - M.despeje_objetivo_mm + 1, B)),
                    r5(rng.integers(M.despeje_objetivo_mm, H - M.despeje_objetivo_mm + 1, B))], -1)
    cand = {"segs": np.broadcast_to(np.array(segs), (B, SEG_MAX, 4)).copy(),
            "circ": np.broadcast_to(np.array([[LEJOS, LEJOS, 10]] * 6), (B, 6, 3)).copy(), "ini": ini, "obj": obj}
    ok = np.ones(B, bool)
    if solo_cruzan:
        ok &= (ini[:, 0] - 800) * (obj[:, 0] - 800) < 0
    ok, camino = nb["_validar"](cand, ok, M, device)
    # La recta de inicio a objetivo pasa a menos de 15 cm de un obstáculo (no de las paredes): no se puede ir derecho.
    bloqueado = np.array([any(_dist_seg_seg((ini[i, 0], ini[i, 1], obj[i, 0], obj[i, 1]), t) < 150 for t in segs_obst)
                          if ok[i] else False for i in range(B)])
    return cand, ok, camino, bloqueado


def _dist_punto_seg(px, py, s):
    ax, ay, bx, by = s
    ex, ey = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * ex + (py - ay) * ey) / max(ex * ex + ey * ey, 1e-9)))
    return math.hypot(px - ax - t * ex, py - ay - t * ey)


def _cortan(s, t):
    (ax, ay, bx, by), (cx, cy, dx, dy) = s, t
    o = lambda px, py, qx, qy, rx, ry: (qx - px) * (ry - py) - (qy - py) * (rx - px)
    return o(ax, ay, bx, by, cx, cy) * o(ax, ay, bx, by, dx, dy) < 0 and o(cx, cy, dx, dy, ax, ay) * o(cx, cy, dx, dy, bx, by) < 0


def _dist_seg_seg(s, t):
    if _cortan(s, t):
        return 0.0
    return min(_dist_punto_seg(s[0], s[1], t), _dist_punto_seg(s[2], s[3], t), _dist_punto_seg(t[0], t[1], s), _dist_punto_seg(t[2], t[3], s))


def _dist_cajas(sa, sb):
    """Distancia entre dos cajas convexas que no se tocan: el mínimo de vértice a lado, en los dos sentidos."""
    return min(min(_dist_punto_seg(s[0], s[1], t) for s in a for t in b) for a, b in ((sa, sb), (sb, sa)))


def armar_banco(nb, disp, n_pares, semilla, device="cpu"):
    """n_pares de inicio y objetivo válidos con las mismas reglas que el banco de mapas.

    Las reglas son: inicio a 17 cm o más de todo, objetivo a 30 cm o más, 40 cm entre los dos y camino libre.
    Las posiciones se redondean a 5 cm y los rumbos a 15°, para marcarlas en el piso. En C, la mitad de los
    pares cruza de izquierda a derecha y la otra mitad, al revés."""
    import numpy as np
    rng = np.random.default_rng(semilla)
    es_C = disp is DISPOSICIONES["C"]
    cand, ok, camino, bloq = _pares_validos(nb, disp["obstaculos"], 2048, rng, solo_cruzan=es_C, device=device)
    ini = cand["ini"]
    validos = np.nonzero(ok)[0]
    if es_C:
        izq = [i for i in validos if ini[i, 0] < 800][: n_pares // 2]
        der = [i for i in validos if ini[i, 0] > 800][: n_pares - n_pares // 2]
        sel = np.array([x for par in zip(izq, der) for x in par])
    elif disp is DISPOSICIONES["B"]:   # 6 de 10 con una caja en el camino directo
        n_est = round(0.6 * n_pares)
        estorban = [i for i in validos if bloq[i]][:n_est]
        libres = [i for i in validos if not bloq[i]][: n_pares - len(estorban)]
        sel = np.array(sorted(estorban + libres))
    else:
        sel = validos[:n_pares]
    assert len(sel) == n_pares, f"solo {len(sel)} pares válidos"
    banco = {k: cand[k][sel] for k in ("segs", "circ", "ini", "obj")}
    banco["camino"], banco["tipo"] = camino[sel], np.zeros(n_pares, np.int64)
    return {k: np.asarray(v).astype(np.int32) for k, v in banco.items()}


def correr(nb, cfg, banco, politica, repeticiones, semilla):
    """Cada par del banco, `repeticiones` veces con ruido distinto. Devuelve una fila por episodio."""
    bt = nb["banco_a_tensores"](banco, "cpu")
    env = nb["EntornoLote"](cfg, bt, bt.n * repeticiones, "cpu", semilla, modo="fijo")
    return nb["correr_episodios"](env, politica)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--corrida", default="FULL_c9d1c8d2")
    ap.add_argument("--repeticiones", type=int, default=100)
    ap.add_argument("--pares", type=int, default=10)
    ap.add_argument("--semilla", type=int, default=3001, help="ruido de la evaluación; la misma para todas las políticas")
    ap.add_argument("--salida", default="")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    import numpy as np
    import torch
    torch.set_num_threads(8)
    run_dir = RAIZ / "runs" / a.corrida
    nb = cargar_notebook(run_dir)
    CFG, EXITO, CHOQUE, TIEMPO, FALSA = nb["CFG"], nb["EXITO"], nb["CHOQUE"], nb["TIEMPO"], nb["FALSA"]
    salida = Path(a.salida) if a.salida else RAIZ / "sim2real" / f"disposiciones_{a.corrida}"
    salida.mkdir(parents=True, exist_ok=True)

    def pesos(agente, semilla):
        return dict(np.load(run_dir / agente / f"s{semilla}" / "actor.npz"))

    # 1) El código actual reproduce la corrida publicada (E1/avanzada s0 y E3/H1 s0 en el banco de evaluación).
    eval_csv = list(csv.DictReader(open(run_dir / "eval_episodios.csv", encoding="utf-8")))
    bt_eval = nb["banco_a_tensores"](dict(np.load(run_dir / "mapas_evaluacion.npz")), "cpu")
    for exp_ag, sem in (("E1/avanzada", 0), ("E3/H1", 0)):
        exp, ag = exp_ag.split("/")
        r = nb["evaluar"](nb["cfg_agente"](exp_ag), bt_eval, nb["pol_actor"](pesos(exp_ag, sem), "cpu"), CFG.evaluacion.semilla_evaluacion)
        pub = {int(f["mapa"]): (int(f["resultado"]), int(f["pasos"])) for f in eval_csv
               if f["banco"] == "eval" and f["exp"] == exp and f["agente"] == ag and f["semilla"] == str(sem) and f["condicion"] == "estandar"}
        iguales = sum(pub[int(m)] == (int(res), int(p)) for m, res, p in zip(r["mapa"], r["resultado"], r["pasos"]))
        print(f"Reproducción de {exp_ag} s{sem}: {iguales} de {len(pub)} episodios iguales (resultado y pasos)")
        assert iguales == len(pub), "el código de la notebook no reproduce la corrida publicada"

    # 2) Las disposiciones
    cajas = DISPOSICIONES["B"]["cajas"]
    print("Disposición B: " + "; ".join(f"caja de {w / 10:.0f} x {h / 10:.0f} cm en ({x / 1000:.2f}, {y / 1000:.2f}) m, girada {g}°"
                                                           for x, y, w, h, g in cajas))
    (salida / "disposicion_B.json").write_text(json.dumps({"cajas_mm": [dict(zip(("x", "y", "ancho", "alto", "giro_deg"), c)) for c in cajas]},
                                                          indent=1), encoding="utf-8")
    bancos = {k: armar_banco(nb, d, a.pares, a.semilla + i) for i, (k, d) in enumerate(DISPOSICIONES.items())}
    with open(salida / "pares.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["disposicion", "par", "inicio_x_m", "inicio_y_m", "rumbo_deg", "objetivo_x_m", "objetivo_y_m", "camino_m"])
        for k, b in bancos.items():
            for i in range(a.pares):
                w.writerow([k, i + 1, b["ini"][i, 0] / 1000, b["ini"][i, 1] / 1000, int(b["ini"][i, 2]),
                            b["obj"][i, 0] / 1000, b["obj"][i, 1] / 1000, round(b["camino"][i] / 1000, 2)])
    np.savez_compressed(salida / "mapas_disposiciones.npz", **{f"{k}_{c}": v for k, b in bancos.items() for c, v in b.items()})

    # 3) Políticas y condiciones
    politicas = [("E1/avanzada s0 (exportada)", "E1/avanzada", [0]),
                 ("E1/avanzada, 5 semillas", "E1/avanzada", [0, 1, 2, 3, 4]),
                 ("E3/H1 (paragolpes), 3 semillas", "E3/H1", [0, 1, 2]),
                 ("Heurística + máscara avanzada", "heuristica", [0])]
    condiciones = {"estandar": 1.0, "aleat_x2": 2.0}
    filas, resumen = [], []
    for nombre, agente, semillas in politicas:
        for cond, escala in condiciones.items():
            base = "E1/avanzada" if agente == "heuristica" else agente
            cfg = nb["congelar"](nb["fusionar"](nb["descongelar"](nb["cfg_agente"](base)), {"aleatorizacion": {"escala": escala}}))
            for k, b in bancos.items():
                res, cont, pasos = [], [], []
                for s in semillas:
                    pol = nb["PolHeuristica"](nb["derivar"](cfg)) if agente == "heuristica" else nb["pol_actor"](pesos(agente, s), "cpu")
                    r = correr(nb, cfg, b, pol, a.repeticiones, a.semilla + 100 * (ord(k) - 64))
                    res.append(r["resultado"]); cont.append(r["contactos"]); pasos.append(r["pasos"])
                    for i in range(len(r["mapa"])):
                        filas.append([nombre, agente, s, cond, k, int(r["mapa"][i]) + 1, int(r["resultado"][i]), int(r["pasos"][i]),
                                      int(r["contactos"][i]), round(float(r["distancia"][i]), 3)])
                res, cont, pasos = np.concatenate(res), np.concatenate(cont), np.concatenate(pasos)
                n, ex = len(res), res == EXITO
                lo, hi = nb["wilson"](int(ex.sum()), n)
                por_par = [float(ex[(np.arange(n) % a.pares) == p].mean()) for p in range(a.pares)]
                resumen.append({"politica": nombre, "condicion": cond, "disposicion": k, "n": n, "exito": float(ex.mean()), "ic95": [lo, hi],
                                "exito_limpio": float((ex & (cont == 0)).mean()), "choque": float((res == CHOQUE).mean()),
                                "tiempo": float((res == TIEMPO).mean()), "falsa": float((res == FALSA).mean()),
                                "pasos_exito": float(pasos[ex].mean()) if ex.any() else None, "exito_por_par": por_par})
                print(f"{nombre:32s} {cond:9s} {k}: éxito {100 * ex.mean():5.1f} % [{100 * lo:.1f}; {100 * hi:.1f}]  limpio {100 * resumen[-1]['exito_limpio']:5.1f} %"
                      f"  choque {100 * resumen[-1]['choque']:5.1f} %  tiempo {100 * resumen[-1]['tiempo']:4.1f} %  falsa {100 * resumen[-1]['falsa']:4.1f} %"
                      f"  peor par {100 * min(por_par):3.0f} %")
    with open(salida / "episodios.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["politica", "agente", "semilla", "condicion", "disposicion", "par", "resultado", "pasos", "contactos", "distancia"])
        w.writerows(filas)
    (salida / "resumen.json").write_text(json.dumps({"corrida": a.corrida, "config_hash": nb["hash_json"](nb["descongelar"](CFG)),
                                                     "repeticiones": a.repeticiones, "pares": a.pares, "semilla": a.semilla,
                                                     "resultados": resumen}, indent=1, ensure_ascii=False), encoding="utf-8")

    # 4) Figura de las disposiciones con sus pares
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ejes = plt.subplots(1, 3, figsize=(15, 4.6))
    for ax, (k, b) in zip(ejes, bancos.items()):
        nb["dibujar_mapa"](ax, b, 0)
        for i in range(a.pares):
            sx, sy, rumbo = b["ini"][i] / [1000, 1000, 1]
            gx, gy = b["obj"][i] / 1000
            ax.annotate("", (gx, gy), (sx, sy), arrowprops=dict(arrowstyle="-", color="#b0b0b0", lw=0.6, ls=":"))
            ax.plot(sx, sy, "o", color="#2563eb", ms=4)
            ax.arrow(sx, sy, 0.07 * math.cos(math.radians(rumbo)), 0.07 * math.sin(math.radians(rumbo)), head_width=0.025, color="#2563eb", lw=0.8)
            ax.text(sx + 0.02, sy + 0.02, str(i + 1), fontsize=7, color="#2563eb")
            ax.plot(gx, gy, "x", color="#0ca30c", ms=6, mew=1.6)
            ax.text(gx + 0.02, gy - 0.05, str(i + 1), fontsize=7, color="#0ca30c")
        ax.set_title(f"{k}: {DISPOSICIONES[k]['nombre']}", fontsize=10)
    fig.suptitle("Disposiciones de los ensayos: 10 pares de inicio (azul, con su rumbo) y objetivo (verde)", fontsize=10)
    fig.tight_layout()
    fig.savefig(salida / "disposiciones.png", dpi=130)
    print("Resultados en", salida)


if __name__ == "__main__":
    main()
