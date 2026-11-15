"""Convierte entrenamiento_auditable.py (formato percent de jupytext) en .ipynb y, si se pide, lo ejecuta.

Hace lo mismo que `jupytext --to ipynb` seguido de `papermill`, sin depender de esos dos paquetes: solo
necesita nbformat y nbclient (para ejecutar). Los parámetros se inyectan igual que con papermill: una
celda con la etiqueta "injected-parameters" después de la celda etiquetada "parameters".

El kernel usa el mismo Python que ejecuta esta herramienta: tiene que ser uno con SB3 instalado.

    python tools/ejecutar_notebook.py                         # solo regenera el .ipynb
    python tools/ejecutar_notebook.py --ejecutar              # SMOKE
    python tools/ejecutar_notebook.py --ejecutar -p MODO=FULL --procesos 3
    python tools/ejecutar_notebook.py --ejecutar -p MODO=INFORME -p RUN_ID=FULL_xxxxxxxx

Con --procesos N (N > 1) el entrenamiento se reparte en N procesos que corren a la vez, cada uno con su
parte fija de las corridas (la i, i+N, i+2N...) y 1/N de los hilos de CPU. Cada corrida da lo mismo que
en serie: tiene su propia semilla y no comparte estado con las demás. Esos procesos solo entrenan: no
corren las pruebas ni evalúan. Cuando terminan todos, la notebook completa corre una vez sobre la misma
corrida; encuentra todo entrenado (LISTO.json) y hace las pruebas, la evaluación, las figuras y la
exportación. Las notebooks de los procesos quedan en runs/<id>/trabajadores/.

La copia ejecutada queda en runs/<id>/notebook_ejecutada.ipynb (y .html si está nbconvert).
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import nbformat

RAIZ = Path(__file__).resolve().parent.parent
FUENTE = RAIZ / "entrenamiento_auditable.py"
DESTINO = RAIZ / "entrenamiento_auditable.ipynb"
RUNS = RAIZ / "runs"
MARCA = RUNS / ".ultima_corrida"


def a_notebook(texto):
    lineas = texto.split("\n")
    if lineas[0].strip() == "# ---":                      # encabezado YAML de jupytext
        fin = next(i for i in range(1, len(lineas)) if lineas[i].strip() == "# ---")
        lineas = lineas[fin + 1:]
    celdas, actual = [], None
    for linea in lineas:
        m = re.match(r"^# %%(.*)$", linea)
        if m:
            if actual:
                celdas.append(actual)
            resto = m.group(1).strip()
            actual = {"md": resto.startswith("[markdown]"), "tags": re.findall(r'"([^"]+)"', resto) if "tags=" in resto else [], "src": []}
        elif actual is not None:
            actual["src"].append(linea)
    if actual:
        celdas.append(actual)
    nb = nbformat.v4.new_notebook()
    nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
    nb.metadata["jupytext"] = {"formats": "ipynb,py:percent"}
    for c in celdas:
        src = c["src"]
        while src and not src[-1].strip():
            src = src[:-1]
        while src and not src[0].strip():
            src = src[1:]
        if c["md"]:
            celda = nbformat.v4.new_markdown_cell("\n".join(re.sub(r"^# ?", "", s) for s in src))
        else:
            celda = nbformat.v4.new_code_cell("\n".join(src))
        if c["tags"]:
            celda.metadata["tags"] = c["tags"]
        celda.pop("id", None)
        celda["id"] = f"celda-{len(nb.cells):03d}"         # ids estables: el .ipynb no cambia si no cambia el .py
        nb.cells.append(celda)
    return nb


def inyectar(nb, parametros):
    if not parametros:
        return
    i = next(i for i, c in enumerate(nb.cells) if "parameters" in c.metadata.get("tags", []))
    src = "# Parameters\n" + "\n".join(f"{k} = {v!r}" for k, v in parametros.items())
    celda = nbformat.v4.new_code_cell(src)
    celda.metadata["tags"] = ["injected-parameters"]
    celda["id"] = "parametros-inyectados"
    nb.cells.insert(i + 1, celda)


def ejecutar(nb, timeout):
    """Ejecuta la notebook en su lugar. Devuelve el error de la celda que falló, o None."""
    from nbclient import NotebookClient
    from nbclient.exceptions import CellExecutionError
    try:
        NotebookClient(nb, timeout=timeout if timeout > 0 else None, kernel_name="python3",
                       resources={"metadata": {"path": str(RAIZ)}}).execute()
    except CellExecutionError as e:
        return e
    return None


def html(nb, salida):
    try:
        from nbconvert import HTMLExporter
        cuerpo, _ = HTMLExporter().from_notebook_node(nb)
        salida.with_suffix(".html").write_text(cuerpo, encoding="utf-8")
        print(f"HTML: {salida.with_suffix('.html')}")
    except ImportError:
        print("nbconvert no está instalado en este entorno: no se generó el HTML.")


def trabajador(nb, parametros, parte, hilos, timeout):
    """Un proceso de entrenamiento en paralelo: la notebook hasta la celda de entrenamiento, con SOLO_ENTRENAR."""
    fin = next(i for i, c in enumerate(nb.cells) if "entrenamiento" in c.metadata.get("tags", []))
    nb.cells = nb.cells[:fin + 1]
    inyectar(nb, {**parametros, "SOLO_ENTRENAR": True, "PARTE": parte, "HILOS": hilos})
    t0 = time.time()
    error = ejecutar(nb, timeout)
    i = parte.split("/")[0]
    nbformat.write(nb, RUNS / f"_trabajador_{i}.ipynb")
    if error is not None:
        print(f"Proceso {parte}: FALLO después de {time.time() - t0:.0f} s\n{str(error)[-4000:]}")
        sys.exit(1)
    print(f"Proceso {parte}: terminó en {time.time() - t0:.0f} s")


def en_paralelo(parametros_cli, n, timeout):
    """Lanza n procesos de entrenamiento y espera a que terminen todos. Devuelve el identificador de la corrida."""
    hilos = max(1, (os.cpu_count() or n) // n)
    MARCA.unlink(missing_ok=True)
    procesos = []
    for i in range(n):
        log = open(RUNS / f"_trabajador_{i}.log", "w", encoding="utf-8")
        cmd = [sys.executable, str(Path(__file__).resolve()), "--trabajador", f"{i}/{n}", "--hilos", str(hilos),
               "--timeout", str(timeout)] + sum((["-p", p] for p in parametros_cli), [])
        procesos.append((subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONIOENCODING": "utf-8"}), log))
    print(f"{n} procesos de entrenamiento, {hilos} hilos de CPU cada uno. Registros: runs/_trabajador_<i>.log")
    t0 = time.time()
    codigos = [p.wait() for p, _ in procesos]
    for _, log in procesos:
        log.close()
    print(f"Entrenamiento en paralelo: {time.time() - t0:.0f} s")
    if any(codigos) or not MARCA.exists():
        for i, c in enumerate(codigos):
            if c:
                print(f"--- proceso {i}/{n} falló (código {c}):\n" + (RUNS / f"_trabajador_{i}.log").read_text(encoding="utf-8")[-3000:])
        sys.exit(1)
    run_id = MARCA.read_text(encoding="utf-8").strip()
    destino = RUNS / run_id / "trabajadores"
    destino.mkdir(exist_ok=True)
    for i in range(n):
        for ext in ("ipynb", "log"):
            origen = RUNS / f"_trabajador_{i}.{ext}"
            if origen.exists():
                shutil.move(origen, destino / f"trabajador_{i}.{ext}")
    return run_id


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ejecutar", action="store_true")
    ap.add_argument("-p", "--param", action="append", default=[], metavar="NOMBRE=VALOR")
    ap.add_argument("--procesos", type=int, default=1, help="procesos de entrenamiento en paralelo (FULL o SMOKE)")
    ap.add_argument("--timeout", type=int, default=-1, help="segundos por celda (-1: sin límite)")
    ap.add_argument("--trabajador", help=argparse.SUPPRESS)
    ap.add_argument("--hilos", type=int, default=0, help=argparse.SUPPRESS)
    args = ap.parse_args()

    nb = a_notebook(FUENTE.read_text(encoding="utf-8"))
    if not args.trabajador:
        nbformat.write(nb, DESTINO)
        print(f"{DESTINO.name}: {len(nb.cells)} celdas")
    if not args.ejecutar and not args.trabajador:
        return

    os.environ.pop("MPLBACKEND", None)                   # si queda, el kernel no muestra las figuras en la notebook
    parametros = dict(p.split("=", 1) for p in args.param)
    modo = parametros.get("MODO", "SMOKE")
    if modo != "INFORME":
        import importlib.util
        faltan = [m for m in ("gymnasium", "stable_baselines3", "sb3_contrib") if importlib.util.find_spec(m) is None]
        if faltan:
            sys.exit(f"Faltan {', '.join(faltan)} en {sys.executable}.\n"
                     "El kernel usa este mismo Python: corré la herramienta con el del entorno que tiene SB3, por ejemplo\n"
                     "  C:/Users/Pablo/IA-repos/ar1-main/venv/Scripts/python tools/ejecutar_notebook.py --ejecutar ...")
    RUNS.mkdir(exist_ok=True)
    if args.trabajador:
        trabajador(nb, parametros, args.trabajador, args.hilos, args.timeout)
        return

    t0 = time.time()
    if args.procesos > 1 and modo != "INFORME":
        en_paralelo(args.param, args.procesos, args.timeout)
        print("Pasada final: pruebas, evaluación, figuras y exportación sobre las corridas ya entrenadas")
    inyectar(nb, parametros)
    temporal = RUNS / "_en_ejecucion.ipynb"
    MARCA.unlink(missing_ok=True)
    error = ejecutar(nb, args.timeout)
    nbformat.write(nb, temporal)
    if error is not None or not MARCA.exists():
        print(f"FALLO después de {time.time() - t0:.0f} s. Copia parcial: {temporal}")
        print(str(error)[-4000:])
        sys.exit(1)
    salida = RUNS / MARCA.read_text(encoding="utf-8").strip() / ("notebook_informe.ipynb" if modo == "INFORME" else "notebook_ejecutada.ipynb")
    shutil.move(temporal, salida)
    print(f"Ejecutada en {time.time() - t0:.0f} s: {salida}")
    html(nb, salida)


if __name__ == "__main__":
    main()
