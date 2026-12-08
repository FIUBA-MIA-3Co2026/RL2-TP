"""Genera include/version_gen.h con `git describe --always --dirty` y la fecha de compilación (plan, 13.4)."""
import datetime
import subprocess
from pathlib import Path

try:
    Import("env")  # noqa: F821
    PROYECTO = Path(env["PROJECT_DIR"])  # noqa: F821
except NameError:
    PROYECTO = Path(__file__).resolve().parent.parent


def main():
    try:
        v = subprocess.run(["git", "describe", "--always", "--dirty"], cwd=PROYECTO, capture_output=True,
                           text=True, timeout=10).stdout.strip() or "sin-git"
    except Exception:
        v = "sin-git"
    fecha = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    texto = ("// Generado por scripts/version.py. No editar.\n#pragma once\n"
             f'#define FW_VERSION "{v[:39]}"\n#define FW_FECHA "{fecha}"\n')
    destino = PROYECTO / "include" / "version_gen.h"
    destino.write_text(texto, encoding="utf-8")
    print(f"version.py: firmware {v} ({fecha})")


main()
