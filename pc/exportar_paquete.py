"""Arma el paquete de política `.pol` (y su `.json`) de un agente de una corrida.

    python pc/exportar_paquete.py --agente E3/H1 --semilla 0          # el candidato con paragolpes
    python pc/exportar_paquete.py --agente E1/avanzada --semilla 0    # el exportado por la notebook (H0)

Pasos:
1. Carga las definiciones de la notebook (sin correr celdas) y la configuración de la corrida.
2. Genera los vectores dorados como la sección 14 de la notebook: episodios del banco de evaluación, con
   la semilla de evaluación, hasta juntar 1.000 pasos. Si el agente es el que exportó la notebook, los compara
   con `export/golden_vectors.json`.
3. Reproduce cada paso dorado con el contrato en numpy (`pc/contrato.py`) a partir de las entradas crudas, y
   los logits con la red del paquete. Si algo no coincide, se detiene.
4. Escribe `<corrida>_<exp>_<agente>_s<semilla>.pol` y su `.json` en `pc/paquetes/`. No toca la corrida
   publicada.
"""
import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))
import contrato as C  # noqa: E402
import paquete as P  # noqa: E402

TOL_LOGITS, TOL_VALORES = 1e-4, 2e-5


def cargar_notebook(run_dir):
    spec = importlib.util.spec_from_file_location("evaluar_disposiciones", RAIZ / "tools" / "evaluar_disposiciones.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.cargar_notebook(run_dir)


def texto_params(nb, cfg):
    """Los valores del config que usan el estimador, la memoria, la observación y la máscara, tal como los usa
    el entorno en lote: los escalares como los calcula Python (el robot los pasa a float32 igual que torch) y
    los cosenos y senos de los sectores como los calcula torch en float32."""
    import torch
    K = nb["derivar"](cfg)
    ang = torch.arange(12, dtype=torch.float32) * (2 * math.pi / 12)
    cosJ, sinJ = torch.cos(ang).numpy(), torch.sin(ang).numpy()
    desp = lambda ds: [nb["despeje"](k, ds, K) for k in range(12)]
    fmt = lambda v: ",".join(repr(float(x)) for x in v) if isinstance(v, (list, tuple, np.ndarray)) else (
        repr(float(v)) if isinstance(v, float) else str(v))
    filas = [("contrato", C.CONTRATO), ("nivel", cfg.hardware.nivel), ("mascara.variante", cfg.mascara.variante),
             ("sectores", 12), ("ds", K.ds), ("grilla", K.grilla), ("diag", K.diag), ("alcance", K.alcance),
             ("alc_min", K.alc_min), ("alc_max", K.alc_max), ("sonar_al_eje", K.sonar_al_eje),
             ("radio_barrido", K.radio_barrido), ("margen", K.margen), ("edad_max", K.edad_max),
             ("edad_obj_max", K.edad_obj_max), ("d_freno", K.d_freno), ("d_largo", K.d_largo),
             ("theta_alineado", K.theta_alineado), ("re_max", K.re_max), ("despeje.AV", desp(K.ds[C.AV])),
             ("despeje.AL", desp(K.ds[C.AL])), ("cosJ", cosJ), ("sinJ", sinJ), ("d_llegada", K.d_llegada),
             ("d_exito", K.d_exito), ("pasos_max", K.pasos_max), ("contacto_max", K.contacto_max)]
    return "".join(f"{k}={fmt(v)}\n" for k, v in filas)


def generar_dorados(nb, cfg, pesos, bt_eval, semilla_eval, n_min):
    """Igual que la sección 14 de la notebook, pero con los valores en float32 exactos y los paragolpes."""
    r, env = nb["evaluar"](cfg, bt_eval, nb["pol_actor"](pesos, "cpu"), semilla_eval, grabar=True)
    tz, eps, n = env.traza, [], 0
    for i in [t * 100 + j for j in range(100) for t in range(6)]:
        if n >= n_min:
            break
        T = int(r["pasos"][i])
        ep = {"mapa": i, "resultado": nb["NOMBRES_RES"][int(r["resultado"][i])],
              "obj": tuple(float(x) for x in env.obj_med[i].numpy()), "pasos": []}
        for t in range(T + 1):
            p = tz[t]
            obs = p["obs"][i].numpy().astype(np.float32)
            mask = p["mask"][i].numpy()
            logits = nb["actor_logits_numpy"](pesos, obs).astype(np.float32)
            ep["pasos"].append({
                "accion_in": int(p["a"][i]), "sonar": float(p["s"][i][0]),
                "pose": tuple(float(x) for x in p["cam"][i].numpy()) if bool(p["rec"][i]) else None,
                "bl": bool(obs[29] > 0), "br": bool(obs[30] > 0),
                "pose_est": tuple(float(x) for x in p["est"][i].numpy()), "edad_pose": int(p["edad_pose"][i]),
                "mem_dist": tuple(float(x) for x in p["m_dist"][i].numpy()), "mem_edad": tuple(int(x) for x in p["m_edad"][i]),
                "obs": tuple(float(x) for x in obs), "mask": int(sum(1 << b for b in range(5) if mask[b])),
                "logits": tuple(float(x) for x in logits), "accion": int(np.where(mask, logits, -np.inf).argmax())})
            if t < T:
                assert int(tz[t + 1]["a"][i]) == ep["pasos"][-1]["accion"], "la acción dorada no es la ejecutada"
        n += T + 1
        eps.append(ep)
    return eps, n


def comparar_con_publicados(eps, ruta):
    pub = json.loads(Path(ruta).read_text(encoding="utf-8"))
    assert len(pub["episodios"]) == len(eps), "otra cantidad de episodios que los publicados"
    peor = 0.0
    for a, b in zip(eps, pub["episodios"]):
        assert a["mapa"] == b["mapa"] and len(a["pasos"]) == len(b["pasos"])
        for x, y in zip(a["pasos"], b["pasos"]):
            assert x["accion_in"] == y["entrada"]["accion"] and x["mask"] == y["salida"]["mask"] and x["accion"] == y["salida"]["accion"]
            assert (x["pose"] is None) == (y["entrada"]["pose"] is None)
            for k1, k2 in (("obs", "obs"), ("mem_dist", "mem_dist"), ("pose_est", "pose_est")):
                peor = max(peor, float(np.abs(np.array(x[k1]) - np.array(y["salida"][k2])).max()))
            peor = max(peor, float(np.abs(np.array(x["logits"]) - np.array(y["salida"]["logits"])).max()))
    assert peor < 1e-5, f"difieren de los publicados en {peor}"
    return peor


def reproducir(paq, eps):
    """Corre cada paso dorado por el contrato en numpy y la red del paquete. Devuelve las diferencias máximas."""
    p = C.Params(paq.params_texto)
    dif = {"pose_est": 0.0, "mem_dist": 0.0, "obs": 0.0, "logits": 0.0}
    for k, ep in enumerate(eps):
        e = C.Estado()
        for t, x in enumerate(ep["pasos"]):
            if t == 0:
                assert x["accion_in"] == -1
                C.iniciar(p, e, x["sonar"], x["pose"], ep["obj"])
            else:
                C.paso(p, e, x["accion_in"], x["sonar"], x["pose"], x["bl"], x["br"])
            obs, bits, _, _ = C.observar(p, e)
            logits = paq.logits(obs)
            donde = f"episodio {k} (mapa {ep.get('mapa', '?')}), paso {t}"
            assert e.edad_pose == x["edad_pose"], f"{donde}: edad de la pose {e.edad_pose} != {x['edad_pose']}"
            assert list(e.m_edad) == list(x["mem_edad"]), f"{donde}: edades de la memoria distintas"
            assert bits == x["mask"], f"{donde}: máscara {bits:05b} != {x['mask']:05b}"
            assert C.elegir(logits, bits) == x["accion"], f"{donde}: acción distinta"
            for nombre, v in (("pose_est", e.est), ("mem_dist", e.m_dist), ("obs", obs), ("logits", logits)):
                dif[nombre] = max(dif[nombre], float(np.abs(np.asarray(v, np.float64) - np.asarray(x[nombre], np.float64)).max()))
    assert dif["logits"] <= TOL_LOGITS, dif
    assert max(dif["pose_est"], dif["mem_dist"], dif["obs"]) <= TOL_VALORES, dif
    return dif


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corrida", default="FULL_c9d1c8d2")
    ap.add_argument("--agente", default="E3/H1")
    ap.add_argument("--semilla", type=int, default=0)
    ap.add_argument("--salida", default=str(AQUI / "paquetes"))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    run_dir = RAIZ / "runs" / a.corrida
    nb = cargar_notebook(run_dir)
    CFG = nb["CFG"]
    cfg = nb["cfg_agente"](a.agente)
    exp, ag = a.agente.split("/")
    actor = run_dir / exp / ag / f"s{a.semilla}" / "actor.npz"
    pesos = {k: v.astype(np.float32) for k, v in np.load(actor).items()}
    bt_eval = nb["banco_a_tensores"](dict(np.load(run_dir / "mapas_evaluacion.npz")), "cpu")

    eps, n = generar_dorados(nb, cfg, pesos, bt_eval, CFG.evaluacion.semilla_evaluacion, CFG.evaluacion.vectores_dorados)
    print(f"Vectores dorados: {len(eps)} episodios, {n} pasos")
    publicados = run_dir / "export" / "golden_vectors.json"
    pub = json.loads(publicados.read_text(encoding="utf-8"))
    if pub["agente"] == a.agente and pub["semilla"] == a.semilla:
        print(f"  coinciden con los publicados por la notebook (diferencia máxima {comparar_con_publicados(eps, publicados):.1e})")

    capas = [(36, 64, "tanh"), (64, 64, "tanh"), (64, 5, "lineal")]
    lista_pesos = [(pesos["W1"], pesos["b1"]), (pesos["W2"], pesos["b2"]), (pesos["W3"], pesos["b3"])]
    for (n_in, n_out, _), (W, b) in zip(capas, lista_pesos):
        assert W.shape == (n_out, n_in) and b.shape == (n_out,)
    params = texto_params(nb, cfg)
    identidad = {"corrida": a.corrida, "agente": a.agente, "semilla": a.semilla, "nivel": cfg.hardware.nivel,
                 "config_hash": nb["hash_json"](nb["descongelar"](CFG)), "config_version": CFG.version,
                 "actor_sha256": hashlib.sha256(actor.read_bytes()).hexdigest(),
                 "params_hash": hashlib.sha256(params.encode()).hexdigest(), "pasos_dorados": n}
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    nombre = f"{a.corrida}_{exp}_{ag}_s{a.semilla}"
    ruta = salida / f"{nombre}.pol"
    sha = P.escribir(ruta, "mlp", capas, lista_pesos, params, eps, identidad)

    paq = P.Paquete(ruta)
    assert paq.sha256 == sha
    dif = reproducir(paq, paq.dorados())
    print("  el contrato en numpy y la red del paquete reproducen los {} pasos: ".format(n) +
          ", ".join(f"{k} {v:.1e}" for k, v in dif.items()))
    info = dict(identidad, paquete=ruta.name, id=paq.id, sha256=paq.sha256, bytes=len(paq.bytes), motor=paq.motor,
                capas=[f"{i}->{o} {P.ACT_NOMBRE[x]}" for i, o, x in paq.capas], contrato=paq.contrato, formato=paq.formato,
                diferencias_numpy=dif)
    (salida / f"{nombre}.json").write_text(json.dumps(info, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Paquete: {ruta}  id {paq.id}  ({len(paq.bytes) / 1024:.0f} KB)  params_hash {paq.params_hash[:8]}")


if __name__ == "__main__":
    main()
