"""Árbitro de los ensayos reales (plan, 12.5). Decide el resultado de un episodio con la cámara cenital.

- Éxito: el robot declara la llegada y la cámara mide d_exito o menos entre el eje del robot y el objetivo
  (0,15 m: `episodio.d_exito_m` del config de entrenamiento. La sección 12.5 del plan decía 0,12; el 8/12 se
  decidió usar el mismo valor que la política).
- Colisión: el paragolpes terminó el episodio, o el robot quedó atascado (la PC lo paró: más de contacto_max pasos
  seguidos con paragolpes o con un paso bloqueado). Un paso está bloqueado si la cámara midió menos del 30 % del avance
  nominal o del giro pedido. Con contacto_termina = 1 (el primer contacto termina), un solo paso bloqueado ya es
  colisión. Con 0 (la regla del entrenamiento de H1) los contactos sueltos no terminan: se registran y separan el
  éxito del éxito limpio. Los roces que no frenan al robot ni lo bloquean los anota quien opera.
- Tiempo agotado: 150 pasos.
- Lo que no es ninguna de esas (parada, sin pose, sin latido, pack bajo, sonar, ...) queda «anulado», con su
  motivo: se anota y se repite (sin descartes, 12.5).
"""
import numpy as np

from contrato import AL, AV, GD, GI, NOMBRES_ACC
from protocolo import Motivo

D_EXITO = 0.15
FRAC_CHOQUE = 0.30
GIRO_MIN_DEG = 5.0  # giros pedidos más chicos no se controlan: el ruido del rumbo de la cámara es de ~1°


def bloqueo(prev, x, ds, frac=FRAC_CHOQUE):
    """None, o el detalle si la acción previa al paso x casi no movió al robot según la cámara: un avance de menos de
    frac × el nominal, o un giro de menos de frac × el pedido (8/12/2026: el robot quedó trabado de costado contra una
    caja, sin paragolpes, y pidió el mismo giro 28 pasos). Solo cuenta con pose de la cámara en los dos pasos."""
    a = x["accion_previa"]
    if prev is None or not prev.get("pose_intentos") or not x.get("pose_intentos"):
        return None
    p0, p1 = np.array(prev["pose_rx"]), np.array(x["pose_rx"])
    if a in (AV, AL):
        avance = float((p1[:2] - p0[:2]) @ np.array([np.cos(p0[2]), np.sin(p0[2])]))
        if avance < frac * float(ds[a]):
            return {"paso": x["paso"], "accion": NOMBRES_ACC[a], "tipo": "avance corto", "avance_m": avance,
                    "nominal_m": float(ds[a])}
    elif a in (GI, GD):
        pedido = x.get("giro_pedido_mdeg", 0) / 1000.0
        if abs(pedido) >= GIRO_MIN_DEG:
            giro = float(np.degrees(np.arctan2(np.sin(p1[2] - p0[2]), np.cos(p1[2] - p0[2]))))
            if giro * np.sign(pedido) < frac * abs(pedido):
                return {"paso": x["paso"], "accion": NOMBRES_ACC[a], "tipo": "giro bloqueado", "giro_deg": giro,
                        "pedido_deg": pedido}
    return None


def bloqueos(pasos, ds, frac=FRAC_CHOQUE):
    return [b for b in (bloqueo(prev, x, ds, frac) for prev, x in zip(pasos, pasos[1:])) if b]


def avances_cortos(pasos, ds, frac=FRAC_CHOQUE):
    """Pasos t en los que la acción previa fue un avance y la cámara midió menos de frac × el paso nominal."""
    return [b for b in bloqueos(pasos, ds, frac) if b["tipo"] == "avance corto"]


def texto_bloqueo(b):
    if b["tipo"] == "avance corto":
        return f"avance corto en el paso {b['paso']}: {b['avance_m'] * 100:.1f} cm de {b['nominal_m'] * 100:.0f} ({b['accion']})"
    return f"giro bloqueado en el paso {b['paso']}: {b['giro_deg']:+.0f}° de {b['pedido_deg']:+.0f}° ({b['accion']})"


def arbitrar(pasos, fin, pose_final, objetivo, ds, d_exito=D_EXITO, frac=FRAC_CHOQUE, contacto_termina=1,
             atascado=None, camara=True):
    """pasos: registros de telemetría del episodio en orden; fin: el FIN_EP; pose_final: (x, y, psi) de la
    cámara después del fin, o None; objetivo: (x, y); ds: avance nominal de cada acción (del paquete);
    contacto_termina: el del episodio; atascado: el paso en el que la PC paró al robot por atascado, o None;
    camara: False en el banco (--sin-camara, pose fija): la pose no cambia y no se controlan los bloqueos."""
    motivo = Motivo(fin["motivo"]) if fin else None
    bl = bloqueos(pasos, ds, frac) if camara else []
    con_paragolpes = [x["paso"] for x in pasos if x.get("paragolpes")]
    r = {"motivo_robot": motivo.name if motivo else "sin FIN_EP", "pasos": fin["pasos"] if fin else len(pasos),
         "d_robot": fin["d_est"] if fin and np.isfinite(fin["d_est"]) else None, "d_camara": None,
         "avances_cortos": [b for b in bl if b["tipo"] == "avance corto"], "bloqueos": bl,
         "pasos_con_paragolpes": con_paragolpes, "pasos_con_contacto": sorted(set(con_paragolpes) | {b["paso"] for b in bl}),
         "contacto_termina": contacto_termina, "atascado_en": atascado, "d_exito": d_exito}
    r["limpio"] = not r["pasos_con_contacto"]
    if pose_final is not None and objetivo is not None:
        r["d_camara"] = float(np.hypot(pose_final[0] - objetivo[0], pose_final[1] - objetivo[1]))
    if motivo == Motivo.CONTACTO:
        r["resultado"], r["detalle"] = "colision", "paragolpes"
    elif atascado is not None:
        r["resultado"] = "colision"
        r["detalle"] = f"atascado: la PC paró al robot en el paso {atascado} (contacto o paso bloqueado varios pasos seguidos)"
    elif bl and contacto_termina != 0:
        r["resultado"], r["detalle"] = "colision", texto_bloqueo(bl[0])
    elif motivo == Motivo.LLEGADA:
        if r["d_camara"] is None:
            r["resultado"], r["detalle"] = "anulado", "llegada sin pose final de la cámara"
        elif r["d_camara"] <= d_exito:
            r["resultado"] = "exito"
            r["detalle"] = f"la cámara mide {r['d_camara'] * 100:.1f} cm" + ("" if r["limpio"] else ", con contactos")
        else:
            r["resultado"] = "falsa_llegada"
            r["detalle"] = f"el robot declaró la llegada pero la cámara mide {r['d_camara'] * 100:.1f} cm"
    elif motivo == Motivo.TIEMPO:
        r["resultado"], r["detalle"] = "tiempo", "150 pasos" if not fin else f"{fin['pasos']} pasos"
    else:
        r["resultado"], r["detalle"] = "anulado", r["motivo_robot"]
    return r
