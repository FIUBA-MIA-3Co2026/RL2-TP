"""Paquete de política `.pol` (plan, sección 13.5): lectura y escritura.

Formato (little endian):

    "RLPOL\\0\\0\\0"  u16 formato  u16 contrato  u32 n_secciones
    n_secciones x [ etiqueta de 4 letras, u32 largo, contenido, relleno hasta múltiplo de 4 ]
    SHA-256 de todo lo anterior (32 bytes)

Secciones:
    MOTR  motor ("mlp"), entradas, salidas y capas (n_in, n_out, activación de cada una)
    PARA  parámetros del contrato, texto clave=valor (es lo que hashea params_hash)
    PESO  por capa: W (n_out x n_in, por filas) y b (n_out), float32
    DORA  vectores dorados: entradas crudas de cada paso y lo que tiene que salir
    IDEN  identidad en JSON: corrida, agente, semilla, hash del config, SHA-256 de actor.npz

`firmware/robot/src/sistema/paquete.cpp` lee exactamente este formato.
"""
import hashlib
import json
import struct

import numpy as np

MARCA = b"RLPOL\0\0\0"
FORMATO = 1
ACT = {"lineal": 0, "tanh": 1, "relu": 2}
ACT_NOMBRE = {v: k for k, v in ACT.items()}

# Un paso dorado: entrada (20 bytes) + salida (240 bytes)
PASO = struct.Struct("<bBH f 3f  3f BBBB 12f 12B 36f 5f")
assert PASO.size == 260


def _seccion(tag, datos):
    datos = bytes(datos)
    return tag + struct.pack("<I", len(datos)) + datos + b"\0" * (-len(datos) % 4)


def escribir(ruta, motor, capas, pesos, params_texto, dorados, identidad):
    """capas: [(n_in, n_out, 'tanh'|'lineal'|'relu')]. pesos: [(W, b)] float32.
    dorados: lista de episodios {"obj": (x, y), "pasos": [dict]}; ver empaquetar_paso."""
    motr = motor.encode().ljust(8, b"\0") + struct.pack("<HHHH", capas[0][0], capas[-1][1], len(capas), 0)
    for n_in, n_out, act in capas:
        motr += struct.pack("<HHB3x", n_in, n_out, ACT[act])
    peso = b"".join(np.ascontiguousarray(W, "<f4").tobytes() + np.ascontiguousarray(b, "<f4").tobytes() for W, b in pesos)
    n_pasos = sum(len(ep["pasos"]) for ep in dorados)
    dora = struct.pack("<II", len(dorados), n_pasos)
    for ep in dorados:
        dora += struct.pack("<2fI", *ep["obj"], len(ep["pasos"]))
        dora += b"".join(empaquetar_paso(x) for x in ep["pasos"])
    secciones = [(b"MOTR", motr), (b"PARA", params_texto.encode()), (b"PESO", peso), (b"DORA", dora),
                 (b"IDEN", json.dumps(identidad, ensure_ascii=False, sort_keys=True).encode())]
    cuerpo = MARCA + struct.pack("<HHI", FORMATO, 1, len(secciones)) + b"".join(_seccion(t, d) for t, d in secciones)
    total = cuerpo + hashlib.sha256(cuerpo).digest()
    with open(ruta, "wb") as f:
        f.write(total)
    return hashlib.sha256(total).hexdigest()


def empaquetar_paso(x):
    flags = (1 if x["pose"] is not None else 0) | (2 if x["bl"] else 0) | (4 if x["br"] else 0)
    pose = x["pose"] if x["pose"] is not None else (0.0, 0.0, 0.0)
    return PASO.pack(x["accion_in"], flags, 0, x["sonar"], *pose, *x["pose_est"], x["edad_pose"], x["mask"], x["accion"], 0,
                     *x["mem_dist"], *x["mem_edad"], *x["obs"], *x["logits"])


class Paquete:
    def __init__(self, ruta_o_bytes):
        datos = ruta_o_bytes if isinstance(ruta_o_bytes, (bytes, bytearray)) else open(ruta_o_bytes, "rb").read()
        self.bytes = bytes(datos)
        self.sha256 = hashlib.sha256(self.bytes).hexdigest()
        self.id = self.sha256[:8]
        cuerpo, cierre = datos[:-32], datos[-32:]
        if hashlib.sha256(cuerpo).digest() != cierre:
            raise ValueError("el SHA-256 del paquete no coincide")
        if cuerpo[:8] != MARCA:
            raise ValueError("no es un paquete RLPOL")
        self.formato, self.contrato, n = struct.unpack_from("<HHI", cuerpo, 8)
        if self.formato != FORMATO:
            raise ValueError(f"formato {self.formato} desconocido")
        off, self.secciones = 16, {}
        for _ in range(n):
            tag, largo = cuerpo[off:off + 4].decode(), struct.unpack_from("<I", cuerpo, off + 4)[0]
            self.secciones[tag] = cuerpo[off + 8: off + 8 + largo]
            off += 8 + largo + (-largo % 4)
        m = self.secciones["MOTR"]
        self.motor = m[:8].rstrip(b"\0").decode()
        self.n_entrada, self.n_salida, n_capas, _ = struct.unpack_from("<HHHH", m, 8)
        self.capas = [struct.unpack_from("<HHB", m, 16 + 8 * i) for i in range(n_capas)]
        self.params_texto = self.secciones["PARA"].decode()
        self.params_hash = hashlib.sha256(self.secciones["PARA"]).hexdigest()
        self.identidad = json.loads(self.secciones["IDEN"].decode())
        p, off = self.secciones["PESO"], 0
        self.pesos = []
        for n_in, n_out, act in self.capas:
            W = np.frombuffer(p, "<f4", n_in * n_out, off).reshape(n_out, n_in)
            off += 4 * n_in * n_out
            b = np.frombuffer(p, "<f4", n_out, off)
            off += 4 * n_out
            self.pesos.append((W, b, ACT_NOMBRE[act]))

    def logits(self, obs):
        """La misma cuenta que el motor mlp del firmware, en float32."""
        x = np.asarray(obs, np.float32)
        for W, b, act in self.pesos:
            x = (W @ x + b).astype(np.float32)
            if act == "tanh":
                x = np.tanh(x)
            elif act == "relu":
                x = np.maximum(x, np.float32(0))
        return x

    def dorados(self):
        d = self.secciones["DORA"]
        n_ep, n_pasos = struct.unpack_from("<II", d, 0)
        off, eps = 8, []
        for _ in range(n_ep):
            ox, oy, n = struct.unpack_from("<2fI", d, off)
            off += 12
            pasos = []
            for _ in range(n):
                v = PASO.unpack_from(d, off)
                off += PASO.size
                acc_in, flags = v[0], v[1]
                pasos.append({"accion_in": acc_in, "sonar": v[3], "pose": v[4:7] if flags & 1 else None,
                              "bl": bool(flags & 2), "br": bool(flags & 4), "pose_est": v[7:10], "edad_pose": v[10],
                              "mask": v[11], "accion": v[12], "mem_dist": v[14:26], "mem_edad": v[26:38],
                              "obs": v[38:74], "logits": v[74:79]})
            eps.append({"obj": (ox, oy), "pasos": pasos})
        assert sum(len(e["pasos"]) for e in eps) == n_pasos
        return eps
