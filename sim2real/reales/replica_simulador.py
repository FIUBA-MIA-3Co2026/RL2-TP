"""Los 33 episodios reales del 8/12 que cuentan, repetidos en el simulador, para compararlos uno a uno.

Para cada episodio, el simulador del entrenamiento recibe:
- la arena real, de 1,58 × 1,26 m;
- las cajas donde las midió la cámara;
- la pose inicial medida y el mismo objetivo;
- la misma política: E3/H1 s0, que es el paquete f82d285c del robot (mismos pesos y mismos parámetros).

La configuración del simulador no cambia: la observación se normaliza con la arena del entrenamiento, igual que en
el firmware. Solo cambian las paredes.

Cada episodio se corre así:
- **una vez sin ruido** (aleatorización en 0). Es la trayectoria de los GIF, al lado del recorrido real;
- **R veces con la aleatorización del entrenamiento.** Da la probabilidad de llegar en el simulador.

Las reglas de fin son las del ensayo real:
- sin obstáculos y con una caja, el primer contacto termina el episodio como choque. En el simulador se corre con
  la regla de H1 y se corta en el primer contacto: hasta ese paso, las dos reglas dan la misma trayectoria;
- con dos cajas, la regla del entrenamiento con paragolpes: más de 5 pasos seguidos con contacto es choque.

Antes de correr, comprueba que el código de la notebook reproduce la evaluación publicada de E3/H1 s0.

Los GIF salen de los registros de pc/ensayos/2026-12-08, que git ignora: se arman solo en la PC de los ensayos. Con
--sin-gif, el script corre con lo que está en el repositorio.

    python sim2real/reales/replica_simulador.py [--repeticiones 100] [--sin-gif] [--solo vacia_A1,dos_cajas_05]
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
REALES = Path(__file__).resolve().parent
ENS = RAIZ / "pc" / "ensayos" / "2026-12-08"
GIFS = RAIZ / "gifs_sim_vs_real"
CORRIDA, AGENTE, SEMILLA_POL = "FULL_c9d1c8d2", "E3/H1", 0
W_M, H_M = 1.58, 1.26                 # arena real, interior (pc/calibracion/arena_setup_A.json)
SONAR_REAL_M = 0.11                   # sonar al eje de giro en el robot real (en el simulador, 0,08)
SEMILLA_RUIDO = 4001

SERIES = {
    "vacia": {"nombre": "Arena vacía", "csv": "2026-12-08_disposicion_A.csv", "contacto_termina": True},
    "id5": {"nombre": "Objetivo marcado, sin obstáculos", "csv": "2026-12-08_id5_sin_obstaculos.csv", "contacto_termina": True},
    "una_caja": {"nombre": "Una caja", "csv": "2026-12-08_una_caja.csv", "contacto_termina": True},
    "dos_cajas": {"nombre": "Dos cajas", "csv": "2026-12-08_dos_cajas.csv", "contacto_termina": False},
}


def num(x):
    return float(x) if x not in ("", None) else None


def lista(x):
    return {int(v) for v in str(x or "").split()}


def episodios_reales():
    """Los 33 episodios que cuentan, con su escenario y lo que pasó en la arena."""
    eps = []
    for clave, s in SERIES.items():
        for f in csv.DictReader(open(REALES / s["csv"], encoding="utf-8")):
            if clave == "vacia" and f["valido"] != "1":
                continue
            if clave == "una_caja" and f["resultado_arbitro"] == "anulado":
                continue
            if clave == "dos_cajas" and f["grupo"] != "serie":
                continue
            cajas = []
            if clave == "una_caja":
                cajas = [(num(f["caja_x"]), num(f["caja_y"]), num(f["caja_giro_deg"]), num(f["caja_largo_m"]), num(f["caja_ancho_m"]))]
            elif clave == "dos_cajas":
                cajas = [(num(f[f"caja{i}_x"]), num(f[f"caja{i}_y"]), num(f[f"caja{i}_giro_deg"]), num(f[f"caja{i}_largo_m"]),
                          num(f[f"caja{i}_ancho_m"])) for i in (1, 2)]
            etiqueta = f["par"] if clave == "vacia" else f"{int(f['n']):02d}" if clave != "id5" else f["n"]
            real_ok = f["resultado_arbitro"] == "exito"
            eps.append({
                "serie": clave, "etiqueta": etiqueta, "nombre": f"{clave}_{etiqueta}", "episodio": int(f["episodio"]),
                "inicio": (num(f["inicio_x"]), num(f["inicio_y"]), num(f["rumbo_deg"])),
                "objetivo": (num(f["objetivo_x"]), num(f["objetivo_y"])), "cajas": cajas,
                "contacto_termina": s["contacto_termina"],
                "real": {"resultado": "exito" if real_ok else "choque", "pasos": int(f["pasos"]),
                         "d_final": num(f.get("d_camara_m")) if real_ok else None,
                         "limpio": real_ok if s["contacto_termina"] else f["limpio"] == "1",
                         "atascado_en": int(f["atascado_en"]) if f.get("atascado_en") else None,
                         "bloqueados": lista(f.get("pasos_bloqueados"))},
            })
    return eps


def esquinas(cx, cy, giro_deg, largo, ancho):
    c, s = math.cos(math.radians(giro_deg)), math.sin(math.radians(giro_deg))
    return [(cx + x * c - y * s, cy + x * s + y * c) for x, y in
            ((-largo / 2, -ancho / 2), (largo / 2, -ancho / 2), (largo / 2, ancho / 2), (-largo / 2, ancho / 2))]


def banco(nb, eps):
    """Un mapa por episodio, en milímetros, con el formato de los bancos de la notebook."""
    LEJOS, SEG_MAX = nb["LEJOS_MM"], nb["SEG_MAX"]
    Wm, Hm = W_M * 1000, H_M * 1000
    segs, ini, obj = [], [], []
    for e in eps:
        s = [[0, 0, Wm, 0], [Wm, 0, Wm, Hm], [Wm, Hm, 0, Hm], [0, Hm, 0, 0]]
        for c in e["cajas"]:
            p = [(x * 1000, y * 1000) for x, y in esquinas(*c)]
            s += [[*p[i], *p[(i + 1) % 4]] for i in range(4)]
        s += [[LEJOS, LEJOS, LEJOS, LEJOS + 1]] * (SEG_MAX - len(s))
        segs.append(s)
        ini.append([e["inicio"][0] * 1000, e["inicio"][1] * 1000, e["inicio"][2]])
        obj.append([e["objetivo"][0] * 1000, e["objetivo"][1] * 1000])
    n = len(eps)
    return {"segs": np.array(segs, float), "circ": np.array([[[LEJOS, LEJOS, 10]] * 6] * n, float),
            "ini": np.array(ini, float), "obj": np.array(obj, float), "camino": np.zeros(n), "tipo": np.zeros(n, np.int64)}


def clase_entorno(nb):
    """EntornoLote que además anota, por episodio, el primer contacto, los contactos de cada paso y la distancia final."""
    import torch

    class Entorno(nb["EntornoLote"]):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.primer_contacto = torch.full((self.N,), -1, dtype=torch.long)
            self.d_contacto = torch.zeros(self.N)
            self.d_final = torch.zeros(self.N)
            self.contactos_paso = []

        def mover(self, a, psi_ref, zn, zu):
            r = super().mover(a, psi_ref, zn, zu)
            nuevo = r[0] & self.activo & (self.primer_contacto < 0)
            self.primer_contacto = torch.where(nuevo, self.t, self.primer_contacto)
            self.d_contacto = torch.where(nuevo, (self.pos - self.obj).norm(dim=1), self.d_contacto)
            self.contactos_paso.append((r[0] & self.activo).clone())
            return r

        def step(self, a):
            antes = self.activo.clone()
            out = super().step(a)
            termina = antes & ~self.activo
            self.d_final = torch.where(termina, (self.pos - self.obj).norm(dim=1), self.d_final)
            return out

    return Entorno


def correr(nb, cfg, bt, n_rep, semilla, grabar=False):
    """Cada mapa n_rep veces (modo fijo). Devuelve resultados con la regla de contacto aplicada después, y el entorno."""
    Entorno = clase_entorno(nb)
    env = Entorno(cfg, bt, bt.n * n_rep, "cpu", semilla, modo="fijo", grabar=grabar)
    pol = nb["pol_actor"](dict(np.load(RAIZ / "runs" / CORRIDA / AGENTE / f"s{SEMILLA_POL}" / "actor.npz")), "cpu")
    r = nb["correr_episodios"](env, pol)
    r["primer_contacto"] = env.primer_contacto.numpy()
    r["d_contacto"] = env.d_contacto.numpy()
    r["d_final"] = env.d_final.numpy()
    return r, env


def aplicar_regla(nb, r, termina_al_contacto):
    """Resultado, pasos y distancia final con la regla de la serie (array booleano por episodio)."""
    res, pasos, d = r["resultado"].copy(), r["pasos"].copy(), r["d_final"].copy()
    corta = termina_al_contacto & (r["primer_contacto"] > 0)
    res[corta] = nb["CHOQUE"]
    pasos[corta] = r["primer_contacto"][corta]
    d[corta] = r["d_contacto"][corta]
    return res, pasos, d


def p_como_mucho(ps, k):
    """P(X ≤ k) para X = suma de Bernoulli(p_i) independientes."""
    dist = np.zeros(len(ps) + 1)
    dist[0] = 1.0
    for p in ps:
        dist[1:] = dist[1:] * (1 - p) + dist[:-1] * p
        dist[0] *= 1 - p
    return float(dist[:k + 1].sum())


def recorrido_real(e, alc_max):
    """Poses de la cámara antes de cada decisión, acción, sonar y contacto, hasta el final oficial del episodio."""
    carpetas = list(ENS.glob(f"*_ep{e['episodio']}"))
    assert len(carpetas) == 1, f"no encuentro el registro del episodio {e['episodio']}"
    pasos = [json.loads(l) for l in open(carpetas[0] / "pasos.jsonl", encoding="utf-8")]
    pasos = sorted({p["paso"]: p for p in pasos}.values(), key=lambda p: p["paso"])
    fin = e["real"]["atascado_en"] or e["real"]["pasos"]
    poses, acc, sonar, contacto = [], [], [], []
    for p in pasos:
        if p["paso"] > fin:
            break
        pose = p["pose_rx"] if p["pose_intentos"] else p["pose_est"]
        poses.append(tuple(pose))
        acc.append(p["accion"] if p["accion"] < 5 else None)
        sonar.append(p["sonar_m"] if p["sonar_m"] < alc_max - 1e-3 else None)
        contacto.append(bool(p["paragolpes"]) or p["paso"] in e["real"]["bloqueados"])
    if len(poses) == fin:      # falta la pose final: la del registro
        r = json.loads((carpetas[0] / "resultado.json").read_text(encoding="utf-8"))
        poses.append(tuple(r["pose_final_camara"]))
        acc.append(None); sonar.append(None); contacto.append(False)
    return {"pos": np.array(poses), "acc": acc[:fin + 1], "sonar": sonar[:fin + 1], "contacto": contacto[:fin + 1]}


def recorrido_sim(env, i, pasos, K):
    """Lo mismo para el episodio i del simulador sin ruido, desde la traza grabada."""
    tr = env.traza
    pos = np.array([[float(tr[k]["pos"][i, 0]), float(tr[k]["pos"][i, 1]), float(tr[k]["psi"][i])] for k in range(pasos + 1)])
    acc = [int(tr[k + 1]["a"][i]) for k in range(pasos)] + [None]
    sonar = [float(tr[k]["s"][i, 0]) if float(tr[k]["s"][i, 0]) < K.alc_max - 1e-6 else None for k in range(pasos + 1)]
    contacto = [False] + [bool(env.contactos_paso[k][i]) for k in range(pasos)]
    return {"pos": pos, "acc": acc, "sonar": sonar, "contacto": contacto}


# --- GIF ---
AZUL, NARANJA, VERDE, ROJO, TINTA, GRIS = "#2563eb", "#ea580c", "#047857", "#b91c1c", "#121212", "#6b7280"


def coma(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


def texto_resultado(res, pasos, d):
    if res == "exito":
        return f"Llegó a {coma(d * 100)} cm, en {pasos} pasos", VERDE
    if res == "choque":
        return f"Choque en el paso {pasos}", ROJO
    if res == "falsa":
        return f"Declaró la llegada lejos, en el paso {pasos}", ROJO
    return f"Tiempo agotado: {pasos} pasos", ROJO


def armar_gif(e, sim, real, sim_res, real_res, rep, ruta, nombres_acc, d_son_sim):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Polygon
    from PIL import Image

    fig, ejes = plt.subplots(1, 2, figsize=(10, 5.75), dpi=96)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.84, bottom=0.115, wspace=0.04)
    gx, gy = e["objetivo"]
    sx, sy, srum = e["inicio"]
    tit = (f"{SERIES[e['serie']]['nombre']} · {'par' if e['serie'] == 'vacia' else 'corrida'} {e['etiqueta'].lstrip('0')}"
           f" · inicio ({coma(sx, 2)}; {coma(sy, 2)}), {srum:.0f}° · objetivo ({coma(gx, 2)}; {coma(gy, 2)})")
    sub = f"Simulador con ruido, {rep['n']} repeticiones: llega {rep['exito'] * 100:.0f} % [{rep['lo'] * 100:.0f}; {rep['hi'] * 100:.0f}]"
    if not e["contacto_termina"]:
        sub += f"; sin ningún contacto, {rep['limpio'] * 100:.0f} %"
    fig.text(0.5, 0.958, tit, ha="center", va="center", fontsize=11.5, color=TINTA, weight="bold")
    fig.text(0.5, 0.91, sub, ha="center", va="center", fontsize=10.5, color=GRIS)
    fig.text(0.5, 0.012, "Violeta: la lectura del sonar en ese paso. Robot en rojo: contacto en el paso. Círculo verde: llegada (15 cm).",
             ha="center", va="bottom", fontsize=8.5, color=GRIS)
    paneles = []
    for ax, (nombre, rec, res, color, d_son) in zip(ejes, (("Simulador, sin ruido", sim, sim_res, AZUL, d_son_sim),
                                                         ("Robot real, poses de la cámara", real, real_res, NARANJA, SONAR_REAL_M))):
        ax.set_xlim(-0.04, W_M + 0.04); ax.set_ylim(-0.04, H_M + 0.04); ax.set_aspect("equal"); ax.axis("off")
        ax.add_patch(Polygon([(0, 0), (W_M, 0), (W_M, H_M), (0, H_M)], closed=True, fill=False, ec=TINTA, lw=2.2))
        for c in e["cajas"]:
            ax.add_patch(Polygon(esquinas(*c), closed=True, fc="#cfd5dd", ec="#3a3f47", lw=1.4))
        ax.add_patch(Circle((gx, gy), 0.15, fc=VERDE, alpha=0.14, lw=0))
        ax.add_patch(Circle((gx, gy), 0.15, fill=False, ec=VERDE, lw=1.0, alpha=0.7))
        ax.plot(gx, gy, marker="x", color=VERDE, ms=9, mew=2.2)
        ax.annotate("", (sx + 0.12 * math.cos(math.radians(srum)), sy + 0.12 * math.sin(math.radians(srum))), (sx, sy),
                    arrowprops=dict(arrowstyle="-|>", color=GRIS, lw=1.2))
        ax.set_title(nombre, fontsize=11, color=color, weight="bold", pad=4)
        camino, = ax.plot([], [], "-", color=color, lw=2.0, alpha=0.85)
        puntos, = ax.plot([], [], "o", color=color, ms=2.6, alpha=0.85)
        rayo, = ax.plot([], [], "-", color="#7c3aed", lw=1.4, alpha=0.8)
        eco, = ax.plot([], [], "o", color="#7c3aed", ms=4)
        cuerpo = Circle((0, 0), 0.12, fill=False, ec=color, lw=1.8)
        ax.add_patch(cuerpo)
        frente, = ax.plot([], [], "-", color=color, lw=2.2)
        estado = ax.text(0.5, -0.025, "", transform=ax.transAxes, ha="center", va="top", fontsize=11, color=TINTA)
        paneles.append((rec, res, color, d_son, camino, puntos, rayo, eco, cuerpo, frente, estado))

    n_cuadros = max(len(sim["pos"]), len(real["pos"]))
    cuadros, duraciones = [], []
    for k in range(n_cuadros):
        for rec, res, color, d_son, camino, puntos, rayo, eco, cuerpo, frente, estado in paneles:
            m = len(rec["pos"]) - 1
            j = min(k, m)
            x, y, psi = rec["pos"][j]
            camino.set_data(rec["pos"][:j + 1, 0], rec["pos"][:j + 1, 1])
            puntos.set_data(rec["pos"][:j + 1, 0], rec["pos"][:j + 1, 1])
            u = (math.cos(psi), math.sin(psi))
            cuerpo.center = (x, y)
            cuerpo.set_edgecolor(ROJO if rec["contacto"][j] else color)
            cuerpo.set_linewidth(3.0 if rec["contacto"][j] else 1.8)
            frente.set_data([x, x + 0.12 * u[0]], [y, y + 0.12 * u[1]])
            s = rec["sonar"][j]
            if s is not None and j < m:
                ox, oy = x + d_son * u[0], y + d_son * u[1]
                rayo.set_data([ox, ox + s * u[0]], [oy, oy + s * u[1]])
                eco.set_data([ox + s * u[0]], [oy + s * u[1]])
            else:
                rayo.set_data([], []); eco.set_data([], [])
            if j < m:
                a = rec["acc"][j]
                estado.set_text(f"paso {j}   {nombres_acc[a] if a is not None else ''}   a {coma(math.hypot(x - gx, y - gy), 2)} m del objetivo")
                estado.set_color(TINTA)
            else:
                t, c = texto_resultado(*res)
                estado.set_text(t)
                estado.set_color(c)
        fig.canvas.draw()
        img = Image.frombuffer("RGBA", fig.canvas.get_width_height(), fig.canvas.buffer_rgba()).convert("RGB")
        cuadros.append(img.quantize(colors=64, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
        duraciones.append(300)
    duraciones[-1] = 3500
    plt.close(fig)
    cuadros[0].save(ruta, save_all=True, append_images=cuadros[1:], duration=duraciones, loop=0, optimize=True)
    return len(cuadros)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repeticiones", type=int, default=100)
    ap.add_argument("--sin-gif", action="store_true")
    ap.add_argument("--solo", default="", help="nombres de episodio separados por comas (para los GIF)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(RAIZ / "tools"))
    import torch
    from evaluar_disposiciones import cargar_notebook
    torch.set_num_threads(8)

    run_dir = RAIZ / "runs" / CORRIDA
    nb = cargar_notebook(run_dir)
    NOMBRES_RES, NOMBRES_ACC = nb["NOMBRES_RES"], nb["NOMBRES_ACC"]
    pesos = dict(np.load(run_dir / AGENTE / f"s{SEMILLA_POL}" / "actor.npz"))

    # 0) El código actual reproduce la evaluación publicada de la política.
    eval_csv = list(csv.DictReader(open(run_dir / "eval_episodios.csv", encoding="utf-8")))
    bt_eval = nb["banco_a_tensores"](dict(np.load(run_dir / "mapas_evaluacion.npz")), "cpu")
    exp, ag = AGENTE.split("/")
    r = nb["evaluar"](nb["cfg_agente"](AGENTE), bt_eval, nb["pol_actor"](pesos, "cpu"), nb["CFG"].evaluacion.semilla_evaluacion)
    pub = {int(f["mapa"]): (int(f["resultado"]), int(f["pasos"])) for f in eval_csv if f["banco"] == "eval" and f["exp"] == exp
           and f["agente"] == ag and f["semilla"] == str(SEMILLA_POL) and f["condicion"] == "estandar"}
    iguales = sum(pub[int(m)] == (int(x), int(p)) for m, x, p in zip(r["mapa"], r["resultado"], r["pasos"]))
    print(f"Reproducción de {AGENTE} s{SEMILLA_POL}: {iguales} de {len(pub)} episodios iguales")
    assert iguales == len(pub), "el código de la notebook no reproduce la corrida publicada"

    eps = episodios_reales()
    print(f"{len(eps)} episodios reales: " + ", ".join(f"{k} {sum(e['serie'] == k for e in eps)}" for k in SERIES))
    bt = nb["banco_a_tensores"](banco(nb, eps), "cpu")
    termina = np.array([e["contacto_termina"] for e in eps])
    cfg_base = nb["cfg_agente"](AGENTE)
    con_escala = lambda k: nb["congelar"](nb["fusionar"](nb["descongelar"](cfg_base), {"aleatorizacion": {"escala": k}}))
    K = nb["derivar"](cfg_base)

    # 1) Sin ruido, grabado
    r0, env0 = correr(nb, con_escala(0.0), bt, 1, SEMILLA_RUIDO, grabar=True)
    res0, pasos0, d0 = aplicar_regla(nb, r0, termina)
    # 2) Con la aleatorización del entrenamiento, R veces
    R = a.repeticiones
    rR, _ = correr(nb, con_escala(1.0), bt, R, SEMILLA_RUIDO)
    resR, pasosR, _ = aplicar_regla(nb, rR, np.tile(termina, R))
    n = len(eps)
    llega_h1 = (rR["resultado"] == nb["EXITO"]).reshape(R, n)       # con la regla de H1 en todas las series
    resR, pasosR, contR = resR.reshape(R, n), pasosR.reshape(R, n), rR["contactos"].reshape(R, n)

    filas, rep_de = [], {}
    for i, e in enumerate(eps):
        ex = resR[:, i] == nb["EXITO"]
        lo, hi = nb["wilson"](int(ex.sum()), R)
        rep = {"n": R, "exito": float(ex.mean()), "lo": lo, "hi": hi, "limpio": float((ex & (contR[:, i] == 0)).mean()),
               "llega_h1": float(llega_h1[:, i].mean()), "limpio_h1": float((llega_h1[:, i] & (contR[:, i] == 0)).mean()),
               "choque": float((resR[:, i] == nb["CHOQUE"]).mean()), "tiempo": float((resR[:, i] == nb["TIEMPO"]).mean()),
               "falsa": float((resR[:, i] == nb["FALSA"]).mean()),
               "pasos_mediana": float(np.median(pasosR[ex, i])) if ex.any() else None}
        rep_de[e["nombre"]] = rep
        sim_res = NOMBRES_RES[int(res0[i])]
        sim_limpio = sim_res == "exito" and int(r0["contactos"][i]) == 0
        filas.append({
            "serie": e["serie"], "episodio_n": e["etiqueta"], "episodio": e["episodio"],
            "inicio_x": e["inicio"][0], "inicio_y": e["inicio"][1], "rumbo_deg": e["inicio"][2],
            "objetivo_x": e["objetivo"][0], "objetivo_y": e["objetivo"][1],
            "distancia_inicial_m": round(math.hypot(e["inicio"][0] - e["objetivo"][0], e["inicio"][1] - e["objetivo"][1]), 3),
            "cajas": len(e["cajas"]), "contacto_termina": int(e["contacto_termina"]),
            "real_resultado": e["real"]["resultado"], "real_pasos": e["real"]["atascado_en"] or e["real"]["pasos"],
            "real_d_final_m": e["real"]["d_final"], "real_limpio": int(e["real"]["limpio"]),
            "sim_resultado": sim_res, "sim_pasos": int(pasos0[i]),
            "sim_d_final_m": round(float(d0[i]), 3) if sim_res == "exito" else "",
            "sim_contactos": int(r0["contactos"][i]) if not e["contacto_termina"] else int(r0["primer_contacto"][i] > 0),
            "sim_limpio": int(sim_limpio), "coinciden": int(sim_res == e["real"]["resultado"]),
            "sim_ruido_exito": round(rep["exito"], 3), "sim_ruido_exito_ic95": f"{lo:.3f}-{hi:.3f}",
            "sim_ruido_limpio": round(rep["limpio"], 3), "sim_ruido_llega_regla_h1": round(rep["llega_h1"], 3), "sim_ruido_choque": round(rep["choque"], 3),
            "sim_ruido_tiempo": round(rep["tiempo"], 3), "sim_ruido_falsa": round(rep["falsa"], 3),
            "sim_ruido_pasos_mediana": rep["pasos_mediana"],
            "gif": f"gifs_sim_vs_real/{e['nombre']}.gif",
        })
        print(f"  {e['nombre']:13s} real {e['real']['resultado']:6s} {filas[-1]['real_pasos']:4d} p | sim sin ruido {sim_res:6s} "
              f"{int(pasos0[i]):4d} p | sim con ruido llega {rep['exito'] * 100:5.1f} % [{lo * 100:.0f}; {hi * 100:.0f}]"
              f" limpio {rep['limpio'] * 100:5.1f} %")

    salida = REALES / "2026-12-08_replica_simulador.csv"
    with open(salida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)

    print("\nPor serie (llegadas):")
    print(f"  {'serie':10s} {'real':>8s} {'sim sin ruido':>14s} {'sim con ruido (esperado)':>26s} {'P(sim ≤ real)':>14s} {'P(sim ≥ real)':>14s}"
          f"   con la regla de H1: llega / sin contacto")
    for clave in list(SERIES) + ["total"]:
        sel = [i for i, e in enumerate(eps) if clave in ("total", e["serie"])]
        k_real = sum(filas[i]["real_resultado"] == "exito" for i in sel)
        k_sim = sum(filas[i]["sim_resultado"] == "exito" for i in sel)
        ps = [rep_de[eps[i]["nombre"]]["exito"] for i in sel]
        print(f"  {clave:10s} {k_real:3d} de {len(sel):2d} {k_sim:6d} de {len(sel):2d} {sum(ps):14.1f} de {len(sel):2d} ({100 * np.mean(ps):4.1f} %)"
              f" {p_como_mucho(ps, k_real):12.3f} {1 - p_como_mucho(ps, k_real - 1) if k_real else 1.0:14.3f}"
              f"   {100 * np.mean([rep_de[eps[i]['nombre']]['llega_h1'] for i in sel]):5.1f} % / "
              f"{100 * np.mean([rep_de[eps[i]['nombre']]['limpio_h1'] for i in sel]):5.1f} %")
    sel = [i for i, e in enumerate(eps) if e["serie"] == "dos_cajas"]
    k_real = sum(filas[i]["real_limpio"] for i in sel)
    ps = [rep_de[eps[i]["nombre"]]["limpio"] for i in sel]
    print(f"  dos cajas, sin ningún contacto: real {k_real} de {len(sel)}, sim sin ruido {sum(filas[i]['sim_limpio'] for i in sel)}, "
          f"sim con ruido {sum(ps):.1f} ({100 * np.mean(ps):.1f} %), P(sim ≤ real) {p_como_mucho(ps, k_real):.3f}")
    print("CSV:", salida.relative_to(RAIZ))

    if a.sin_gif:
        return
    GIFS.mkdir(exist_ok=True)
    solo = set(filter(None, a.solo.split(",")))
    for i, e in enumerate(eps):
        if solo and e["nombre"] not in solo:
            continue
        real = recorrido_real(e, K.alc_max)
        sim = recorrido_sim(env0, i, int(pasos0[i]), K)
        sim_res = (filas[i]["sim_resultado"], int(pasos0[i]), float(d0[i]))
        real_res = (e["real"]["resultado"], filas[i]["real_pasos"], e["real"]["d_final"] or 0.0)
        ruta = GIFS / f"{e['nombre']}.gif"
        nc = armar_gif(e, sim, real, sim_res, real_res, rep_de[e["nombre"]], ruta, NOMBRES_ACC, K.sonar_al_eje)
        print(f"  GIF {ruta.relative_to(RAIZ)}: {nc} cuadros, {ruta.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
