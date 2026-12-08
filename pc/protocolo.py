"""Mensajes UDP entre la PC y el robot (plan, sección 13.6). Replica `firmware/robot/include/protocolo.h`.

Todo en little endian y sin relleno. `pc/tests/test_protocolo.py` lee el .h y comprueba que cada formato de acá
tenga los mismos campos, en el mismo orden y con el mismo tamaño.

    datos = armar("LATIDO", seq, t_pc_ms=123)
    tipo, seq, campos = leer(datos)        # campos: dict con los nombres del .h
"""
import hashlib
import struct
from enum import IntEnum

PUERTO_ROBOT, PUERTO_PC, VERSION = 4210, 4211, 1
OBS_N, ACC_N, SECT = 36, 5, 12


class Tipo(IntEnum):
    ANUNCIO = 0x01
    HOLA = 0x02
    PEDIDO_POSE = 0x03
    POSE = 0x04
    PEDIDO_DECISION = 0x05
    DECISION = 0x06
    TELEMETRIA = 0x07
    CABECERA_EP = 0x08
    FIN_EP = 0x09
    LATIDO = 0x0A
    RESPUESTA = 0x0B
    ESTADO = 0x0C
    COMANDO = 0x0E


class EstadoRobot(IntEnum):
    ARRANQUE = 0
    REPOSO = 1
    MANUAL = 2
    SYSID = 3
    EPISODIO = 4
    PAUSA = 5
    ACTUALIZANDO = 6
    FALLA = 7


class Modo(IntEnum):
    NINGUNO = 0
    A_BORDO = 1
    REMOTO = 2
    FIJA = 3
    MANUAL = 4
    SYSID = 5


class Cmd(IntEnum):
    PARAR = 1
    INICIAR = 2
    REANUDAR = 3
    PRIMITIVA = 4
    BORRAR_FALLA = 5
    MEDIR = 6


class Motivo(IntEnum):
    NINGUNO = 0
    LLEGADA = 1
    CONTACTO = 2
    TIEMPO = 3
    PARADA = 4
    SIN_POSE_INICIAL = 5
    SIN_POSE = 6
    SIN_LATIDO = 7
    SIN_PC = 8
    SONAR = 9
    PACK_BAJO = 10
    FAILSAFE = 11
    PARAGOLPE_CORTE = 12
    SIN_POLITICA = 13
    ERROR = 14


ACCIONES = ("AV", "AL", "GI", "GD", "RE")
SONAR_ESTADOS = ("ok", "sin eco", "sin respuesta", "eco trabado")

# Bits de `flags` en ANUNCIO y ESTADO
F_AUTOPRUEBA_OK, F_REINICIO_EN_MOVIMIENTO, F_REINICIO_POR_TENSION, F_PC_ASIGNADA, F_OTA_A_PRUEBA, F_PAQUETE_H1 = (
    1, 2, 4, 8, 16, 32)

CABECERA = ("<2sBBI", ("marca", "version", "tipo", "seq"))

# (formato sin la cabecera, nombres de campos; un arreglo de floats o de bytes es un solo campo)
MENSAJES = {
    Tipo.ANUNCIO: ("16s40s12s12sBBHII",
                   ("nombre", "version_fw", "paquete_id", "params_hash", "estado", "flags", "v_pack_mv", "uptime_ms",
                    "ip")),
    Tipo.HOLA: ("16s", ("ficha",)),
    Tipo.PEDIDO_POSE: ("IIB3x", ("episodio", "paso", "intento")),
    Tipo.POSE: ("IIIBB2x5f", ("episodio", "paso", "cuadro", "detectado", "hay_objetivo", "x", "y", "psi", "obj_x",
                              "obj_y")),
    Tipo.PEDIDO_DECISION: (f"II{OBS_N}fB3x", ("episodio", "paso", "obs", "mascara")),
    Tipo.DECISION: (f"II{ACC_N}f", ("episodio", "paso", "logits")),
    Tipo.LATIDO: ("I", ("t_pc_ms",)),
    Tipo.COMANDO: ("BBBBIHHff", ("cmd", "modo", "accion", "contacto_termina", "episodio", "pasos_max", "ms",
                                 "giro_deg", "pwm")),
    Tipo.RESPUESTA: ("IB63s", ("seq_cmd", "codigo", "texto")),
    Tipo.ESTADO: ("BBBBHbBIH2xII", ("estado", "modo", "motivo", "paragolpes", "v_pack_mv", "rssi", "flags", "episodio",
                                    "paso", "uptime_ms", "ult_latido_ms")),
    Tipo.CABECERA_EP: ("IBBH40s12s68sH1300s", ("episodio", "modo", "contacto_termina", "pasos_max", "version_fw",
                                               "paquete_id", "params_hash", "largo_config", "config")),
    Tipo.FIN_EP: ("IHBxf", ("episodio", "pasos", "motivo", "d_est")),
    Tipo.TELEMETRIA: (
        f"IIIBBBB{OBS_N}f{ACC_N}fhhHBBi3HfBBBB3fI3fffHHHHIHBB{SECT}f{SECT}B",
        ("episodio", "paso", "t_ms", "modo", "accion_previa", "mascara", "accion", "obs", "logits", "pwm_izq",
         "pwm_der", "dur_ms", "corte", "paragolpes", "giro_pedido_mdeg", "eco_us", "sonar_m", "sonar_estado",
         "pose_intentos", "edad_pose", "re_seguidos", "pose_rx", "cuadro", "pose_est", "obj_d", "obj_theta",
         "t_mover_ms", "t_frenar_ms", "t_medir_ms", "t_pose_ms", "t_inferencia_us", "v_bat_mv", "politica", "fin",
         "mem_dist", "mem_edad")),
}

# Cuántos valores ocupa cada campo que es un arreglo
_ARREGLOS = {"obs": OBS_N, "logits": ACC_N, "eco_us": 3, "pose_rx": 3, "pose_est": 3, "mem_dist": SECT,
             "mem_edad": SECT}

STRUCTS = {t: struct.Struct(CABECERA[0] + f) for t, (f, _) in MENSAJES.items()}
TAMANOS = {t: s.size for t, s in STRUCTS.items()}
CAB = struct.Struct(CABECERA[0])


def _texto(b):
    return b.split(b"\0", 1)[0].decode("utf-8", errors="replace")


def armar(tipo, seq, **campos):
    """Mensaje completo (cabecera incluida). Los campos que faltan van en cero."""
    tipo = Tipo(tipo) if not isinstance(tipo, str) else Tipo[tipo]
    _, nombres = MENSAJES[tipo]
    valores = []
    for n in nombres:
        v = campos.pop(n, None)
        k = _ARREGLOS.get(n)
        if k:
            v = list(v) if v is not None else [0] * k
            if len(v) != k:
                raise ValueError(f"{n}: hacen falta {k} valores")
            valores.extend(v)
        else:
            if v is None:
                v = b"" if _es_texto(n) else 0
            if isinstance(v, str):
                v = v.encode()
            valores.append(v)
    if campos:
        raise ValueError(f"campos desconocidos para {tipo.name}: {sorted(campos)}")
    return STRUCTS[tipo].pack(b"RL", VERSION, int(tipo), seq & 0xFFFFFFFF, *valores)


def _es_texto(nombre):
    return nombre in ("nombre", "version_fw", "paquete_id", "params_hash", "ficha", "texto", "config")


def leer(datos):
    """(tipo, seq, campos) o None si no es un mensaje válido. Los textos se devuelven como str y los arreglos
    como tuplas. CABECERA_EP puede llegar recortada (solo largo_config bytes de config)."""
    if len(datos) < CAB.size:
        return None
    marca, version, tipo, seq = CAB.unpack_from(datos)
    if marca != b"RL" or version != VERSION:
        return None
    try:
        tipo = Tipo(tipo)
    except ValueError:
        return None
    s = STRUCTS[tipo]
    if tipo == Tipo.CABECERA_EP and len(datos) < s.size:
        datos = bytes(datos) + b"\0" * (s.size - len(datos))
    if len(datos) < s.size:
        return None
    v = list(s.unpack_from(datos)[4:])
    campos, i = {}, 0
    for n in MENSAJES[tipo][1]:
        k = _ARREGLOS.get(n)
        if k:
            campos[n] = tuple(v[i:i + k])
            i += k
        else:
            x = v[i]
            i += 1
            if isinstance(x, bytes) and n != "ficha":
                x = _texto(x)
            campos[n] = x
    if tipo == Tipo.CABECERA_EP:
        campos["config"] = campos["config"][:campos["largo_config"]]
    return tipo, seq, campos


def ficha_hola(clave_ota):
    """Lo que el robot espera en HOLA: los primeros 16 bytes de SHA-256("rl2-hola:" + OTA_PASSWORD)."""
    return hashlib.sha256(("rl2-hola:" + clave_ota).encode()).digest()[:16]


def nombre_flags(f):
    nombres = [("autoprueba ok", F_AUTOPRUEBA_OK), ("reinicio con motores en marcha", F_REINICIO_EN_MOVIMIENTO),
               ("reinicio por baja tension", F_REINICIO_POR_TENSION), ("PC asignada", F_PC_ASIGNADA),
               ("firmware a prueba", F_OTA_A_PRUEBA), ("paquete H1", F_PAQUETE_H1)]
    return [n for n, b in nombres if f & b]
