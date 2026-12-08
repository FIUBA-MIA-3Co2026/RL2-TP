"""pc/protocolo.py contra firmware/robot/include/protocolo.h: mismos campos, mismo orden, mismos tamaños y mismos
valores en las enumeraciones. Lee el .h, así que un cambio de un solo lado hace fallar la prueba.

    python pc/tests/test_protocolo.py          (también corre con pytest)
"""
import re
import struct
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
import protocolo as P  # noqa: E402

H = (AQUI.parents[1] / "firmware" / "robot" / "include" / "protocolo.h").read_text(encoding="utf-8")
CODIGOS = {"char": "s", "uint8_t": "B", "int8_t": "b", "uint16_t": "H", "int16_t": "h", "uint32_t": "I",
           "int32_t": "i", "float": "f"}
STRUCT_A_TIPO = {"Anuncio": "ANUNCIO", "Hola": "HOLA", "PedidoPose": "PEDIDO_POSE", "Pose": "POSE",
                 "PedidoDecision": "PEDIDO_DECISION", "Decision": "DECISION", "Latido": "LATIDO", "Comando": "COMANDO",
                 "Respuesta": "RESPUESTA", "Estado": "ESTADO", "CabeceraEp": "CABECERA_EP", "FinEp": "FIN_EP",
                 "Telemetria": "TELEMETRIA"}


def _sin_comentarios(t):
    return re.sub(r"//[^\n]*", "", t)


def _constantes():
    c = {}
    for nombre, valor in re.findall(r"constexpr\s+\w+\s+(\w+)\s*=\s*(\d+)", H):
        c[nombre] = int(valor)
    for grupo in re.findall(r"constexpr int ([^;]+);", H):
        for nombre, valor in re.findall(r"(\w+)\s*=\s*(\d+)", grupo):
            c[nombre] = int(valor)
    return c


def _structs():
    const = _constantes()
    salida = {}
    for nombre, cuerpo in re.findall(r"struct (\w+) \{(.*?)\};", _sin_comentarios(H), re.S):
        campos = []
        for tipo, nombres in re.findall(r"(\w+)\s+([^;]+);", cuerpo):
            for n in nombres.split(","):
                n = n.strip()
                m = re.fullmatch(r"(\w+)(?:\[(\w+)\])?", n)
                base, cant = m.group(1), m.group(2)
                k = 1 if cant is None else (int(cant) if cant.isdigit() else const[cant])
                campos.append((tipo, base, k))
        salida[nombre] = campos
    return salida


def _expandir(fmt):
    """'2s3xB2f' -> ['B', 'B', 'x', 'x', 'x', 'B', 'f', 'f']: un código por valor; un texto o un arreglo de bytes
    ('16s') cuenta como 16 'B', igual que char[16] o uint8_t[16] en el .h."""
    r = []
    for cant, cod in re.findall(r"(\d*)([a-zA-Z?])", fmt.lstrip("<")):
        r.extend(["B" if cod == "s" else cod] * (int(cant) if cant else 1))
    return r


def test_tamanos_y_campos():
    structs = _structs()
    assert structs["Cabecera"] == [("char", "marca", 2), ("uint8_t", "version", 1), ("uint8_t", "tipo", 1),
                                   ("uint32_t", "seq", 1)]
    assert set(STRUCT_A_TIPO) <= set(structs), set(STRUCT_A_TIPO) - set(structs)
    for s, tipo in STRUCT_A_TIPO.items():
        campos = structs[s]
        assert campos[0] == ("Cabecera", "c", 1), s
        fmt, nombres = [], []
        for ctipo, n, k in campos[1:]:
            cod = CODIGOS[ctipo]
            if n == "relleno":
                fmt.extend(["x"] * (k * struct.calcsize(cod)))
                continue
            nombres.append(n)
            fmt.extend(["B" if cod == "s" else cod] * k)
        t = P.Tipo[tipo]
        f_py, n_py = P.MENSAJES[t]
        assert _expandir(f_py) == fmt, f"{s}: el formato de protocolo.py no coincide con el .h"
        assert list(n_py) == nombres, f"{s}: campos {list(n_py)} != {nombres}"
        # y el tamaño que fija el static_assert del .h
        m = re.search(rf"static_assert\(sizeof\({s}\) == (\d+),", H)
        if m:
            assert P.TAMANOS[t] == int(m.group(1)), f"{s}: {P.TAMANOS[t]} != {m.group(1)}"


def test_enumeraciones():
    texto = _sin_comentarios(H)
    for enum_c, enum_py, prefijo in (("Tipo", P.Tipo, ""), ("EstadoRobot", P.EstadoRobot, "E_"),
                                     ("Modo", P.Modo, "M_"), ("Cmd", P.Cmd, "CMD_"), ("Motivo", P.Motivo, "MOT_")):
        cuerpo = re.search(rf"enum {enum_c} : uint8_t \{{(.*?)\}};", texto, re.S).group(1)
        valores = {n[len(prefijo):]: int(v, 0) for n, v in re.findall(r"(\w+)\s*=\s*(0x[0-9A-Fa-f]+|\d+)", cuerpo)}
        assert valores == {m.name: int(m) for m in enum_py}, f"enum {enum_c}"
    c = _constantes()
    assert (c["PUERTO_ROBOT"], c["PUERTO_PC"], c["VERSION"]) == (P.PUERTO_ROBOT, P.PUERTO_PC, P.VERSION)
    assert (c["OBS_N"], c["ACC_N"], c["SECT"]) == (P.OBS_N, P.ACC_N, P.SECT)


def test_ida_y_vuelta():
    obs = [i / 7 for i in range(36)]
    m = P.armar(P.Tipo.PEDIDO_DECISION, 99, episodio=3, paso=4, obs=obs, mascara=0b10101)
    tipo, seq, c = P.leer(m)
    assert (tipo, seq, c["episodio"], c["paso"], c["mascara"]) == (P.Tipo.PEDIDO_DECISION, 99, 3, 4, 0b10101)
    assert max(abs(a - b) for a, b in zip(c["obs"], obs)) < 1e-6
    m = P.armar("CABECERA_EP", 1, episodio=8, config="a=1\nb=2\n", largo_config=8)
    _, _, c = P.leer(m[:P.TAMANOS[P.Tipo.CABECERA_EP] - 1300 + 8])  # recortada, como la manda el robot
    assert c["config"] == "a=1\nb=2\n" and c["episodio"] == 8
    assert P.leer(b"XX" + m[2:]) is None


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for nombre, f in list(globals().items()):
        if nombre.startswith("test_"):
            f()
            print(f"ok  {nombre}")
