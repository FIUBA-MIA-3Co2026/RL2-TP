"""Registro de cada ensayo (plan, 13.8 y 12.5) y recálculo de cada paso en Python.

Por episodio, en pc/ensayos/<fecha>/<hora>_ep<id>/ (ignorado por git):
    meta.json        paquete, política, modo, objetivo, robot, configuración del robot (de la cabecera)
    pasos.jsonl      un registro de telemetría por paso, tal cual llegó
    poses.jsonl      cada pose contestada: pedido, cuadro, si se vio el marcador y cuánto tardó
    decisiones.jsonl en REMOTO, cada decisión contestada y cuánto tardó la red en la PC
    resultado.json   el árbitro y la comparación del recálculo con lo que calculó el robot

Recálculo: con los datos crudos de la telemetría (sonar, pose recibida, paragolpes y acción previa) se corre el
contrato en numpy (pc/contrato.py) y se compara con la pose estimada, la memoria, la observación, la máscara,
los logits y la acción del robot. Si falta algún paso (UDP perdido), se completa con GET /log.
"""
import datetime
import json
import threading
import time
from pathlib import Path

import numpy as np

import contrato as C
from protocolo import Modo

AQUI = Path(__file__).resolve().parent
CARPETA = AQUI / "ensayos"
TOL_VALORES, TOL_LOGITS = 2e-5, 1e-4


def _limpiar(v):
    """NaN e infinito no son JSON válido: van como null."""
    if isinstance(v, dict):
        return {k: _limpiar(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_limpiar(x) for x in v]
    if isinstance(v, (float, np.floating)):
        return float(v) if np.isfinite(v) else None
    if isinstance(v, np.integer):
        return int(v)
    return v


def _json(v):
    if isinstance(v, (np.floating, np.integer)):
        return v.item()
    if isinstance(v, (tuple, np.ndarray)):
        return list(v)
    raise TypeError(type(v))


class Registrador:
    def __init__(self, base=CARPETA):
        self.base = Path(base)
        self.lock = threading.Lock()
        self.ep = None
        self.carpeta = None
        self.pasos = {}
        self.cabecera = None
        self.fin = None
        self.objetivo = None
        self.meta = {}

    def empezar(self, ep, objetivo, meta):
        ahora = datetime.datetime.now()
        with self.lock:
            self.ep, self.objetivo, self.pasos, self.cabecera, self.fin = ep, tuple(objetivo), {}, None, None
            self.carpeta = self.base / ahora.strftime("%Y-%m-%d") / f"{ahora.strftime('%H%M%S')}_ep{ep}"
            self.carpeta.mkdir(parents=True, exist_ok=True)
            self.meta = dict(meta, episodio=ep, objetivo=list(objetivo), inicio=ahora.isoformat(timespec="seconds"))
            self._escribir_meta()
        return self.carpeta

    def _escribir_meta(self):
        (self.carpeta / "meta.json").write_text(json.dumps(_limpiar(self.meta), indent=1, ensure_ascii=False, default=_json),
                                                encoding="utf-8")

    def _agregar(self, nombre, registro):
        with open(self.carpeta / nombre, "a", encoding="utf-8") as f:
            f.write(json.dumps(_limpiar(registro), ensure_ascii=False, default=_json) + "\n")

    # --- lo que llega del robot ---
    def telemetria(self, c):
        with self.lock:
            if self.carpeta is None or c["episodio"] != self.ep:
                return False
            if c["paso"] not in self.pasos:
                self.pasos[c["paso"]] = c
                self._agregar("pasos.jsonl", dict(c, t_pc=time.time()))
            return True

    def poner_cabecera(self, c):
        with self.lock:
            if self.carpeta is None or c["episodio"] != self.ep:
                return
            self.cabecera = c
            self.meta["robot_cabecera"] = {k: c[k] for k in ("version_fw", "paquete_id", "params_hash", "modo",
                                                             "contacto_termina", "pasos_max")}
            self.meta["config_robot"] = c["config"]
            self._escribir_meta()

    def pose(self, registro):
        with self.lock:
            if self.carpeta is not None:
                self._agregar("poses.jsonl", dict(registro, t_pc=time.time()))

    def decision(self, registro):
        """Una decisión contestada en REMOTO, con el tiempo de la red en la PC (decisiones.jsonl)."""
        with self.lock:
            if self.carpeta is not None and registro["episodio"] == self.ep:
                self._agregar("decisiones.jsonl", dict(registro, t_pc=time.time()))

    def poner_fin(self, c):
        with self.lock:
            if self.carpeta is not None and c["episodio"] == self.ep:
                self.fin = c

    # --- al terminar ---
    def completar(self, http):
        """Trae de GET /log los pasos que no llegaron por UDP. Devuelve cuántos agregó."""
        if self.fin is None:
            return 0
        faltan = set(range(self.fin["pasos"] + 1)) - set(self.pasos)
        if not faltan:
            return 0
        n = 0
        for c in http.log():
            if c["episodio"] == self.ep and c["paso"] in faltan and c["modo"] in (Modo.A_BORDO, Modo.REMOTO, Modo.FIJA):
                if self.telemetria(c):
                    n += 1
        return n

    def en_orden(self):
        return [self.pasos[k] for k in sorted(self.pasos)]

    def recalcular(self, paquete, politica=None):
        """Corre el contrato en numpy con los datos crudos y compara. paquete: el del robot (sus parámetros y,
        en A_BORDO, su red). politica: la de la PC en REMOTO (para comparar los logits)."""
        p = C.Params(paquete.params_texto)
        e = C.Estado()
        pasos = self.en_orden()
        dif = {"pose_est": 0.0, "mem_dist": 0.0, "obs": 0.0, "logits": 0.0, "d": 0.0}
        errores = []
        for t, x in enumerate(pasos):
            if x["paso"] != t:
                errores.append(f"falta el paso {t}: el recálculo se corta ahí")
                break
            pg = x["paragolpes"]
            bl, br = bool((pg | pg >> 2) & 1), bool((pg | pg >> 2) & 2)
            pose = x["pose_rx"] if x["pose_intentos"] else None
            if t == 0:
                if pose is None:
                    errores.append("el paso 0 no tiene pose")
                    break
                C.iniciar(p, e, x["sonar_m"], pose, self.objetivo)
            else:
                C.paso(p, e, x["accion_previa"], x["sonar_m"], pose, bl, br)
            obs, bits, d, _ = C.observar(p, e)
            for nombre, a, b in (("pose_est", e.est, x["pose_est"]), ("mem_dist", e.m_dist, x["mem_dist"]),
                                 ("obs", obs, x["obs"]), ("d", [d], [x["obj_d"]])):
                dif[nombre] = max(dif[nombre], float(np.abs(np.asarray(a, np.float64) - np.asarray(b, np.float64)).max()))
            if bits != x["mascara"]:
                errores.append(f"paso {t}: máscara {bits:05b} en la PC, {x['mascara']:05b} en el robot")
            if list(e.m_edad) != list(x["mem_edad"]) or min(e.edad_pose, 255) != x["edad_pose"]:
                errores.append(f"paso {t}: edades distintas")
            if x["accion"] != 255:
                ref = None
                if x["modo"] == Modo.A_BORDO:
                    ref = paquete.logits(obs)
                elif x["modo"] == Modo.REMOTO and politica is not None:
                    ref = politica.logits(obs, bits)
                if ref is not None:
                    dif["logits"] = max(dif["logits"], float(np.abs(np.asarray(ref, np.float64) - np.asarray(x["logits"])).max()))
                if C.elegir(np.asarray(x["logits"], np.float32), x["mascara"]) != x["accion"]:
                    errores.append(f"paso {t}: la acción no sale de los logits y la máscara del robot")
        if not pasos:
            errores.append("no llegó ningún paso")
        ok = (not errores and max(dif["pose_est"], dif["mem_dist"], dif["obs"], dif["d"]) <= TOL_VALORES
              and dif["logits"] <= TOL_LOGITS)
        return {"ok": ok, "pasos": len(pasos), "dif": dif, "errores": errores[:20]}

    def cerrar(self, resultado):
        with self.lock:
            if self.carpeta is None:
                return
            (self.carpeta / "resultado.json").write_text(json.dumps(_limpiar(resultado), indent=1,
                                                                    ensure_ascii=False, default=_json), encoding="utf-8")
            self.carpeta = None
