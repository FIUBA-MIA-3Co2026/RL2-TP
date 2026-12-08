"""Árbitro de los ensayos reales (plan, 12.5). Decide el resultado de un episodio con la cámara cenital.

- Éxito: el robot declara la llegada y la cámara mide d_exito o menos entre el eje del robot y el objetivo
  (0,15 m: `episodio.d_exito_m` del config de entrenamiento. La sección 12.5 del plan decía 0,12; el 8/12 se
  decidió usar el mismo valor que la política).
- Colisión: el paragolpes terminó el episodio (H1, contacto = choque), o hubo un avance en el que la cámara
  midió menos del 30 % del paso nominal. Los roces que no frenan al robot los anota quien opera.
- Tiempo agotado: 150 pasos.
- Lo que no es ninguna de esas (parada, sin pose, sin latido, pack bajo, sonar, ...) queda «anulado», con su
  motivo: se anota y se repite (sin descartes, 12.5).
"""
import numpy as np

from contrato import AL, AV, NOMBRES_ACC
from protocolo import Motivo

D_EXITO = 0.15
FRAC_CHOQUE = 0.30


def avances_cortos(pasos, ds, frac=FRAC_CHOQUE):
    """Pasos t en los que la acción previa fue un avance y la cámara midió menos de frac × el paso nominal.
    Solo cuenta cuando hay pose de la cámara en t − 1 y en t."""
    cortos = []
    for prev, x in zip(pasos, pasos[1:]):
        a = x["accion_previa"]
        if a not in (AV, AL) or not prev["pose_intentos"] or not x["pose_intentos"]:
            continue
        p0, p1 = np.array(prev["pose_rx"]), np.array(x["pose_rx"])
        avance = float((p1[:2] - p0[:2]) @ np.array([np.cos(p0[2]), np.sin(p0[2])]))
        if avance < frac * float(ds[a]):
            cortos.append({"paso": x["paso"], "accion": NOMBRES_ACC[a], "avance_m": avance,
                           "nominal_m": float(ds[a])})
    return cortos


def arbitrar(pasos, fin, pose_final, objetivo, ds, d_exito=D_EXITO, frac=FRAC_CHOQUE):
    """pasos: registros de telemetría del episodio en orden; fin: el FIN_EP; pose_final: (x, y, psi) de la
    cámara después del fin, o None; objetivo: (x, y); ds: avance nominal de cada acción (del paquete)."""
    motivo = Motivo(fin["motivo"]) if fin else None
    r = {"motivo_robot": motivo.name if motivo else "sin FIN_EP", "pasos": fin["pasos"] if fin else len(pasos),
         "d_robot": fin["d_est"] if fin and np.isfinite(fin["d_est"]) else None, "d_camara": None,
         "avances_cortos": avances_cortos(pasos, ds, frac),
         "d_exito": d_exito}
    if pose_final is not None and objetivo is not None:
        r["d_camara"] = float(np.hypot(pose_final[0] - objetivo[0], pose_final[1] - objetivo[1]))
    if motivo == Motivo.CONTACTO:
        r["resultado"], r["detalle"] = "colision", "paragolpes"
    elif r["avances_cortos"]:
        c = r["avances_cortos"][0]
        r["resultado"] = "colision"
        r["detalle"] = (f"avance corto en el paso {c['paso']}: {c['avance_m'] * 100:.1f} cm de "
                        f"{c['nominal_m'] * 100:.0f} ({c['accion']})")
    elif motivo == Motivo.LLEGADA:
        if r["d_camara"] is None:
            r["resultado"], r["detalle"] = "anulado", "llegada sin pose final de la cámara"
        elif r["d_camara"] <= d_exito:
            r["resultado"], r["detalle"] = "exito", f"la cámara mide {r['d_camara'] * 100:.1f} cm"
        else:
            r["resultado"] = "falsa_llegada"
            r["detalle"] = f"el robot declaró la llegada pero la cámara mide {r['d_camara'] * 100:.1f} cm"
    elif motivo == Motivo.TIEMPO:
        r["resultado"], r["detalle"] = "tiempo", "150 pasos" if not fin else f"{fin['pasos']} pasos"
    else:
        r["resultado"], r["detalle"] = "anulado", r["motivo_robot"]
    return r
