"""Genera include/secretos.h a partir del .env de la raíz del repo (plan, sección 13.3).

Corre antes de compilar (extra_scripts = pre:). Nunca imprime los valores: solo los nombres de las claves.
Si falta alguna, detiene la compilación y dice cuál. El archivo generado está ignorado por git.
"""
import hashlib
import os
from pathlib import Path

try:
    Import("env")  # noqa: F821  (lo define PlatformIO)
    PROYECTO = Path(env["PROJECT_DIR"])  # noqa: F821
except NameError:  # corrido a mano
    PROYECTO = Path(__file__).resolve().parent.parent

CLAVES = ("WIFI_SSID", "WIFI_PASSWORD", "OTA_PASSWORD")


def leer_env(ruta):
    valores = {}
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        k, v = linea.split("=", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        valores[k.strip()] = v
    return valores


def c_literal(s):
    return '"' + "".join(c if c.isalnum() or c in " -_.,:;!#$%&()*+/<=>?@[]^{|}~" else f"\\x{ord(c):02x}\"\"" for c in s) + '"'


def main():
    ruta_env = PROYECTO.parent.parent / ".env"
    if not ruta_env.exists():
        raise SystemExit(f"secretos.py: no encuentro {ruta_env}. Tiene que tener {', '.join(CLAVES)}.")
    v = leer_env(ruta_env)
    faltan = [k for k in CLAVES if not v.get(k)]
    if faltan:
        raise SystemExit(f"secretos.py: faltan en .env: {', '.join(faltan)}")
    ficha = hashlib.sha256(("rl2-hola:" + v["OTA_PASSWORD"]).encode()).digest()[:16]
    texto = ("// Generado por scripts/secretos.py a partir del .env. NO SUBIR A GIT (está en .gitignore).\n"
             "#pragma once\n" +
             "".join(f"#define {k} {c_literal(v[k])}\n" for k in CLAVES) +
             "static const unsigned char FICHA_HOLA[16] = {" + ", ".join(f"0x{b:02x}" for b in ficha) + "};\n")
    destino = PROYECTO / "include" / "secretos.h"
    if not destino.exists() or destino.read_text(encoding="utf-8") != texto:
        destino.write_text(texto, encoding="utf-8")
    print(f"secretos.py: include/secretos.h con {', '.join(CLAVES)} (valores no mostrados)")


main()
