"""El recálculo del registrador y el árbitro, con telemetría armada a partir de los vectores dorados: es lo que
mandaría un robot cuyo contrato coincide con el de la PC. Prueba también que una diferencia se detecta.

    python pc/tests/test_registrador.py          (también corre con pytest)
"""
import sys
import tempfile
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import contrato as C  # noqa: E402
from arbitro import arbitrar  # noqa: E402
from paquete import Paquete  # noqa: E402
from protocolo import Modo, Motivo  # noqa: E402
from registrador import Registrador  # noqa: E402

PAQ = AQUI.parent / "paquetes" / "FULL_c9d1c8d2_E3_H1_s0.pol"


def telemetria_de(paq, ep_dorado, ep=7):
    """Registros de telemetría como los del robot (campos de proto::Telemetria), a partir de un episodio dorado."""
    p = C.Params(paq.params_texto)
    regs = []
    for t, x in enumerate(ep_dorado["pasos"]):
        bits_pg = (1 if x["bl"] else 0) | (2 if x["br"] else 0)
        regs.append({
            "episodio": ep, "paso": t, "modo": int(Modo.A_BORDO), "accion_previa": 255 if t == 0 else x["accion_in"],
            "mascara": x["mask"], "accion": x["accion"], "obs": x["obs"], "logits": x["logits"],
            "paragolpes": bits_pg << 2 if t % 2 else bits_pg,  # unas veces durante el movimiento, otras al medir
            "sonar_m": C.lectura_a_sonar(p, x["sonar"]), "pose_intentos": 1 if x["pose"] is not None else 0,
            "pose_rx": x["pose"] if x["pose"] is not None else (0.0, 0.0, 0.0), "pose_est": x["pose_est"],
            "edad_pose": x["edad_pose"], "mem_dist": x["mem_dist"], "mem_edad": x["mem_edad"],
            "obj_d": float((np.float32(x["obs"][0]) + 1) / 2 * p.diag),  # obs[0] = 2·d/diag − 1
        })
    return regs


def _registrador(paq, ep_dorado, regs):
    reg = Registrador(tempfile.mkdtemp())
    reg.empezar(7, ep_dorado["obj"], {"prueba": True})
    for r in regs:
        reg.telemetria(r)
    return reg


def test_recalculo_coincide():
    paq = Paquete(PAQ)
    eps = paq.dorados()
    con_paragolpes = [e for e in eps if any(x["bl"] or x["br"] for x in e["pasos"])]
    for e in (eps[0], con_paragolpes[0] if con_paragolpes else eps[1]):
        reg = _registrador(paq, e, telemetria_de(paq, e))
        rec = reg.recalcular(paq)
        assert rec["ok"], rec
        assert rec["pasos"] == len(e["pasos"])


def test_recalculo_detecta_diferencias():
    paq = Paquete(PAQ)
    e = paq.dorados()[0]
    regs = telemetria_de(paq, e)
    regs[3] = dict(regs[3], obs=tuple(np.array(regs[3]["obs"]) + np.float32(1e-3)))
    rec = _registrador(paq, e, regs).recalcular(paq)
    assert not rec["ok"] and rec["dif"]["obs"] > 5e-4
    regs = telemetria_de(paq, e)
    del regs[2]  # un paso perdido
    rec = _registrador(paq, e, regs).recalcular(paq)
    assert not rec["ok"] and any("falta el paso 2" in x for x in rec["errores"])


def test_arbitro():
    ds = C.Params(Paquete(PAQ).params_texto).ds
    fin = {"motivo": int(Motivo.LLEGADA), "pasos": 2, "d_est": 0.10}
    pasos = [{"paso": 0, "accion_previa": 255, "pose_intentos": 1, "pose_rx": (0.5, 0.5, 0.0)},
             {"paso": 1, "accion_previa": C.AV, "pose_intentos": 1, "pose_rx": (0.5 + float(ds[C.AV]), 0.5, 0.0)},
             {"paso": 2, "accion_previa": C.GI, "pose_intentos": 1, "pose_rx": (0.58, 0.5, 0.5)}]
    assert arbitrar(pasos, fin, (0.60, 0.5, 0.5), (0.70, 0.5), ds)["resultado"] == "exito"
    assert arbitrar(pasos, fin, (0.40, 0.5, 0.5), (0.70, 0.5), ds)["resultado"] == "falsa_llegada"
    # un avance que la cámara mide en menos del 30 % del nominal: choque contra algo que no tocó el paragolpes
    pasos[1] = dict(pasos[1], pose_rx=(0.5 + 0.2 * float(ds[C.AV]), 0.5, 0.0))
    r = arbitrar(pasos, fin, (0.60, 0.5, 0.5), (0.70, 0.5), ds)
    assert r["resultado"] == "colision" and r["avances_cortos"][0]["paso"] == 1
    assert arbitrar(pasos[:1], {"motivo": int(Motivo.CONTACTO), "pasos": 0, "d_est": float("nan")}, None, None,
                    ds)["resultado"] == "colision"
    assert arbitrar(pasos[:1], {"motivo": int(Motivo.SIN_POSE), "pasos": 0, "d_est": 1.0}, None, None,
                    ds)["resultado"] == "anulado"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for nombre, f in list(globals().items()):
        if nombre.startswith("test_"):
            f()
            print(f"ok  {nombre}")
