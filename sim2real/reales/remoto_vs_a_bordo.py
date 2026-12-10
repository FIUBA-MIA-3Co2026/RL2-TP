"""Red en la PC (REMOTO) contra red en el ESP32 (A_BORDO): 3 pares de episodios con dos cajas, el 10/12/2026.

En cada par, el mismo inicio y el mismo objetivo en los dos modos; el orden se alterna. Escribe
2026-12-10_remoto_vs_a_bordo.csv (una fila por tramo) e imprime la comparación: resultado, tiempo de decisión
(t_inferencia_us del robot: contrato + red; en REMOTO, además, la ida y vuelta por WiFi), tiempo de la red en la PC
(decisiones.jsonl), período del paso y en qué se va.

Lee los episodios de pc/ensayos/2026-12-10, que no están en el repositorio: corre solo en la PC de los ensayos.
Uso: python sim2real/reales/remoto_vs_a_bordo.py
"""
import csv
import json
import math
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
ENS = AQUI.parents[1] / "pc" / "ensayos" / "2026-12-10"
CSV = AQUI / "2026-12-10_remoto_vs_a_bordo.csv"
ACC = ["AV", "AL", "GI", "GD", "RE"]  # el orden de pc/protocolo.ACCIONES

# (par, modo, carpeta, gif publicado). El tercer A_BORDO tiene dos tramos: la PC lo paró por «giro bloqueado» en el
# paso 62, el operador vio que no estaba atascado y se siguió con `continuar` desde la misma posición.
TRAMOS = [
    (1, "REMOTO", "171155_ep1796944315", "gifs_remoto_vs_a_bordo/par1_remoto.gif"),
    (1, "A_BORDO", "171559_ep1796944559", "gifs_remoto_vs_a_bordo/par1_a_bordo.gif"),
    (2, "A_BORDO", "172050_ep1796944850", "gifs_remoto_vs_a_bordo/par2_a_bordo.gif"),
    (2, "REMOTO", "172152_ep1796944912", "gifs_remoto_vs_a_bordo/par2_remoto.gif"),
    (3, "REMOTO", "172334_ep1796945014", "gifs_remoto_vs_a_bordo/par3_remoto.gif"),
    (3, "A_BORDO", "172637_ep1796945197", "gifs_remoto_vs_a_bordo/par3_a_bordo_dos_tramos.gif"),
    (3, "A_BORDO", "173321_ep1796945601", "gifs_remoto_vs_a_bordo/par3_a_bordo_dos_tramos.gif"),
]


def leer(carpeta):
    d = ENS / carpeta
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    res = json.loads((d / "resultado.json").read_text(encoding="utf-8"))
    pasos = sorted((json.loads(l) for l in open(d / "pasos.jsonl", encoding="utf-8")), key=lambda x: x["paso"])
    dec = [json.loads(l) for l in open(d / "decisiones.jsonl", encoding="utf-8")] if (d / "decisiones.jsonl").exists() else []
    return meta, res, pasos, dec


def r(v, n=3):
    return None if v is None else round(float(v), n)


def fila(par, modo, carpeta, gif, cajas_previas, inicio_par):
    meta, res, pasos, dec = leer(carpeta)
    arb, rec = res["arbitro"], res["recalculo"]
    sigue = meta.get("continua")
    off = sigue["paso_offset"] if sigue else 0
    p0 = pasos[0]
    x, y, psi = p0["pose_rx"]
    cajas = meta.get("obstaculos") or cajas_previas
    decs = [p["t_inferencia_us"] / 1000 for p in pasos if p["accion"] != 255]
    per = np.diff([p["t_ms"] for p in pasos])
    f = {
        "par": par, "modo": modo, "tramo": 2 if sigue else 1, "episodio": meta["episodio"], "hora": carpeta[:6],
        "continua_de": sigue["episodio"] if sigue else "", "paso_inicial": off,
        "inicio_x": r(x), "inicio_y": r(y), "rumbo_deg": r(math.degrees(psi) % 360, 1),
        "objetivo_x": r(meta["objetivo"][0]), "objetivo_y": r(meta["objetivo"][1]),
        "distancia_inicial_m": r(math.hypot(meta["objetivo"][0] - x, meta["objetivo"][1] - y)),
    }
    for k, c in enumerate(cajas[:2], 1):
        f.update({f"caja{k}_x": r(c["centro"][0]), f"caja{k}_y": r(c["centro"][1]),
                  f"caja{k}_giro_deg": r(math.degrees(c["giro_rad"]), 1)})
    f["cajas_medidas"] = "si" if meta.get("obstaculos") else "del tramo 1 (foco bajo: no se vieron los ID 6 y 7)"
    if inicio_par is not None and not sigue:
        a = inicio_par
        f["desvio_inicio_cm"] = r(100 * math.hypot(x - a[0], y - a[1]), 1)
        f["desvio_inicio_deg"] = r((math.degrees(psi - a[2]) + 180) % 360 - 180, 1)
    f.update({
        "pack_v_inicio": r(p0["v_bat_mv"] / 1000, 2), "resultado_arbitro": arb["resultado"], "detalle": arb["detalle"],
        "motivo_robot": arb["motivo_robot"], "pasos": arb["pasos"], "d_camara_m": r(arb["d_camara"]),
        "pasos_con_paragolpes": " ".join(str(p + off) for p in arb["pasos_con_paragolpes"]),
        "pasos_bloqueados": " ".join(str(b["paso"] + off) for b in arb["bloqueos"]),
        "atascado_en": arb["atascado_en"] + off if arb.get("atascado_en") is not None else "",
        "vigilar_bloqueos": int(meta.get("vigilar_bloqueos", True)),
        "duracion_s": r((pasos[-1]["t_ms"] - p0["t_ms"]) / 1000, 1),
        "decision_mediana_ms": r(np.median(decs), 2), "decision_p95_ms": r(np.percentile(decs, 95), 2),
        "decision_max_ms": r(max(decs), 2),
        "red_pc_mediana_us": r(np.median([d["t_red_pc_us"] for d in dec]), 1) if dec else "",
        "paso_mediana_ms": r(np.median(per), 0) if len(per) else "",
        "recalculo_ok": int(rec["ok"]), "dif_logits": f"{rec['dif']['logits']:.1e}",
        "acciones": " ".join(ACC[p["accion"]] for p in pasos if p["accion"] != 255), "gif": gif,
    })
    return f, pasos, dec, (x, y, psi), cajas


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    filas, por_modo = [], {"REMOTO": [], "A_BORDO": []}
    inicio, cajas = {}, None
    for par, modo, carpeta, gif in TRAMOS:
        f, pasos, dec, ini, cajas = fila(par, modo, carpeta, gif, cajas, inicio.get(par))
        inicio.setdefault(par, ini)
        filas.append(f)
        por_modo[modo].append((pasos, dec))
    campos = list(dict.fromkeys(k for f in filas for k in f))
    for k in ("desvio_inicio_deg", "desvio_inicio_cm"):  # junto al inicio, aunque el primero de cada par no los tenga
        campos.remove(k)
        campos.insert(campos.index("distancia_inicial_m") + 1, k)
    with open(CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, campos)
        w.writeheader()
        w.writerows(filas)
    print(f"CSV: {CSV.name} ({len(filas)} tramos)\n")
    for f in filas:
        print(f"par {f['par']} {f['modo']:7s} tramo {f['tramo']}: {f['resultado_arbitro']} ({f['motivo_robot']}), "
              f"{f['pasos']} pasos, {f['duracion_s']} s, final a {f['d_camara_m']} m; decisión {f['decision_mediana_ms']} / "
              f"{f['decision_p95_ms']} / {f['decision_max_ms']} ms; paso {f['paso_mediana_ms']} ms; "
              f"inicio corrido {f.get('desvio_inicio_cm', '-')} cm, {f.get('desvio_inicio_deg', '-')}°")
    print()
    for modo, v in por_modo.items():
        dec = np.array([p["t_inferencia_us"] / 1000 for pasos, _ in v for p in pasos if p["accion"] != 255])
        red = np.array([d["t_red_pc_us"] for _, ds in v for d in ds])
        # El registro del paso k trae la decisión de k y el movimiento y la medición que lo precedieron: el período de
        # k-1 a k es decidir(k-1) + mover(k) + frenar y asentar(k) + medir(k) + el resto (telemetría y controles).
        partes = {"decidir": [], "mover": [], "frenar_asentar": [], "medir": [], "periodo": []}
        for pasos, _ in v:
            for a, b in zip(pasos, pasos[1:]):
                partes["decidir"].append(a["t_inferencia_us"] / 1000)
                partes["mover"].append(b["t_mover_ms"])
                partes["frenar_asentar"].append(b["t_frenar_ms"])
                partes["medir"].append(b["t_medir_ms"])
                partes["periodo"].append(b["t_ms"] - a["t_ms"])
        m = {k: float(np.mean(x)) for k, x in partes.items()}
        m["resto"] = m["periodo"] - m["decidir"] - m["mover"] - m["frenar_asentar"] - m["medir"]
        dur = sum((pasos[-1]["t_ms"] - pasos[0]["t_ms"]) / 1000 for pasos, _ in v)
        print(f"{modo}: {len(dec)} decisiones; mediana {np.median(dec):.2f} ms, p95 {np.percentile(dec, 95):.2f}, "
              f"máx {dec.max():.2f}, media {dec.mean():.2f}, desvío {dec.std():.2f}, más de 20 ms: {100 * np.mean(dec > 20):.0f} %; "
              f"decidir = {100 * dec.sum() / 1000 / dur:.2f} % de {dur:.1f} s de episodio")
        if len(red):
            print(f"   red en la PC: mediana {np.median(red):.1f} µs, p95 {np.percentile(red, 95):.1f}, máx {red.max():.1f} "
                  f"(n={len(red)})")
        print("   período medio {periodo:.0f} ms = decidir {decidir:.1f} + mover {mover:.0f} + frenar y asentar "
              "{frenar_asentar:.0f} + medir {medir:.0f} + resto {resto:.1f}".format(**m)
              + f"; mediana del período {np.median(partes['periodo']):.0f} ms")


if __name__ == "__main__":
    main()
