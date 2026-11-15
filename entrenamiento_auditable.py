# ---
# jupyter:
#   jupytext:
#     formats: ipynb,py:percent
#     text_representation:
#       extension: .py
#       format_name: percent
#   kernelspec:
#     display_name: Python 3
#     language: python
#     name: python3
# ---

# %% [markdown]
# # Entrenamiento auditable: robot diferencial con PPO y máscara de acciones
#
# Desafío Nº 1 de Aprendizaje por Refuerzo II (MIA, FIUBA). Esta notebook es el script de la consigna:
# define un entorno propio (simulador 2D en lote de un robot diferencial con un sonar fijo y una cámara
# cenital), entrena agentes con `MaskablePPO`, los compara y deja los registros de los que salen las
# figuras y tablas del informe. El diseño está en `plan_robot_navegacion.md` y el de esta notebook en
# `plan_notebook_entrenamiento.md`.
#
# ## 0. Portada
#
# **Modos** (parámetro `MODO` de la celda siguiente):
#
# | Modo | Qué hace | Dónde corre | Tiempo |
# | --- | --- | --- | --- |
# | `SMOKE` | Recorre todo con pocos pasos: 2 agentes, 1 semilla, niveles N0 a N2 | Colab o cualquier CPU | Minutos |
# | `FULL` | Produce los resultados: experimentos E0 a E4, 27 corridas | Máquina con GPU | Horas |
# | `INFORME` | Rehace figuras y tablas desde los CSV de una corrida ya publicada, sin entrenar | Cualquier CPU | Segundos |
#
# `SMOKE` usa el mismo código que `FULL`; solo cambian números de la configuración. Sus figuras llevan la
# leyenda "SMOKE: no son los resultados del informe".
#
# **Mapa de secciones:** 1 entorno · 2 configuración · 3 simulador · 4 pruebas del simulador · 5 entorno de
# RL · 6 pruebas del entorno · 7 mapas · 8 líneas de base · 9 entrenamiento · 10 curvas · 11 evaluación
# final · 12 ablaciones · 13 episodios de muestra · 14 exportación · 15 cierre.
#
# **Cómo auditarla.** (1) Leer esta copia ejecutada y comprobar los hashes de `MANIFEST.sha256`.
# (2) Repetir la evaluación: los pesos del actor están en `actor.npz` (solo números) y la sección 11 los
# evalúa sin cargar el checkpoint de SB3. (3) Reentrenar: correr `SMOKE`, o `FULL` con GPU.
#
# **Métricas y umbrales fijados antes de entrenar.**
#
# - Éxito: el robot declara la llegada a tiempo y la distancia verdadera es de 0,15 m o menos.
# - Convergencia: primer punto de validación con éxito de 80 % o más que se sostiene en el siguiente.
# - Un agente supera a otro si la diferencia de medias entre semillas es mayor que la suma de los desvíos.
# - Se reporta el último checkpoint de cada corrida y todas las semillas. No se descarta ninguna.
# - El banco de evaluación (600 mapas) no se usa para entrenar ni para elegir nada.
#
# **Límite de la reproducibilidad.** En CPU, con las mismas versiones, la evaluación da los mismos
# números. En GPU los resultados no son idénticos bit a bit entre máquinas ni siempre entre corridas,
# aunque se fijen las semillas: el criterio de reproducción de un reentrenamiento es estadístico (el
# éxito cae dentro del intervalo reportado y el orden entre agentes se mantiene).

# %% tags=["parameters"]
# Parámetros de la corrida. Son los únicos que se cambian desde afuera (papermill o tools/ejecutar_notebook.py).
MODO = "SMOKE"        # SMOKE | FULL | INFORME
EXPERIMENTOS = ""     # "" = los del modo. O una lista: "E1,E0"
SEMILLAS = ""         # "" = las del modo. O una lista: "0,1,2"
DEVICE = "auto"       # auto | cpu | cuda. "auto" elige con la medición de la sección 9
RUN_ID = ""           # "" = <MODO>_<hash de la configuración>. En INFORME: la corrida que se lee
# Entrenamiento en paralelo (los fija tools/ejecutar_notebook.py --procesos N; a mano no hace falta tocarlos).
SOLO_ENTRENAR = False  # True: el proceso solo entrena su parte de las corridas; no prueba, no evalúa, no dibuja
PARTE = ""            # "i/n": este proceso entrena las corridas i, i+n, i+2n... del plan (i empieza en 0)
HILOS = 0             # hilos de CPU de PyTorch; 0 = los que elija PyTorch

# %% [markdown]
# ## 1. Entorno
#
# En Colab instala versiones fijas de `sb3-contrib` y `stable-baselines3` y usa el PyTorch que Colab ya
# trae (por eso la versión de PyTorch puede no ser la de la corrida `FULL`; se imprime). Fuera de Colab
# no instala nada: solo comprueba.

# %%
import sys, subprocess, json, hashlib, math, time, random, csv, platform, datetime, copy, glob
from pathlib import Path
from types import SimpleNamespace

assert MODO in ("SMOKE", "FULL", "INFORME"), MODO
ENTRENA = MODO != "INFORME"
EN_COLAB = "google.colab" in sys.modules
VERSIONES_FIJAS = {"sb3-contrib": "2.9.0", "stable-baselines3": "2.9.0"}
REPO_URL = "https://github.com/FIUBA-MIA-3Co2026/RL2-TP.git"

if EN_COLAB and ENTRENA:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q"] +
                   [f"{p}=={v}" for p, v in VERSIONES_FIJAS.items()], check=True)

import numpy as np
import torch
if int(HILOS) > 0:
    torch.set_num_threads(int(HILOS))
import matplotlib
import matplotlib.pyplot as plt
from IPython.display import display, Markdown

if ENTRENA:
    import gymnasium
    import stable_baselines3, sb3_contrib
    from gymnasium import spaces
    from stable_baselines3.common.vec_env import VecEnv
    from stable_baselines3.common.callbacks import BaseCallback
    from sb3_contrib import MaskablePPO
    for paquete, mod in (("sb3-contrib", sb3_contrib), ("stable-baselines3", stable_baselines3)):
        if mod.__version__ != VERSIONES_FIJAS[paquete]:
            print(f"AVISO: {paquete} {mod.__version__}; la versión fijada es {VERSIONES_FIJAS[paquete]}")


def _git(*args):
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return ""


ENTORNO = {
    "fecha": datetime.datetime.now().isoformat(timespec="seconds"),
    "python": sys.version.split()[0], "ejecutable": sys.executable, "plataforma": platform.platform(),
    "numpy": np.__version__, "torch": torch.__version__, "matplotlib": matplotlib.__version__,
    "gymnasium": gymnasium.__version__ if ENTRENA else None,
    "stable_baselines3": stable_baselines3.__version__ if ENTRENA else None,
    "sb3_contrib": sb3_contrib.__version__ if ENTRENA else None,
    "cuda": torch.cuda.is_available(),
    "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
    "hilos_cpu": torch.get_num_threads(), "colab": EN_COLAB,
    "git_commit": _git("rev-parse", "HEAD"), "git_sucio": bool(_git("status", "--porcelain")),
}
for k, v in ENTORNO.items():
    print(f"{k:18s} {v}")
if ENTORNO["git_sucio"]:
    print("AVISO: hay cambios sin confirmar en git; el commit impreso no describe todo el código que corrió.")

# %% [markdown]
# ## 2. Configuración
#
# Un diccionario base (apéndice A del plan del robot) y los cambios de cada modo. Ningún número aparece
# suelto en otra celda. La configuración se congela (no se puede modificar) y se identifica por su hash.
# Cada agente de cada experimento es un juego de cambios con nombre sobre esa configuración.

# %%
AV, AL, GI, GD, RE = range(5)
NOMBRES_ACC = ("AV", "AL", "GI", "GD", "RE")
EXITO, CHOQUE, TIEMPO, FALSA = range(4)
NOMBRES_RES = ("exito", "choque", "tiempo", "falsa")

CONFIG_BASE = {
    "version": "v0-borrador",   # pasa a "v1" cuando se congela con una etiqueta de git (plan, sección 6)
    "hardware": {"nivel": "H0", "contacto_max_pasos": 5},
    "arena": {"ancho_m": 1.6, "alto_m": 1.2, "radio_barrido_m": 0.12, "sonar_al_eje_m": 0.08},
    "episodio": {"pasos_max": 150, "d_llegada_m": 0.12, "d_exito_m": 0.15, "desfase_inicial": True},
    "primitivas": {
        "AV": {"ds_m": 0.08, "tau": 1}, "AL": {"ds_m": 0.24, "tau": 2},
        "GI": {"ds_m": 0.0, "tau": 1}, "GD": {"ds_m": 0.0, "tau": 1}, "RE": {"ds_m": -0.06, "tau": 1}},
    "giro": {"grilla_deg": 30, "subpasos_colision": 4},
    "sonar": {"alcance_m": [0.03, 1.5], "semiangulo_deg": 15.0, "incidencia_max_deg": 35.0, "rayos": 7},
    "memoria": {"sectores": 12, "edad_max_pasos": 8},
    "objetivo": {"edad_max_pasos": 10},
    "mascara": {"variante": "avanzada", "d_freno_m": 0.15, "d_largo_m": 0.45, "margen_m": 0.03,
                "theta_alineado_deg": 15.0, "re_max": 2},
    "recompensa": {"w_p": 1.0, "ds_max_m": 0.24, "w_s": 0.1, "d_seg_m": 0.25, "c_t": 0.02,
                   "R_obj": 20.0, "R_col": 10.0, "R_contacto": 2.0},
    # Curriculum: millones de pasos en cada nivel y qué tipos de mapa lo forman.
    "curriculum": {"pasos_M": [0.5, 1.0, 2.0, 3.0, 3.5], "repaso": 0.2,
                   "tipos_por_nivel": [[0], [1], [2], [3], [4, 5]]},
    "ppo": {"n_envs": 1024, "n_steps": 64, "batch_size": 8192, "n_epochs": 4, "lr": 3e-4, "lr_lineal": True,
            "gamma": 0.99, "gae_lambda": 0.95, "clip_range": 0.2, "ent_coef": 0.005, "vf_coef": 0.5,
            "max_grad_norm": 0.5, "red": [64, 64], "pasos_totales": 10_000_000},
    # Aleatorización de dominio (plan del robot, 7.7). "escala" multiplica todos los rangos:
    # 0 = valores nominales sin ruido, 1 = los rangos de la tabla, 2 = rangos al doble.
    "aleatorizacion": {
        "escala": 1.0, "g_avance": 0.20, "g_giro": 0.20, "asimetria": 0.10, "ruido_mov": 0.10,
        "desvio_avance_deg": 3.0, "rueda_loca_deg": [0.0, 6.0], "bateria": [0.0, 0.15],
        "sonar_ruido_m": 0.01, "sonar_ruido_rel": 0.01, "sonar_perdidas": [0.02, 0.10],
        "semiangulo_deg": [10.0, 20.0], "incidencia_deg": [25.0, 45.0],
        "cam_ruido_m": [0.005, 0.015], "cam_ruido_deg": [1.0, 3.0], "cam_escala": 0.02,
        "desalineo_deg": 3.0, "sin_pose": [0.0, 0.05], "sonar_al_eje_m": 0.01, "radio_m": 0.01,
        "servo_deg": 3.0, "zona_muerta_deg": [0.0, 20.0]},
    # Mapas: coordenadas en milímetros enteros para que el hash sea el mismo en cualquier máquina.
    "mapas": {
        "semilla_entrenamiento": 1001, "semilla_validacion": 1002, "semilla_evaluacion": 1003,
        "lote_candidatos": 1024, "por_nivel_entrenamiento": 20000, "por_tipo_validacion": 20,
        "por_tipo_evaluacion": 100, "celda_mm": 20, "engrosado_mm": 130, "despeje_inicio_mm": 170,
        "despeje_objetivo_mm": 300, "dist_min_mm": 400, "n0_dist_mm": [400, 800], "obstaculo_mm": [100, 300],
        "obstaculos_por_tipo": [[0, 0], [0, 0], [1, 2], [3, 4], [5, 6], [5, 6]],
        "hueco_mm": [400, 550],
        "hash": {"entrenamiento": "", "validacion": "", "evaluacion": ""}},
    "evaluacion": {"semilla_validacion": 2001, "semilla_evaluacion": 2002, "validar_cada": 500_000,
                   "umbral_exito": 0.80, "mapas_muestra": [210, 330, 520], "vectores_dorados": 1000},
    "pruebas": {"heuristica_exito_min": 0.90, "estados_mascara": 100_000},
    "run": {"modo": "FULL", "semillas_E1": [0, 1, 2, 3, 4], "semillas_resto": [0, 1, 2],
            "experimentos": ["E1", "E0", "E3", "E4"], "agentes_E1": ["sin_mascara", "simple", "avanzada"],
            "media_movil": 5, "medir_n_envs": [256, 1024, 4096]},
    # Un color y un trazo por agente, iguales en todas las figuras (paleta apta para daltonismo).
    "estilo": {
        "sin_mascara": ["#1baf7a", ":", "Sin máscara"], "simple": ["#eb6834", "--", "Máscara simple"],
        "avanzada": ["#2a78d6", "-", "Máscara avanzada"], "hp_plan": ["#2a78d6", "-", "γ=0,99; entropía 0,005 (este plan)"],
        "hp_paper": ["#eda100", "-.", "γ=0,999; entropía 0,001 (paper)"], "H0": ["#2a78d6", "-", "H0: sonar fijo"],
        "H1": ["#e87ba4", "--", "H1: + paragolpes"], "HS": ["#008300", ":", "HS: + servo"],
        "con_aleat": ["#2a78d6", "-", "Con aleatorización"], "sin_aleat": ["#6250d6", "--", "Sin aleatorización"],
        "heuristica": ["#52514e", "--", "Heurística"], "aleatoria_avanzada": ["#52514e", ":", "Aleatoria + máscara avanzada"]},
}

CAMBIOS_MODO = {
    "FULL": {},
    "SMOKE": {
        "curriculum": {"pasos_M": [0.05, 0.10, 0.15], "tipos_por_nivel": [[0], [1], [2]]},
        "ppo": {"n_envs": 256, "batch_size": 2048, "pasos_totales": 300_000},
        "mapas": {"por_nivel_entrenamiento": 500},
        "evaluacion": {"validar_cada": 50_000},
        "run": {"modo": "SMOKE", "semillas_E1": [0], "semillas_resto": [0], "experimentos": ["E1"],
                "agentes_E1": ["sin_mascara", "avanzada"], "medir_n_envs": [256]}},
}

# Hashes esperados de los bancos de mapas (SHA-256). El de entrenamiento depende del modo.
# Si cambia el generador de mapas o algún parámetro de "mapas", la prueba de la sección 7 falla: hay que
# revisar el cambio y actualizar estos valores a propósito. Calculados el 15/11/2026; dan lo mismo en CPU y en GPU.
HASH_MAPAS = {
    "FULL": {"entrenamiento": "e27a8d9e13fe79325a748fc600e0441b9a437276f20643c71956bff8d306338d",
              "validacion": "cf9da85e75a260daa3fc00570e0de705ed9e5b8370c94346cca0a14fec805d5e",
              "evaluacion": "9e1c43c176dfd57c0e8a597d56e83c253c7cc9f60f91d5ae903476e3f32633a2"},
    "SMOKE": {"entrenamiento": "3e5f71f6f466efc121fdb3445016be139cee2388b349dc896dcd0f4e30c9e076",
              "validacion": "cf9da85e75a260daa3fc00570e0de705ed9e5b8370c94346cca0a14fec805d5e",
              "evaluacion": "9e1c43c176dfd57c0e8a597d56e83c253c7cc9f60f91d5ae903476e3f32633a2"},
}

# Agentes: cada uno es un juego de cambios sobre la configuración. Los tres de E1 se entrenan con la
# misma clase (MaskablePPO) y la misma recompensa; solo cambia la función de máscara.
AGENTES = {
    "E1/sin_mascara": {"mascara": {"variante": "ninguna"}},
    "E1/simple": {"mascara": {"variante": "simple"}},
    "E1/avanzada": {},
    "E0/hp_paper": {"ppo": {"gamma": 0.999, "ent_coef": 0.001}},
    "E3/H1": {"hardware": {"nivel": "H1"}},
    "E3/HS": {"hardware": {"nivel": "HS"}},
    "E4/sin_aleat": {"aleatorizacion": {"escala": 0.0}},
}
# Comparaciones que reutilizan las corridas de E1 con máscara avanzada (mismas semillas).
ALIAS = {"E0/hp_plan": "E1/avanzada", "E3/H0": "E1/avanzada", "E4/con_aleat": "E1/avanzada"}
GRUPOS = {"E1": ["sin_mascara", "simple", "avanzada"], "E0": ["hp_plan", "hp_paper"],
          "E3": ["H0", "H1", "HS"], "E4": ["con_aleat", "sin_aleat"]}


class Cfg(dict):
    """Diccionario inmutable con acceso por atributo."""
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k) from None

    def _no(self, *a, **k):
        raise TypeError("la configuración es inmutable")
    __setattr__ = __setitem__ = __delitem__ = __delattr__ = update = pop = clear = setdefault = _no


def congelar(d):
    return Cfg({k: congelar(v) if isinstance(v, dict) else (tuple(tuple(x) if isinstance(x, list) else x for x in v)
                                                          if isinstance(v, list) else v) for k, v in d.items()})


def fusionar(base, cambios):
    r = copy.deepcopy(dict(base))
    for k, v in cambios.items():
        r[k] = fusionar(r[k], v) if isinstance(v, dict) and isinstance(r.get(k), dict) else copy.deepcopy(v)
    return r


def descongelar(c):
    return json.loads(json.dumps(c))


def hash_json(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _lista(txt):
    return [x.strip() for x in str(txt).split(",") if x.strip()]


RAIZ = Path.cwd()
if MODO == "INFORME":
    # Lee la configuración de la corrida publicada. En Colab, si no está, clona el repositorio.
    if not RUN_ID:
        candidatas = sorted(glob.glob(str(RAIZ / "runs" / "FULL_*"))) or sorted(glob.glob(str(RAIZ / "runs" / "*")))
        if not candidatas and EN_COLAB:
            subprocess.run(["git", "clone", "-q", "--depth", "1", REPO_URL, "repo"], check=True)
            RAIZ = RAIZ / "repo"
            candidatas = sorted(glob.glob(str(RAIZ / "runs" / "FULL_*"))) or sorted(glob.glob(str(RAIZ / "runs" / "*")))
        assert candidatas, "INFORME necesita una corrida publicada en runs/"
        RUN_ID = Path(candidatas[-1]).name
    RUN_DIR = RAIZ / "runs" / RUN_ID
    CFG = congelar(json.loads((RUN_DIR / "config.json").read_text(encoding="utf-8")))
    CFG_HASH = hash_json(descongelar(CFG))
else:
    _cfg = fusionar(CONFIG_BASE, CAMBIOS_MODO[MODO])
    _cfg["mapas"]["hash"] = dict(HASH_MAPAS[MODO])
    if _lista(EXPERIMENTOS):
        _cfg["run"]["experimentos"] = _lista(EXPERIMENTOS)
    if _lista(SEMILLAS):
        _cfg["run"]["semillas_E1"] = _cfg["run"]["semillas_resto"] = [int(s) for s in _lista(SEMILLAS)]
    CFG = congelar(_cfg)
    CFG_HASH = hash_json(descongelar(CFG))
    RUN_ID = RUN_ID or f"{MODO}_{CFG_HASH[:8]}"
    RUN_DIR = RAIZ / "runs" / RUN_ID
    for sub in ("", "figuras", "tablas", "export"):
        (RUN_DIR / sub).mkdir(parents=True, exist_ok=True)
    (RUN_DIR / "config.json").write_text(json.dumps(descongelar(CFG), indent=1, ensure_ascii=False), encoding="utf-8")
    (RUN_DIR / "entorno.json").write_text(json.dumps(ENTORNO, indent=1, ensure_ascii=False), encoding="utf-8")
    (RUN_DIR / "pip_freeze.txt").write_text(
        subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True).stdout, encoding="utf-8")
(RUN_DIR / "figuras").mkdir(exist_ok=True)
(RAIZ / "runs" / ".ultima_corrida").write_text(RUN_ID, encoding="utf-8")   # la usa tools/ejecutar_notebook.py
(RUN_DIR / "tablas").mkdir(exist_ok=True)

ES_SMOKE = CFG.run.modo == "SMOKE"
LEYENDA_SMOKE = "SMOKE: no son los resultados del informe"
NUM = {}          # cada cifra que cita el informe; se escribe en numeros.json en la sección 15
if MODO == "INFORME" and (RUN_DIR / "numeros.json").exists():
    NUM = json.loads((RUN_DIR / "numeros.json").read_text(encoding="utf-8"))   # conserva las cifras de lo que INFORME no rehace (exportación)
PRUEBAS = []      # (sección, prueba, resultado, detalle)


def cfg_agente(nombre):
    """Configuración congelada de un agente: la base más sus cambios."""
    return congelar(fusionar(descongelar(CFG), AGENTES[ALIAS.get(nombre, nombre)]))


def corridas_del_plan():
    """Lista de (agente, semilla) a entrenar, en el orden E1, E0, E3, E4."""
    r = []
    for exp in CFG.run.experimentos:
        for ag in (CFG.run.agentes_E1 if exp == "E1" else GRUPOS[exp]):
            nombre = f"{exp}/{ag}"
            if nombre in ALIAS:
                continue
            for s in (CFG.run.semillas_E1 if exp == "E1" else CFG.run.semillas_resto):
                r.append((nombre, s))
    return r


def semillas_de(nombre):
    exp = ALIAS.get(nombre, nombre).split("/")[0]
    propias = CFG.run.semillas_E1 if exp == "E1" else CFG.run.semillas_resto
    pedidas = CFG.run.semillas_E1 if nombre.startswith("E1/") else CFG.run.semillas_resto
    return [s for s in pedidas if s in propias]


def dir_corrida(nombre, semilla):
    exp, ag = ALIAS.get(nombre, nombre).split("/")
    return RUN_DIR / exp / ag / f"s{semilla}"


def registrar_prueba(seccion, nombre, ok, detalle=""):
    """Anota la prueba. Si falla, la notebook se detiene."""
    PRUEBAS.append((seccion, nombre, bool(ok), detalle))
    print(("  OK    " if ok else "  FALLA ") + f"{nombre}" + (f" — {detalle}" if detalle else ""))
    assert ok, f"Prueba fallida: {nombre} {detalle}"


print(f"Modo: {MODO}   corrida: {RUN_ID}   hash de la configuración: {CFG_HASH}")
print(f"Carpeta: {RUN_DIR}")
filas = ["| Agente | Cambios sobre la configuración | Semillas |", "| --- | --- | --- |"]
for exp in CFG.run.experimentos:
    for ag in (CFG.run.agentes_E1 if exp == "E1" else GRUPOS[exp]):
        n = f"{exp}/{ag}"
        cambios = f"reutiliza `{ALIAS[n]}`" if n in ALIAS else (f"`{json.dumps(AGENTES[n])}`" if AGENTES[n] else "ninguno (configuración base)")
        filas.append(f"| `{n}` | {cambios} | {semillas_de(n)} |")
display(Markdown("\n".join(filas)))
print(f"Corridas a entrenar: {len(corridas_del_plan())}, de {CFG.ppo.pasos_totales:,} pasos cada una.")

# %% [markdown]
# ## 3. Simulador
#
# El simulador no modela el tiempo dentro de un paso. Modela el resultado: dónde quedó el robot después
# de la primitiva y qué midieron el sonar y la cámara con el robot quieto. Hay tres piezas:
#
# 1. **Mapas**: paredes, cajas y cilindros en milímetros enteros, validados con una búsqueda de camino.
# 2. **Simulador de referencia**: un solo robot, bucles simples y `math`. Sirve para leerlo y para
#    comparar.
# 3. **Simulador en lote**: lo mismo para N entornos a la vez, con tensores de PyTorch. Es el que entrena.
#
# ### 3.1 Constantes derivadas de la configuración

# %%
def derivar(cfg):
    """Constantes que usan el simulador, el estimador, la memoria y la máscara (las que van al firmware)."""
    K = SimpleNamespace()
    K.ds = tuple(cfg.primitivas[n]["ds_m"] for n in NOMBRES_ACC)
    K.tau = tuple(float(cfg.primitivas[n]["tau"]) for n in NOMBRES_ACC)
    K.grilla = math.radians(cfg.giro.grilla_deg)
    K.subpasos = cfg.giro.subpasos_colision
    K.ancho, K.alto = cfg.arena.ancho_m, cfg.arena.alto_m
    K.diag = math.hypot(K.ancho, K.alto)
    K.radio_barrido, K.sonar_al_eje = cfg.arena.radio_barrido_m, cfg.arena.sonar_al_eje_m
    K.alc_min, K.alc_max = cfg.sonar.alcance_m
    K.alcance = K.alc_max + K.sonar_al_eje           # "sin dato" en la memoria, referido al eje de giro
    K.rayos = cfg.sonar.rayos
    K.semiangulo = math.radians(cfg.sonar.semiangulo_deg)
    K.incidencia = math.radians(cfg.sonar.incidencia_max_deg)
    K.sectores, K.edad_max = cfg.memoria.sectores, cfg.memoria.edad_max_pasos
    K.edad_obj_max = cfg.objetivo.edad_max_pasos
    K.d_freno, K.d_largo, K.margen = cfg.mascara.d_freno_m, cfg.mascara.d_largo_m, cfg.mascara.margen_m
    K.theta_alineado, K.re_max = math.radians(cfg.mascara.theta_alineado_deg), cfg.mascara.re_max
    K.pasos_max, K.d_llegada, K.d_exito = cfg.episodio.pasos_max, cfg.episodio.d_llegada_m, cfg.episodio.d_exito_m
    K.contacto_max = cfg.hardware.contacto_max_pasos
    return K


def envolver(a):
    return math.atan2(math.sin(a), math.cos(a))


# %% [markdown]
# ### 3.2 Mapas
#
# Cada mapa tiene 4 paredes, hasta 6 obstáculos (cajas giradas o cilindros de 10 a 30 cm), la pose
# inicial y el objetivo. Seis tipos: 0 arena vacía con el objetivo cerca; 1 arena vacía; 2 con 1 o 2
# obstáculos; 3 con 3 o 4; 4 con 5 o 6; 5 con una pared con hueco entre el robot y el objetivo más 4 o 5
# obstáculos. Los niveles N0 a N3 del curriculum son los tipos 0 a 3; N4 mezcla los tipos 4 y 5. Las 6
# dificultades del banco de evaluación son los 6 tipos.
#
# Se generan candidatos en lote y se descartan los que no cumplen: inicio a 17 cm o más de todo,
# objetivo a 30 cm o más, y camino libre sobre una grilla de 2 cm con los obstáculos engrosados 13 cm.
# Toda la geometría de la validación se hace con enteros, para que el banco y su hash salgan iguales en
# cualquier máquina. El largo del camino más corto (pasos rectos de 20 mm y diagonales de 28 mm) se
# guarda para la métrica de eficiencia.

# %%
LEJOS_MM = 30000   # dónde se guardan los obstáculos que no existen
SEG_MAX, CIRC_MAX = 4 + 6 * 4, 6


def _candidatos(rng, tipo, B, M):
    """B mapas candidatos del tipo pedido. Siempre sortea lo mismo, en el mismo orden."""
    W, H = 1600, 1200
    lo, hi = M.obstaculos_por_tipo[tipo]
    n_obst = rng.integers(lo, hi + 1, B)
    es_cil = rng.integers(0, 2, (B, 6)).astype(bool)
    cx, cy = rng.integers(100, W - 99, (B, 6)), rng.integers(100, H - 99, (B, 6))
    w, h = rng.integers(M.obstaculo_mm[0], M.obstaculo_mm[1] + 1, (B, 6)), rng.integers(M.obstaculo_mm[0], M.obstaculo_mm[1] + 1, (B, 6))
    ang = np.radians(rng.integers(0, 90, (B, 6)))
    rad = rng.integers(M.obstaculo_mm[0] // 2, M.obstaculo_mm[1] // 2 + 1, (B, 6))
    xw, yg = rng.integers(500, 1101, B), rng.integers(300, 901, B)
    hueco = rng.integers(M.hueco_mm[0], M.hueco_mm[1] + 1, B)
    sx, sy = rng.integers(M.despeje_inicio_mm, W - M.despeje_inicio_mm + 1, B), rng.integers(M.despeje_inicio_mm, H - M.despeje_inicio_mm + 1, B)
    rumbo = rng.integers(0, 360, B)
    gx, gy = rng.integers(M.despeje_objetivo_mm, W - M.despeje_objetivo_mm + 1, B), rng.integers(M.despeje_objetivo_mm, H - M.despeje_objetivo_mm + 1, B)
    d0, phi0, dr0 = rng.integers(M.n0_dist_mm[0], M.n0_dist_mm[1] + 1, B), rng.integers(0, 360, B), rng.integers(-45, 46, B)

    activo = np.arange(6)[None, :] < n_obst[:, None]
    # Cajas: 4 esquinas giradas, redondeadas a mm
    esq = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) / 2.0
    dx, dy = esq[:, 0][None, None, :] * w[:, :, None], esq[:, 1][None, None, :] * h[:, :, None]
    c, s = np.cos(ang)[:, :, None], np.sin(ang)[:, :, None]
    px = np.rint(cx[:, :, None] + dx * c - dy * s).astype(np.int64)
    py = np.rint(cy[:, :, None] + dx * s + dy * c).astype(np.int64)
    seg_o = np.stack([px, py, np.roll(px, -1, 2), np.roll(py, -1, 2)], -1)          # [B,6,4,4]
    vacio = np.array([LEJOS_MM, LEJOS_MM, LEJOS_MM, LEJOS_MM + 1])
    es_caja = activo & ~es_cil
    circ = np.where((activo & es_cil)[:, :, None], np.stack([cx, cy, rad], -1), np.array([LEJOS_MM, LEJOS_MM, 10]))
    if tipo == 5:   # el primer obstáculo es una pared vertical con un hueco
        es_caja[:, 0] = False
        circ[:, 0] = [LEJOS_MM, LEJOS_MM, 10]
    seg_o = np.where(es_caja[:, :, None, None], seg_o, vacio)
    if tipo == 5:
        cero, alto = np.zeros(B, np.int64), np.full(B, H)
        seg_o[:, 0, 0] = np.stack([xw, cero, xw, yg - hueco // 2], -1)
        seg_o[:, 0, 1] = np.stack([xw, yg + hueco // 2, xw, alto], -1)
    if tipo == 0:   # objetivo cerca y más o menos al frente
        gx = sx + np.rint(d0 * np.cos(np.radians(phi0))).astype(np.int64)
        gy = sy + np.rint(d0 * np.sin(np.radians(phi0))).astype(np.int64)
        rumbo = (phi0 + dr0) % 360
    paredes = np.array([[0, 0, W, 0], [W, 0, W, H], [W, H, 0, H], [0, H, 0, 0]])
    segs = np.concatenate([np.broadcast_to(paredes, (B, 4, 4)), seg_o.reshape(B, 24, 4)], 1)
    ok = np.ones(B, bool)
    if tipo == 5:
        ok &= (sx - xw) * (gx - xw) < 0
    return {"segs": segs, "circ": circ, "ini": np.stack([sx, sy, rumbo], -1), "obj": np.stack([gx, gy], -1)}, ok


def _lejos(px, py, segs, circ, c_mm):
    """True donde el punto está a c_mm o más de todo segmento y de todo círculo. Aritmética entera exacta.
    px, py: [B,P]. segs: [B,S,4]. circ: [B,C,3]."""
    ax, ay, bx, by = (segs[:, None, :, i] for i in range(4))
    ex, ey = bx - ax, by - ay
    apx, apy = px[:, :, None] - ax, py[:, :, None] - ay
    dot, e2, ap2 = apx * ex + apy * ey, ex * ex + ey * ey, apx * apx + apy * apy
    bp2 = (px[:, :, None] - bx) ** 2 + (py[:, :, None] - by) ** 2
    c2 = c_mm * c_mm
    lejos_seg = torch.where(dot <= 0, ap2 >= c2, torch.where(dot >= e2, bp2 >= c2, ap2 * e2 - dot * dot >= c2 * e2))
    dc2 = (px[:, :, None] - circ[:, None, :, 0]) ** 2 + (py[:, :, None] - circ[:, None, :, 1]) ** 2
    lejos_circ = dc2 >= (circ[:, None, :, 2] + c_mm) ** 2
    return lejos_seg.all(-1) & lejos_circ.all(-1)


def _validar(cand, ok, M, device):
    """Descarta candidatos y calcula el largo del camino más corto (mm) de los que quedan."""
    t = {k: torch.as_tensor(v, dtype=torch.int64, device=device) for k, v in cand.items()}
    ini, obj = t["ini"][:, None, :2], t["obj"][:, None, :]
    ok = torch.as_tensor(ok, device=device)
    ok &= ((ini - obj) ** 2).sum(-1)[:, 0] >= M.dist_min_mm ** 2
    ok &= (obj[:, 0, 0] >= M.despeje_objetivo_mm) & (obj[:, 0, 0] <= 1600 - M.despeje_objetivo_mm)
    ok &= (obj[:, 0, 1] >= M.despeje_objetivo_mm) & (obj[:, 0, 1] <= 1200 - M.despeje_objetivo_mm)
    ok &= _lejos(ini[..., 0], ini[..., 1], t["segs"], t["circ"], M.despeje_inicio_mm)[:, 0]
    ok &= _lejos(obj[..., 0], obj[..., 1], t["segs"], t["circ"], M.despeje_objetivo_mm)[:, 0]
    camino = torch.zeros(len(ok), dtype=torch.int64, device=device)
    idx = ok.nonzero()[:, 0]
    if len(idx):
        cel = M.celda_mm
        nj, ni = 1600 // cel, 1200 // cel
        gxs = (torch.arange(nj, device=device) * cel + cel // 2).repeat(ni)
        gys = (torch.arange(ni, device=device) * cel + cel // 2).repeat_interleave(nj)
        INF = 10 ** 7
        vecinos = [(-1, 0, cel), (1, 0, cel), (0, -1, cel), (0, 1, cel)] + \
                  [(a, b, int(cel * 1.4)) for a in (-1, 1) for b in (-1, 1)]
        for trozo in idx.split(128):
            n = len(trozo)
            libre = _lejos(gxs[None].expand(n, -1), gys[None].expand(n, -1), t["segs"][trozo], t["circ"][trozo],
                           M.engrosado_mm).view(n, ni, nj)
            d = torch.full((n, ni, nj), INF, dtype=torch.int32, device=device)
            ar = torch.arange(n, device=device)
            d[ar, t["ini"][trozo, 1] // cel, t["ini"][trozo, 0] // cel] = 0
            for it in range(ni * nj):
                dp = torch.nn.functional.pad(d, (1, 1, 1, 1), value=INF)
                nuevo = d
                for di, dj, costo in vecinos:
                    nuevo = torch.minimum(nuevo, dp[:, 1 + di:1 + di + ni, 1 + dj:1 + dj + nj] + costo)
                nuevo = torch.where(libre, nuevo, INF)
                if it % 8 == 7 and torch.equal(nuevo, d):
                    break
                d = nuevo
            largo = d[ar, t["obj"][trozo, 1] // cel, t["obj"][trozo, 0] // cel].long()
            ok[trozo] = largo < INF
            camino[trozo] = largo
    return ok.cpu().numpy(), camino.cpu().numpy()


def generar_banco(semilla, tipos_y_cantidades, M, device="cpu"):
    """Banco de mapas validados. tipos_y_cantidades: lista de (tipo, cantidad), en orden."""
    rng = np.random.default_rng(semilla)
    partes = {k: [] for k in ("segs", "circ", "ini", "obj", "camino", "tipo")}
    for tipo, cantidad in tipos_y_cantidades:
        faltan = cantidad
        while faltan > 0:
            cand, ok = _candidatos(rng, tipo, M.lote_candidatos, M)
            ok, camino = _validar(cand, ok, M, device)
            sel = np.nonzero(ok)[0][:faltan]
            for k in ("segs", "circ", "ini", "obj"):
                partes[k].append(cand[k][sel])
            partes["camino"].append(camino[sel])
            partes["tipo"].append(np.full(len(sel), tipo))
            faltan -= len(sel)
    return {k: np.concatenate(v).astype(np.int32) for k, v in partes.items()}


def hash_banco(banco):
    h = hashlib.sha256()
    for k in sorted(banco):
        h.update(k.encode())
        h.update(np.ascontiguousarray(banco[k]).astype("<i4").tobytes())
    return h.hexdigest()


def banco_a_tensores(banco, device, dtype=torch.float32, niveles=None):
    """Pasa el banco a metros y radianes en el dispositivo. niveles: tipos de cada nivel del curriculum."""
    B = SimpleNamespace(n=len(banco["tipo"]))
    B.seg = torch.as_tensor(banco["segs"] / 1000.0, dtype=dtype, device=device)
    B.circ = torch.as_tensor(banco["circ"] / 1000.0, dtype=dtype, device=device)
    B.pos = torch.as_tensor(banco["ini"][:, :2] / 1000.0, dtype=dtype, device=device)
    B.psi = torch.as_tensor(np.arctan2(np.sin(np.radians(banco["ini"][:, 2])), np.cos(np.radians(banco["ini"][:, 2]))), dtype=dtype, device=device)
    B.obj = torch.as_tensor(banco["obj"] / 1000.0, dtype=dtype, device=device)
    B.camino = torch.as_tensor(banco["camino"] / 1000.0, dtype=dtype, device=device)
    B.tipo = torch.as_tensor(banco["tipo"], dtype=torch.long, device=device)
    if niveles is not None:   # el banco de entrenamiento está ordenado por nivel
        nivel_de_tipo = {t: n for n, ts in enumerate(niveles) for t in ts}
        nivel = np.array([nivel_de_tipo[t] for t in banco["tipo"]])
        B.r_ini = torch.as_tensor([int(np.nonzero(nivel == n)[0][0]) for n in range(len(niveles))], device=device)
        B.r_fin = torch.as_tensor([int(np.nonzero(nivel == n)[0][-1]) + 1 for n in range(len(niveles))], device=device)
    return B


def dibujar_mapa(ax, banco, i, titulo=None):
    """Dibuja el mapa i de un banco (en mm) sobre un eje, en metros."""
    for x1, y1, x2, y2 in banco["segs"][i] / 1000.0:
        if x1 < 20:
            ax.plot([x1, x2], [y1, y2], color="#0b0b0b", lw=1.6, solid_capstyle="round")
    for cx, cy, r in banco["circ"][i] / 1000.0:
        if cx < 20:
            ax.add_patch(plt.Circle((cx, cy), r, fill=False, color="#0b0b0b", lw=1.6))
    gx, gy = banco["obj"][i] / 1000.0
    ax.add_patch(plt.Circle((gx, gy), 0.12, color="#0ca30c", alpha=0.25, lw=0))
    ax.plot(gx, gy, marker="x", color="#0ca30c", ms=7, mew=2)
    sx, sy, rumbo = banco["ini"][i]
    ax.add_patch(plt.Circle((sx / 1000, sy / 1000), 0.12, fill=False, color="#52514e", lw=1, ls="--"))
    ax.arrow(sx / 1000, sy / 1000, 0.1 * math.cos(math.radians(rumbo)), 0.1 * math.sin(math.radians(rumbo)),
             head_width=0.04, color="#52514e", lw=1, length_includes_head=True)
    ax.set_xlim(-0.03, 1.63); ax.set_ylim(-0.03, 1.23); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
    if titulo:
        ax.set_title(titulo, fontsize=9)


# %% [markdown]
# ### 3.3 Simulador de referencia
#
# Un solo robot. Recibe los mismos números aleatorios que el simulador en lote, así que para las mismas
# acciones tiene que dar la misma trayectoria y las mismas lecturas. Cada primitiva es un giro puro o un
# avance puro. El giro apunta al rumbo vecino de la grilla de 30°, medido desde el rumbo que conoce el
# robot; el avance se recorre en 4 subpasos y se detiene en el último que no toca nada.

# %%
def ref_dist_obst(px, py, segs, circs):
    """Distancia del punto al obstáculo más cercano y ese punto más cercano."""
    mejor = (math.inf, 0.0, 0.0)
    for ax, ay, bx, by in segs:
        ex, ey = bx - ax, by - ay
        t = max(0.0, min(1.0, ((px - ax) * ex + (py - ay) * ey) / (ex * ex + ey * ey)))
        qx, qy = ax + t * ex, ay + t * ey
        d = math.hypot(px - qx, py - qy)
        if d < mejor[0]:
            mejor = (d, qx, qy)
    for cx, cy, r in circs:
        dc = math.hypot(px - cx, py - cy)
        if dc - r < mejor[0]:
            mejor = (dc - r, cx + (px - cx) / dc * r, cy + (py - cy) / dc * r)
    return mejor


def ref_sonar(ox, oy, ang, semi, cos_inc, segs, circs, K):
    """Eco válido más cercano de los rayos del cono. inf si no hay eco.
    En cada rayo vale la superficie más cercana; el eco es válido si llega con poca incidencia y en alcance."""
    lectura = math.inf
    for i in range(K.rayos):
        th = ang + (-1.0 + 2.0 * i / (K.rayos - 1)) * semi
        dx, dy = math.cos(th), math.sin(th)
        t_min, c_min = math.inf, 0.0
        for ax, ay, bx, by in segs:
            ex, ey = bx - ax, by - ay
            den = dx * ey - dy * ex
            if abs(den) > 1e-9:
                t = ((ax - ox) * ey - (ay - oy) * ex) / den
                s = ((ax - ox) * dy - (ay - oy) * dx) / den
                if t > 0 and 0 <= s <= 1 and t < t_min:
                    t_min, c_min = t, abs(den) / math.hypot(ex, ey)
        for cx, cy, r in circs:
            b = (ox - cx) * dx + (oy - cy) * dy
            disc = b * b - ((ox - cx) ** 2 + (oy - cy) ** 2 - r * r)
            if disc >= 0:
                t = -b - math.sqrt(disc)
                if t > 0 and t < t_min:
                    t_min, c_min = t, math.sqrt(disc) / r
        if c_min > cos_inc and K.alc_min <= t_min <= K.alc_max:
            lectura = min(lectura, t_min)
    return lectura


class SimRef:
    """Simulador de referencia de un robot. ep: parámetros del episodio. zn, zu: ruido normal y uniforme."""

    def __init__(self, cfg, segs, circs, ep, x, y, psi):
        self.cfg, self.K, self.al = cfg, derivar(cfg), cfg.aleatorizacion
        self.k = self.al.escala
        self.segs, self.circs, self.ep = segs, circs, ep
        self.x, self.y, self.psi, self.t, self.giro_previo = x, y, psi, 0, 0.0

    def mover(self, a, psi_ref, zn, zu):
        """Ejecuta la primitiva. psi_ref: rumbo que conoce el robot. Devuelve (contacto, bump_izq, bump_der)."""
        K, ep, al, k = self.K, self.ep, self.al, self.k
        bat = 1.0 - ep["bat"] * self.t / K.pasos_max
        ds_real, sgn = 0.0, 0.0
        if a in (GI, GD):
            sgn = 1.0 if a == GI else -1.0
            pedido = (round(psi_ref / K.grilla) + sgn) * K.grilla - psi_ref
            dpsi = ep["g_psi"] * (1.0 + sgn * ep["asim"]) * bat * pedido * (1.0 + k * al.ruido_mov * zn[1])
        else:
            dpsi = k * math.radians(al.desvio_avance_deg) * zu[0] + self.giro_previo * ep["rueda"]
            ds_real = ep["g_s"] * bat * K.ds[a] * (1.0 + k * al.ruido_mov * zn[0])
        self.psi = envolver(self.psi + dpsi)
        ux, uy = math.cos(self.psi), math.sin(self.psi)
        libres, contacto, bl, br = 0, False, False, False
        for i in range(1, K.subpasos + 1):
            cx, cy = self.x + ds_real * i / K.subpasos * ux, self.y + ds_real * i / K.subpasos * uy
            d, qx, qy = ref_dist_obst(cx, cy, self.segs, self.circs)
            if d < ep["radio"]:
                contacto = a not in (GI, GD)
                phi = envolver(math.atan2(qy - cy, qx - cx) - self.psi)
                frente = contacto and ep["zona"] / 2 < abs(phi) < math.pi / 2   # zona muerta: no detecta
                bl, br = frente and phi > 0, frente and phi < 0
                break
            libres = i
        self.x, self.y = self.x + ds_real * libres / K.subpasos * ux, self.y + ds_real * libres / K.subpasos * uy
        self.giro_previo = sgn
        self.t += 1
        return contacto, bl, br

    def sensar(self, zn, zu, con_servo=False):
        """Lecturas del sonar (1, o 3 con servo) y pose de la cámara (None si se perdió)."""
        K, ep, al, k = self.K, self.ep, self.al, self.k
        ox, oy = self.x + ep["d_son"] * math.cos(self.psi), self.y + ep["d_son"] * math.sin(self.psi)
        difs = [0.0]
        if con_servo:
            difs += [K.grilla + k * math.radians(al.servo_deg) * zu[4], -K.grilla + k * math.radians(al.servo_deg) * zu[5]]
        lecturas = []
        for d, dif in enumerate(difs):
            l = ref_sonar(ox, oy, self.psi + dif, ep["semi"], ep["cos_inc"], self.segs, self.circs, K)
            s = K.alc_max
            if l < math.inf:
                s = min(max(l + k * (al.sonar_ruido_m + al.sonar_ruido_rel * l) * zn[2 + d], K.alc_min), K.alc_max)
            if zu[1 + d] < ep["p_perd"]:
                s = K.alc_max
            lecturas.append(s)
        cx, cy = K.ancho / 2, K.alto / 2
        cam = (cx + (self.x - cx) * (1 + ep["esc"]) + ep["sig_xy"] * zn[5],
               cy + (self.y - cy) * (1 + ep["esc"]) + ep["sig_xy"] * zn[6],
               envolver(self.psi + ep["desal"] + ep["sig_psi"] * zn[7]))
        return lecturas, (cam if zu[6] >= ep["p_sin"] else None), cam


# %% [markdown]
# ### 3.4 Simulador en lote
#
# El mismo modelo para N entornos. Todo el estado vive en tensores con una primera dimensión de N. Corre
# en `cpu` o en `cuda` cambiando un parámetro. Dos modos: `entrenamiento` (cada entorno toma un mapa al
# azar del nivel vigente del curriculum) y `fijo` (el entorno i corre un solo episodio sobre el mapa i:
# es el que se usa para validar y evaluar, con los mismos mapas y el mismo ruido para todos los agentes).

# %%
def t_envolver(a):
    return torch.atan2(torch.sin(a), torch.cos(a))


def dist_obst_lote(p, seg, circ):
    """p: [n,Q,2]. Devuelve la distancia al obstáculo más cercano [n,Q] y ese punto [n,Q,2]."""
    A = seg[:, None, :, 0:2]
    E = seg[:, None, :, 2:4] - A
    P = p[:, :, None, :]
    t = (((P - A) * E).sum(-1) / (E * E).sum(-1)).clamp(0.0, 1.0)
    Qs = A + t[..., None] * E
    ds = (P - Qs).norm(dim=-1)
    C, r = circ[:, None, :, 0:2], circ[:, None, :, 2]
    dc = (P - C).norm(dim=-1)
    Qc = C + (P - C) / dc[..., None] * r[..., None]
    d, j = torch.cat([ds, dc - r], -1).min(-1)
    q = torch.cat([Qs, Qc], 2).gather(2, j[..., None, None].expand(-1, -1, 1, 2)).squeeze(2)
    return d, q


def sonar_lote(o, ang, semi, cos_inc, seg, circ, K):
    """o: origen [n,2]. ang: direcciones centrales [n,D]. Devuelve [n,D]; inf si no hay eco."""
    alfa = torch.linspace(-1.0, 1.0, K.rayos, dtype=o.dtype, device=o.device)[None, :] * semi[:, None]
    th = ang[:, :, None] + alfa[:, None, :]
    dx, dy = torch.cos(th)[..., None], torch.sin(th)[..., None]                    # [n,D,R,1]
    ax, ay = seg[:, None, None, :, 0], seg[:, None, None, :, 1]
    ex, ey = seg[:, None, None, :, 2] - ax, seg[:, None, None, :, 3] - ay          # [n,1,1,S]
    wx, wy = ax - o[:, None, None, 0:1], ay - o[:, None, None, 1:2]
    den = dx * ey - dy * ex
    hay = den.abs() > 1e-9
    den_s = torch.where(hay, den, torch.ones_like(den))
    t = (wx * ey - wy * ex) / den_s
    s = (wx * dy - wy * dx) / den_s
    inf = torch.full_like(t, math.inf)
    t_seg = torch.where(hay & (t > 0) & (s >= 0) & (s <= 1), t, inf)
    c_seg = den.abs() / torch.sqrt(ex * ex + ey * ey)
    ocx, ocy = o[:, None, None, 0:1] - circ[:, None, None, :, 0], o[:, None, None, 1:2] - circ[:, None, None, :, 1]
    r = circ[:, None, None, :, 2]
    b = ocx * dx + ocy * dy
    disc = b * b - (ocx * ocx + ocy * ocy - r * r)
    raiz = torch.sqrt(disc.clamp(min=0.0))
    tc = -b - raiz
    t_circ = torch.where((disc >= 0) & (tc > 0), tc, torch.full_like(tc, math.inf))
    t_min, j = torch.cat([t_seg, t_circ], -1).min(-1)
    c_min = torch.cat([c_seg.expand_as(t_seg), raiz / r], -1).gather(-1, j[..., None]).squeeze(-1)
    valido = (c_min > cos_inc[:, None, None]) & (t_min >= K.alc_min) & (t_min <= K.alc_max)
    return torch.where(valido, t_min, torch.full_like(t_min, math.inf)).min(-1).values


class SimuladorLote:
    PARAMS_EP = ("g_s", "g_psi", "asim", "rueda", "bat", "semi", "cos_inc", "p_perd", "sig_xy", "sig_psi",
                 "esc", "desal", "p_sin", "d_son", "radio", "zona")

    def __init__(self, cfg, banco, n_envs, device, semilla, modo="entrenamiento", dtype=torch.float32):
        assert modo in ("entrenamiento", "fijo")
        self.cfg, self.K, self.al = cfg, derivar(cfg), cfg.aleatorizacion
        self.k = float(self.al.escala)
        self.banco, self.N, self.dev, self.dtype, self.modo = banco, n_envs, torch.device(device), dtype, modo
        self.hw = cfg.hardware.nivel
        self.gen = torch.Generator(device=self.dev)
        self.gen.manual_seed(int(semilla))
        f = dict(dtype=dtype, device=self.dev)
        N = n_envs
        self.ar = torch.arange(N, device=self.dev)
        self.seg = torch.zeros(N, SEG_MAX, 4, **f)
        self.circ = torch.zeros(N, CIRC_MAX, 3, **f)
        self.pos, self.psi, self.obj = torch.zeros(N, 2, **f), torch.zeros(N, **f), torch.zeros(N, 2, **f)
        self.mapa = torch.zeros(N, dtype=torch.long, device=self.dev)
        self.t = torch.zeros(N, dtype=torch.long, device=self.dev)
        self.giro_previo = torch.zeros(N, **f)
        self.ep = {p: torch.zeros(N, **f) for p in self.PARAMS_EP}
        self.ds_t = torch.tensor(self.K.ds, **f)
        self.frac = torch.arange(1, self.K.subpasos + 1, **f) / self.K.subpasos
        self.centro = torch.tensor([self.K.ancho / 2, self.K.alto / 2], **f)
        self.nivel = 0
        self.ult_ruido = None

    # --- números aleatorios: siempre la misma cantidad por llamada ---
    def _u(self, *forma):
        return torch.rand(*forma, generator=self.gen, device=self.dev, dtype=self.dtype)

    def _ruido(self, n):
        """Ruido de un paso. zn (normal): 0 avance, 1 giro, 2:5 sonar, 5:8 cámara, 8:10 objetivo.
        zu (uniforme): 0 desvío de rumbo, 1:4 lecturas perdidas, 4:6 servo, 6 pose perdida."""
        zn = torch.randn(n, 10, generator=self.gen, device=self.dev, dtype=self.dtype)
        zu = self._u(n, 7)
        zu[:, 0] = zu[:, 0] * 2 - 1
        zu[:, 4:6] = zu[:, 4:6] * 2 - 1
        self.ult_ruido = (zn, zu)
        return zn, zu

    def cargar(self, idx):
        """Pone un mapa nuevo en los entornos idx y sortea los parámetros del episodio."""
        n, K, al, k, B = idx.numel(), self.K, self.al, self.k, self.banco
        u = self._u(n, 3 + 16)
        if self.modo == "fijo":
            m = idx % B.n
        else:   # nivel vigente; una fracción "repaso" toma mapas de niveles anteriores
            L = self.nivel
            niv = torch.full((n,), L, dtype=torch.long, device=self.dev)
            if L > 0:
                niv = torch.where(u[:, 0] < self.cfg.curriculum.repaso, (u[:, 1] * L).long().clamp(max=L - 1), niv)
            m = B.r_ini[niv] + (u[:, 2] * (B.r_fin[niv] - B.r_ini[niv])).long()
        self.mapa[idx] = m
        self.seg[idx], self.circ[idx] = B.seg[m], B.circ[m]
        self.pos[idx], self.psi[idx], self.obj[idx] = B.pos[m], B.psi[m], B.obj[m]
        self.t[idx] = 0
        self.giro_previo[idx] = 0

        def sim(i, amp):                 # nominal ± k·amp
            return k * amp * (u[:, 3 + i] * 2 - 1)

        def rango(i, lo_hi):             # k · U(lo, hi)
            return k * (lo_hi[0] + u[:, 3 + i] * (lo_hi[1] - lo_hi[0]))

        def centrado(i, nominal, lo_hi):  # nominal + k · U(lo - nominal, hi - nominal)
            return nominal + k * (lo_hi[0] - nominal + u[:, 3 + i] * (lo_hi[1] - lo_hi[0]))

        ep = self.ep
        ep["g_s"][idx] = 1 + sim(0, al.g_avance)
        ep["g_psi"][idx] = 1 + sim(1, al.g_giro)
        ep["asim"][idx] = sim(2, al.asimetria)
        ep["rueda"][idx] = torch.deg2rad(rango(3, al.rueda_loca_deg))
        ep["bat"][idx] = rango(4, al.bateria)
        ep["semi"][idx] = torch.deg2rad(centrado(5, self.cfg.sonar.semiangulo_deg, al.semiangulo_deg)).clamp(min=math.radians(2))
        ep["cos_inc"][idx] = torch.cos(torch.deg2rad(centrado(6, self.cfg.sonar.incidencia_max_deg, al.incidencia_deg)).clamp(0.05, 1.5))
        ep["p_perd"][idx] = rango(7, al.sonar_perdidas)
        ep["sig_xy"][idx] = rango(8, al.cam_ruido_m)
        ep["sig_psi"][idx] = torch.deg2rad(rango(9, al.cam_ruido_deg))
        ep["esc"][idx] = sim(10, al.cam_escala)
        ep["desal"][idx] = torch.deg2rad(sim(11, al.desalineo_deg))
        ep["p_sin"][idx] = rango(12, al.sin_pose)
        ep["d_son"][idx] = K.sonar_al_eje + sim(13, al.sonar_al_eje_m)
        ep["radio"][idx] = K.radio_barrido + sim(14, al.radio_m)
        ep["zona"][idx] = torch.deg2rad(rango(15, al.zona_muerta_deg))

    def mover(self, a, psi_ref, zn, zu):
        """Ejecuta la primitiva a [N] en todos los entornos. psi_ref: rumbo que conoce cada robot."""
        K, ep, al, k = self.K, self.ep, self.al, self.k
        bat = 1.0 - ep["bat"] * self.t.to(self.dtype) / K.pasos_max
        es_giro = (a == GI) | (a == GD)
        sgn = (a == GI).to(self.dtype) - (a == GD).to(self.dtype)
        pedido = (torch.round(psi_ref / K.grilla) + sgn) * K.grilla - psi_ref
        dpsi_giro = ep["g_psi"] * (1.0 + sgn * ep["asim"]) * bat * pedido * (1.0 + k * al.ruido_mov * zn[:, 1])
        dpsi_av = k * math.radians(al.desvio_avance_deg) * zu[:, 0] + self.giro_previo * ep["rueda"]
        ds_real = torch.where(es_giro, torch.zeros_like(bat), ep["g_s"] * bat * self.ds_t[a] * (1.0 + k * al.ruido_mov * zn[:, 0]))
        psi = t_envolver(self.psi + torch.where(es_giro, dpsi_giro, dpsi_av))
        u = torch.stack([torch.cos(psi), torch.sin(psi)], 1)
        cand = self.pos[:, None, :] + (ds_real[:, None] * self.frac[None, :])[:, :, None] * u[:, None, :]
        d, q = dist_obst_lote(cand, self.seg, self.circ)
        libres = (d >= ep["radio"][:, None]).long().cumprod(1).sum(1)
        contacto = (libres < K.subpasos) & ~es_giro
        j = libres.clamp(max=K.subpasos - 1)
        qc, pc = q[self.ar, j], cand[self.ar, j]
        phi = t_envolver(torch.atan2(qc[:, 1] - pc[:, 1], qc[:, 0] - pc[:, 0]) - psi)
        frente = contacto & (phi.abs() < math.pi / 2) & (phi.abs() > ep["zona"] / 2)   # zona muerta: no detecta
        pos = self.pos + (ds_real * libres.to(self.dtype) / K.subpasos)[:, None] * u
        recorrido = (pos - self.pos).norm(dim=1)
        self.pos, self.psi, self.giro_previo = pos, psi, sgn
        self.t = self.t + 1
        return contacto, frente & (phi > 0), frente & (phi < 0), recorrido, pedido

    def sensar(self, I, zn, zu):
        """Sonar y cámara de los entornos I (índices o slice). Devuelve lecturas [n,D], pose [n,3], recibida [n]."""
        K, ep, al, k = self.K, self.ep, self.al, self.k
        pos, psi = self.pos[I], self.psi[I]
        o = pos + ep["d_son"][I, None] * torch.stack([torch.cos(psi), torch.sin(psi)], 1)
        ang = psi[:, None]
        if self.hw == "HS":
            ang = psi[:, None] + torch.cat([torch.zeros_like(zu[:, :1]),
                                            K.grilla + k * math.radians(al.servo_deg) * zu[:, 4:5],
                                            -K.grilla + k * math.radians(al.servo_deg) * zu[:, 5:6]], 1)
        D = ang.shape[1]
        l = sonar_lote(o, ang, ep["semi"][I], ep["cos_inc"][I], self.seg[I], self.circ[I], K)
        eco = torch.isfinite(l)
        l0 = torch.where(eco, l, torch.zeros_like(l))
        s = (l0 + k * (al.sonar_ruido_m + al.sonar_ruido_rel * l0) * zn[:, 2:2 + D]).clamp(K.alc_min, K.alc_max)
        s = torch.where(eco & ~(zu[:, 1:1 + D] < ep["p_perd"][I, None]), s, torch.full_like(s, K.alc_max))
        cam_xy = self.centro + (pos - self.centro) * (1 + ep["esc"][I, None]) + ep["sig_xy"][I, None] * zn[:, 5:7]
        cam_psi = t_envolver(psi + ep["desal"][I] + ep["sig_psi"][I] * zn[:, 7])
        return s, torch.cat([cam_xy, cam_psi[:, None]], 1), zu[:, 6] >= ep["p_sin"][I]


# %% [markdown]
# ## 4. Pruebas del simulador
#
# Si una prueba falla, la notebook se detiene. Las pruebas que necesitan el estimador, la memoria, la
# máscara o la política heurística (plan del robot, 6.4) están en las secciones 6 y 8, después de definir
# esas piezas.

# %%
if ENTRENA and not SOLO_ENTRENAR:
    print("Pruebas del simulador")
    M_ = CFG.mapas
    BANCO_PRUEBA = generar_banco(999, [(t, 8) for t in range(6)], M_)
    K_ = derivar(CFG)

    # 4.1 Casos geométricos conocidos: una sola pared en x = 0,5 m
    f64 = dict(dtype=torch.float64)
    pared = torch.tensor([[[0.5, -50.0, 0.5, 50.0]]], **f64)
    sin_circ = torch.tensor([[[30.0, 30.0, 0.01]]], **f64)
    semi, cos_inc = torch.tensor([K_.semiangulo], **f64), torch.tensor([math.cos(K_.incidencia)], **f64)

    def _lee(ox, ang_deg):
        lote = sonar_lote(torch.tensor([[ox, 0.0]], **f64), torch.tensor([[math.radians(ang_deg)]], **f64), semi, cos_inc, pared, sin_circ, K_).item()
        ref = ref_sonar(ox, 0.0, math.radians(ang_deg), K_.semiangulo, math.cos(K_.incidencia), pared[0].tolist(), sin_circ[0].tolist(), K_)
        assert (lote == ref) or abs(lote - ref) < 1e-12
        return lote
    registrar_prueba(4, "Sonar frente a una pared a 0,5 m lee 0,5 m", abs(_lee(0.0, 0) - 0.5) < 1e-9, f"lee {_lee(0.0, 0):.4f}")
    registrar_prueba(4, "Sonar a 60° de incidencia no lee", math.isinf(_lee(0.0, 60)))
    registrar_prueba(4, "Sonar dentro del alcance mínimo no lee", math.isinf(_lee(0.5 - K_.alc_min / 2, 0)))

    # 4.2 Simulador de referencia contra simulador en lote: mismas semillas y acciones
    def _comparar_sim(nivel_hw, pasos=40):
        cfg = congelar(fusionar(descongelar(CFG), {"hardware": {"nivel": nivel_hw}}))
        B = banco_a_tensores(BANCO_PRUEBA, "cpu", torch.float64)
        sim = SimuladorLote(cfg, B, B.n, "cpu", semilla=7, modo="fijo", dtype=torch.float64)
        sim.cargar(sim.ar)
        refs = [SimRef(cfg, [s for s in B.seg[i].tolist()], B.circ[i].tolist(), {p: sim.ep[p][i].item() for p in sim.PARAMS_EP},
                       *B.pos[i].tolist(), B.psi[i].item()) for i in range(B.n)]
        g = torch.Generator().manual_seed(3)
        dif, vivos, comparados = 0.0, torch.ones(B.n, dtype=torch.bool), 0
        for _ in range(pasos):
            a = torch.randint(0, 5, (B.n,), generator=g)
            zn, zu = sim._ruido(B.n)
            psi_ref = sim.psi + 0.01          # un rumbo "conocido" cualquiera, igual para los dos
            contacto, bl, br, _, _ = sim.mover(a, psi_ref, zn, zu)
            s, cam, rec = sim.sensar(slice(None), zn, zu)
            for i in range(B.n):
                if not vivos[i]:
                    continue
                r = refs[i]
                c_r, bl_r, br_r = r.mover(a[i].item(), r.psi + 0.01, zn[i].tolist(), zu[i].tolist())
                s_r, cam_r, cam_cruda = r.sensar(zn[i].tolist(), zu[i].tolist(), con_servo=(nivel_hw == "HS"))
                assert (c_r, bl_r, br_r) == (contacto[i].item(), bl[i].item(), br[i].item()), "contacto distinto"
                assert (cam_r is not None) == rec[i].item(), "pose recibida distinta"
                dif = max(dif, abs(r.x - sim.pos[i, 0].item()), abs(r.y - sim.pos[i, 1].item()),
                          abs(envolver(r.psi - sim.psi[i].item())), max(abs(x - y) for x, y in zip(s_r, s[i].tolist())),
                          max(abs(x - y) for x, y in zip(cam_cruda[:2], cam[i, :2].tolist())))
                comparados += 1
        return dif, comparados
    for hw in ("H0", "H1", "HS"):
        dif, n = _comparar_sim(hw)
        registrar_prueba(4, f"Referencia y lote dan la misma trayectoria y las mismas lecturas ({hw})", dif < 1e-9,
                         f"{n} pasos comparados, diferencia máxima {dif:.1e}")

    # 4.3 Giros a la grilla: con el error de giro al máximo, el error de rumbo no se acumula
    B = banco_a_tensores(BANCO_PRUEBA, "cpu", torch.float64)
    sim = SimuladorLote(CFG, B, B.n, "cpu", semilla=1, modo="fijo", dtype=torch.float64)
    sim.cargar(sim.ar)
    sim.ep["g_psi"][:] = 1 + CFG.aleatorizacion.g_giro
    sim.ep["asim"][:] = CFG.aleatorizacion.asimetria
    sim.ep["bat"][:] = 0
    cero_n, cero_u = torch.zeros(B.n, 10, dtype=torch.float64), torch.zeros(B.n, 7, dtype=torch.float64)
    errores = []
    for _ in range(100):
        sim.mover(torch.full((B.n,), GI), sim.psi, cero_n, cero_u)      # el robot conoce su rumbo verdadero
        errores.append((sim.psi - torch.round(sim.psi / K_.grilla) * K_.grilla).abs().max().item())
    cota = ((1 + CFG.aleatorizacion.g_giro) * (1 + CFG.aleatorizacion.asimetria) - 1) * 1.5 * K_.grilla
    registrar_prueba(4, "Después de 100 giros el error de rumbo queda acotado por el de un solo giro",
                     max(errores) <= cota + 1e-9 and errores[-1] <= errores[0] + 1e-9,
                     f"primer giro {math.degrees(errores[0]):.1f}°, giro 100 {math.degrees(errores[-1]):.1f}°, cota {math.degrees(cota):.1f}°")

    # 4.4 Determinismo en CPU e invariante: el robot nunca queda dentro de un obstáculo
    def _rodar(semilla):
        Bt = banco_a_tensores(BANCO_PRUEBA, "cpu", niveles=[[0], [1], [2], [3], [4, 5]])
        sim = SimuladorLote(CFG, Bt, 256, "cpu", semilla=semilla, modo="entrenamiento")
        sim.nivel = 4
        sim.cargar(sim.ar)
        g, peor, tray = torch.Generator().manual_seed(5), math.inf, []
        for _ in range(60):
            zn, zu = sim._ruido(sim.N)
            contacto = sim.mover(torch.randint(0, 5, (sim.N,), generator=g), sim.psi, zn, zu)[0]
            d, _ = dist_obst_lote(sim.pos[:, None, :], sim.seg, sim.circ)
            peor = min(peor, (d[:, 0] - sim.ep["radio"]).min().item())
            tray.append(torch.cat([sim.pos, sim.psi[:, None]], 1).clone())
            if contacto.any():
                sim.cargar(contacto.nonzero()[:, 0])
        return torch.stack(tray), peor
    t1, peor = _rodar(11)
    t2, _ = _rodar(11)
    registrar_prueba(4, "Misma semilla y mismas acciones dan la misma trayectoria (CPU)", torch.equal(t1, t2))
    registrar_prueba(4, "El robot nunca queda dentro de un obstáculo", peor >= -1e-6, f"holgura mínima {peor * 1000:.2f} mm")

    # 4.5 Inspección visual: el cono del sonar sobre tres mapas
    fig, ejes = plt.subplots(1, 3, figsize=(11, 3))
    sim = SimuladorLote(congelar(fusionar(descongelar(CFG), {"aleatorizacion": {"escala": 0.0}})),
                        banco_a_tensores(BANCO_PRUEBA, "cpu"), len(BANCO_PRUEBA["tipo"]), "cpu", 0, "fijo")
    sim.cargar(sim.ar)
    zn, zu = sim._ruido(sim.N)
    lect = sim.sensar(slice(None), zn, zu)[0][:, 0]
    for ax, i in zip(ejes, (17, 30, 41)):
        dibujar_mapa(ax, BANCO_PRUEBA, i, f"Mapa de prueba {i} (tipo {BANCO_PRUEBA['tipo'][i]}): sonar lee {lect[i]:.2f} m")
        x, y, psi = sim.pos[i, 0].item(), sim.pos[i, 1].item(), sim.psi[i].item()
        ox, oy = x + K_.sonar_al_eje * math.cos(psi), y + K_.sonar_al_eje * math.sin(psi)
        for j in range(K_.rayos):
            th = psi + (-1 + 2 * j / (K_.rayos - 1)) * K_.semiangulo
            ax.plot([ox, ox + lect[i].item() * math.cos(th)], [oy, oy + lect[i].item() * math.sin(th)], color="#eb6834", lw=0.8)
    fig.suptitle("Inspección visual: robot (círculo), objetivo (verde) y los 7 rayos del sonar con la lectura obtenida", fontsize=9)
    fig.tight_layout()
    fig.savefig(RUN_DIR / "figuras" / "P1_sonar_mapas_prueba.svg")
    plt.show()

# %% [markdown]
# ## 5. Entorno de RL
#
# ### 5.1 Estimador de pose, memoria por sectores, máscara y observación (versión escalar)
#
# Estas funciones son las del apéndice B del plan del robot. Se escriben una vez acá y se portan a C: el
# simulador y el robot usan las mismas. La versión en lote de más abajo hace la misma cuenta con
# tensores, y la sección 6 comprueba que las dos coinciden.
#
# - **Estimador.** Si llegó la pose de la cámara, la toma. Si no, mueve la última con el desplazamiento
#   nominal de la primitiva.
# - **Memoria.** 12 sectores de 30° fijos a la arena, con distancia (referida al eje de giro) y
#   antigüedad. Una lectura con 8 pasos o más pasa a "sin dato".
# - **Máscara avanzada.** Seis reglas en cascada: contacto, freno, hombros, paso largo, poda por objetivo
#   y "nunca vacía".
# - **Observación.** 36 valores en [−1, 1]: 5 del objetivo, 12 + 12 del sonar, 2 de paragolpes y 5 de la
#   acción previa.

# %%
def despeje(k, ds, cfg):
    """Distancia libre mínima en el sector k, desde el eje de giro, para avanzar ds."""
    return cfg.radio_barrido + ds * math.cos(math.radians(30 * k)) + cfg.margen


def asegurar(m, lado_objetivo):
    if not any(m):                                   # 6. Nunca vacía
        m[lado_objetivo] = True
    return m


def mascara_avanzada(s_frente, dist, edad, bump_izq, bump_der, theta, edad_pose, re_seguidos, cfg):
    """s_frente: lectura del sonar de este paso, en metros.
    dist, edad: memoria por sectores vista desde el robot (12 valores; el sector 0 es el frente).
    theta: ángulo al objetivo, en radianes (positivo = a la izquierda).
    Devuelve 5 booleanos: True = acción permitida."""
    m = [True] * 5
    m[RE] = False                                    # retroceder es ir a ciegas
    obj_conocido = edad_pose <= cfg.edad_obj_max
    lado_objetivo = GD if (obj_conocido and theta < 0) else GI

    if bump_izq or bump_der:                         # 1. Contacto (solo H1)
        m[AV] = m[AL] = False
        m[RE] = re_seguidos < cfg.re_max
        if bump_izq and not bump_der: m[GI] = False
        if bump_der and not bump_izq: m[GD] = False
        return asegurar(m, lado_objetivo)

    if s_frente < cfg.d_freno:                       # 2. Freno
        m[AV] = m[AL] = False
        m[RE] = re_seguidos < cfg.re_max

    for k in (1, 11):                                # 3. Hombros: sectores de +30° y −30°
        if edad[k] >= cfg.edad_max or dist[k] < despeje(k, cfg.ds[AV], cfg):
            m[AV] = m[AL] = False
        elif dist[k] < despeje(k, cfg.ds[AL], cfg):
            m[AL] = False
    for k in (2, 10):                                #    y nada conocido cerca a ±60°
        if edad[k] < cfg.edad_max and dist[k] < despeje(k, cfg.ds[AV], cfg):
            m[AV] = m[AL] = False

    if s_frente < cfg.d_largo:                       # 4. Paso largo
        m[AL] = False

    if m[AV] and obj_conocido:                       # 5. Poda por objetivo
        if abs(theta) <= cfg.theta_alineado:
            m[GI] = m[GD] = False
        elif theta > 0:
            m[GD] = False
        else:
            m[GI] = False
    return asegurar(m, lado_objetivo)


def mascara_simple(s_frente, re_seguidos, cfg):
    """Solo el freno; el retroceso queda bloqueado si el frente está libre."""
    freno = s_frente < cfg.d_freno
    return [not freno, not freno, True, True, freno and re_seguidos < cfg.re_max]


def giro_pedido(psi, accion, cfg):
    """Ángulo a girar para llegar al rumbo vecino de la grilla. Vale entre 15° y 45°, con signo."""
    h = round(psi / cfg.grilla)                      # rumbo de grilla más cercano
    return (h + (1 if accion == GI else -1)) * cfg.grilla - psi


def actualizar_pose(x, y, psi, edad, accion, pose_medida, cfg):
    """(x, y, psi) es la pose con la que se decidió `accion`. pose_medida: la de la cámara, o None."""
    if pose_medida is not None:
        return pose_medida[0], pose_medida[1], pose_medida[2], 0
    if accion in (GI, GD):                           # sin pose: se supone el movimiento nominal
        psi = envolver(psi + giro_pedido(psi, accion, cfg))
    else:
        x, y = x + cfg.ds[accion] * math.cos(psi), y + cfg.ds[accion] * math.sin(psi)
    return x, y, psi, edad + 1


def objetivo(x, y, psi, x_obj, y_obj):
    """Distancia y ángulo al objetivo, respecto del frente del robot."""
    return math.hypot(x_obj - x, y_obj - y), envolver(math.atan2(y_obj - y, x_obj - x) - psi)


def actualizar_memoria(dist, edad, dx, dy, psi, lecturas, cfg):
    """dist y edad: 12 sectores fijos a la arena; el sector j mira hacia el rumbo 30°·j.
    dx, dy: desplazamiento del eje de giro en este paso. psi: rumbo actual.
    lecturas: [(corrimiento de sector, distancia referida al eje de giro)]; sin servo es una sola, al frente."""
    dist = [max(0.0, x - (dx * math.cos(math.radians(30 * j)) + dy * math.sin(math.radians(30 * j)))) if e < cfg.edad_max else x
            for j, (x, e) in enumerate(zip(dist, edad))]
    edad = [min(e + 1, cfg.edad_max) for e in edad]
    dist = [x if e < cfg.edad_max else cfg.alcance for x, e in zip(dist, edad)]   # vencidas: "sin dato"
    h = round(psi / cfg.grilla) % 12                 # sector al que apunta el sonar
    for corrimiento, lectura in lecturas:
        dist[(h + corrimiento) % 12], edad[(h + corrimiento) % 12] = lectura, 0
    return dist, edad, h


def vista_del_robot(dist, edad, h):
    """Rota los sectores para que el 0 sea el frente. Es lo que usan la observación y la máscara."""
    return dist[h:] + dist[:h], edad[h:] + edad[:h]


def armar_observacion(d, theta, edad_pose, dist, edad, bump_izq, bump_der, accion_previa, cfg):
    """Los 36 valores que ve la red. dist, edad: vista del robot. accion_previa: 0 a 4, o -1 al empezar."""
    o = [2 * min(d / cfg.diag, 1.0) - 1, math.sin(theta), math.cos(theta), 1.0 if edad_pose == 0 else -1.0,
         2 * min(edad_pose, cfg.edad_obj_max) / cfg.edad_obj_max - 1]
    o += [2 * min(max(x / cfg.alcance, 0.0), 1.0) - 1 for x in dist]
    o += [2 * e / cfg.edad_max - 1 for e in edad]
    o += [1.0 if bump_izq else -1.0, 1.0 if bump_der else -1.0]
    o += [1.0 if accion_previa == i else 0.0 for i in range(5)]
    return o


class EntornoRef(SimRef):
    """Robot de referencia completo: simulador + estimador + memoria + observación + máscara."""

    def iniciar(self, obj_medido, zn, zu):
        K = self.K
        self.hs, self.h1 = self.cfg.hardware.nivel == "HS", self.cfg.hardware.nivel == "H1"
        lect, _, cam = self.sensar(zn, zu, self.hs)         # al empezar siempre hay pose
        self.est, self.edad_pose, self.obj_medido = list(cam), 0, obj_medido
        self.dist, self.edad = [K.alcance] * 12, [K.edad_max] * 12
        self.accion_previa, self.re_seguidos, self.bump = -1, 0, (False, False)
        self._memorizar(0.0, 0.0, lect, primera=True)
        return self._salida()

    def _memorizar(self, dx, dy, lect, primera=False):
        K = self.K
        pares = [(0, lect[0] + K.sonar_al_eje)] + ([(1, lect[1] + K.sonar_al_eje), (-1, lect[2] + K.sonar_al_eje)] if self.hs else [])
        if primera:   # al empezar no hay nada que envejecer
            self.h = round(self.est[2] / K.grilla) % 12
            for c, l in pares:
                self.dist[(self.h + c) % 12], self.edad[(self.h + c) % 12] = l, 0
        else:
            self.dist, self.edad, self.h = actualizar_memoria(self.dist, self.edad, dx, dy, self.est[2], pares, K)
        self.s_frente = lect[0]

    def paso(self, a, zn, zu):
        xe, ye, pe = self.est
        contacto, bl, br = self.mover(a, pe, zn, zu)
        lect, cam, _ = self.sensar(zn, zu, self.hs)
        x, y, psi, self.edad_pose = actualizar_pose(xe, ye, pe, self.edad_pose, a, cam, self.K)
        self.est = [x, y, psi]
        self._memorizar(x - xe, y - ye, lect)
        self.bump = (bl, br) if self.h1 else (False, False)
        self.re_seguidos = self.re_seguidos + 1 if a == RE else 0
        self.accion_previa = a
        return self._salida() + (contacto,)

    def _salida(self):
        K = self.K
        d, theta = objetivo(*self.est, *self.obj_medido)
        vd, ve = vista_del_robot(self.dist, self.edad, self.h)
        obs = armar_observacion(d, theta, self.edad_pose, vd, ve, *self.bump, self.accion_previa, K)
        m_avz = mascara_avanzada(self.s_frente, vd, ve, *self.bump, theta, self.edad_pose, self.re_seguidos, K)
        return obs, m_avz, mascara_simple(self.s_frente, self.re_seguidos, K)


# %% [markdown]
# ### 5.2 Entorno en lote
#
# Un paso de decisión: mover, medir (sonar y cámara), estimar la pose, actualizar la memoria, calcular la
# recompensa y el fin de episodio, y armar la observación y la máscara del paso siguiente.
#
# $$r_t = w_p\,\frac{d_{t-1}-d_t}{\Delta s_{max}} - w_s\,\max\!\left(0,\,1-\frac{s_{frente}}{d_{seg}}\right) - c_t\,\tau(a_t) + R_{obj} - R_{col}$$
#
# El progreso usa la distancia verdadera, que solo existe en el simulador: es información privilegiada
# para la recompensa, no para la política. El premio de llegada se escala de 1 a 0,5 según los pasos
# usados. La recompensa es la misma para todos los agentes.
#
# El entorno lleva él mismo la cuenta por episodio (retorno, largo, resultado y la suma de cada término
# de la recompensa) y comprueba en cada paso que la acción recibida estaba permitida por la máscara.

# %%
def mascara_lote(variante, s, dist, edad, bl, br, theta, edad_pose, re_seg, K, hombros=True, sonar=True):
    """Las máscaras de 5.1 para N entornos. hombros=False quita la regla 3; sonar=False quita las reglas 2 a 4."""
    N = s.shape[0]
    T = torch.ones(N, dtype=torch.bool, device=s.device)
    if variante == "ninguna":
        return torch.ones(N, 5, dtype=torch.bool, device=s.device)
    freno = (s < K.d_freno) if sonar else ~T
    re = freno & (re_seg < K.re_max)
    if variante == "simple":
        return torch.stack([~freno, ~freno, T, T, re], 1)
    obj_ok = edad_pose <= K.edad_obj_max
    av, al = ~freno, ~freno
    if hombros and sonar:
        for k in (1, 11):
            c = (edad[:, k] >= K.edad_max) | (dist[:, k] < despeje(k, K.ds[AV], K))
            av, al = av & ~c, al & ~c & ~(dist[:, k] < despeje(k, K.ds[AL], K))
        for k in (2, 10):
            c = (edad[:, k] < K.edad_max) & (dist[:, k] < despeje(k, K.ds[AV], K))
            av, al = av & ~c, al & ~c
    if sonar:
        al = al & ~(s < K.d_largo)
    poda = av & obj_ok
    alineado = theta.abs() <= K.theta_alineado
    m = torch.stack([av, al, ~(poda & (alineado | (theta <= 0))), ~(poda & (alineado | (theta > 0))), re], 1)
    m_bump = torch.stack([~T, ~T, ~(bl & ~br), ~(br & ~bl), re_seg < K.re_max], 1)
    m = torch.where((bl | br)[:, None], m_bump, m)
    vacia = ~m.any(1)
    lado = torch.where(obj_ok & (theta < 0), GD, GI)
    m[vacia, lado[vacia]] = True
    return m


class EntornoLote(SimuladorLote):
    def __init__(self, cfg, banco, n_envs, device, semilla, modo="entrenamiento", dtype=torch.float32,
                 ablacion=None, grabar=False):
        super().__init__(cfg, banco, n_envs, device, semilla, modo, dtype)
        assert ablacion in (None, "sin_hombros", "sin_sonar", "sin_rumbo")
        self.variante, self.abl, self.grabar = cfg.mascara.variante, ablacion, grabar
        N, f, e = n_envs, dict(dtype=dtype, device=self.dev), dict(dtype=torch.long, device=self.dev)
        self.est, self.obj_med = torch.zeros(N, 3, **f), torch.zeros(N, 2, **f)
        self.edad_pose, self.h = torch.zeros(N, **e), torch.zeros(N, **e)
        self.m_dist, self.m_edad = torch.zeros(N, 12, **f), torch.zeros(N, 12, **e)
        self.s_frente, self.d_prev = torch.zeros(N, **f), torch.zeros(N, **f)
        self.bl = torch.zeros(N, dtype=torch.bool, device=self.dev)
        self.br = self.bl.clone()
        self.acc_prev, self.re_seg, self.cont_seg = torch.full((N,), -1, **e), torch.zeros(N, **e), torch.zeros(N, **e)
        self.activo = torch.ones(N, dtype=torch.bool, device=self.dev)
        ang = torch.arange(12, **f) * (2 * math.pi / 12)
        self.cosJ, self.sinJ, self.ar12 = torch.cos(ang), torch.sin(ang), torch.arange(12, device=self.dev)
        self.tau_t = torch.tensor(self.K.tau, **f)
        # cuenta por episodio
        self.ep_ret, self.ep_tau, self.ep_dist = torch.zeros(N, **f), torch.zeros(N, **f), torch.zeros(N, **f)
        self.ep_term = torch.zeros(N, 5, **f)
        self.ep_len, self.ep_giros, self.ep_cont, self.ep_riesgo = (torch.zeros(N, **e) for _ in range(4))
        self.fin = {k: torch.full((N,), -1, **e) for k in ("resultado", "pasos", "giros", "contactos", "riesgosas")}
        self.fin.update({k: torch.zeros(N, **f) for k in ("retorno", "tau", "distancia")})
        self.traza = []
        self._vaciar()

    def _vaciar(self):
        self.st = {"ret": [], "len": [], "res": [], "term": torch.zeros(5, dtype=self.dtype, device=self.dev),
                   "acc": torch.zeros(5, dtype=torch.long, device=self.dev), "bloq": torch.zeros(5, dtype=torch.long, device=self.dev),
                   "riesgo": torch.zeros((), dtype=torch.long, device=self.dev), "viol": torch.zeros((), dtype=torch.long, device=self.dev), "pasos": 0}

    def vaciar_estadisticas(self):
        """Devuelve lo acumulado desde la última llamada (episodios terminados y conteos por paso) y lo borra."""
        st = self.st
        junta = lambda xs: torch.cat(xs).cpu().numpy() if xs else np.zeros(0)
        r = {"ret": junta(st["ret"]), "len": junta(st["len"]), "res": junta(st["res"]), "term": st["term"].cpu().numpy(),
             "acc": st["acc"].cpu().numpy(), "bloq": st["bloq"].cpu().numpy(), "riesgo": int(st["riesgo"]),
             "viol": int(st["viol"]), "pasos": st["pasos"]}
        self._vaciar()
        return r

    # --- inicio de episodio ---
    def _iniciar(self, idx):
        K = self.K
        self.cargar(idx)
        zn, zu = self._ruido(idx.numel())
        s, cam, _ = self.sensar(idx, zn, zu)
        if self.abl == "sin_sonar":
            s = torch.full_like(s, K.alc_max)
        self.est[idx], self.edad_pose[idx] = cam, 0           # al empezar siempre hay pose
        self._inicial = (s, cam)
        self.obj_med[idx] = self.centro + (self.obj[idx] - self.centro) * (1 + self.ep["esc"][idx, None]) + self.ep["sig_xy"][idx, None] * zn[:, 8:10]
        self.m_dist[idx], self.m_edad[idx] = K.alcance, K.edad_max
        self._insertar(idx, s)
        self.d_prev[idx] = (self.pos[idx] - self.obj[idx]).norm(dim=1)
        self.bl[idx], self.br[idx] = False, False
        self.acc_prev[idx], self.re_seg[idx], self.cont_seg[idx] = -1, 0, 0
        self.ep_ret[idx], self.ep_tau[idx], self.ep_dist[idx], self.ep_term[idx] = 0, 0, 0, 0
        self.ep_len[idx], self.ep_giros[idx], self.ep_cont[idx], self.ep_riesgo[idx] = 0, 0, 0, 0

    def _insertar(self, idx, s):
        """Guarda las lecturas de este paso en el sector al que apunta el sonar (y los vecinos, con servo)."""
        h = torch.round(self.est[idx, 2] / self.K.grilla).long() % 12
        self.h[idx] = h
        for col, corr in (((0, 0), (1, 1), (2, -1)) if self.hw == "HS" else ((0, 0),)):
            self.m_dist[idx, (h + corr) % 12] = s[:, col] + self.K.sonar_al_eje
            self.m_edad[idx, (h + corr) % 12] = 0
        self.s_frente[idx] = s[:, 0]

    def reset(self):
        self._iniciar(self.ar)
        if self.modo == "entrenamiento" and self.cfg.episodio.desfase_inicial:
            # el primer episodio arranca con pasos ya consumidos, para que no venzan todos juntos
            self.t = (self._u(self.N) * self.K.pasos_max).long()
        self.activo[:] = True
        obs = self._observar()
        self._grabar(torch.full((self.N,), -1, dtype=torch.long, device=self.dev), *self._inicial, self.activo, obs)
        return obs

    # --- observación y máscaras (no cambia el estado, salvo guardar las máscaras) ---
    def _objetivo(self):
        d = self.obj_med - self.est[:, :2]
        return d.norm(dim=1), t_envolver(torch.atan2(d[:, 1], d[:, 0]) - self.est[:, 2])

    def _observar(self):
        K = self.K
        idx = (self.h[:, None] + self.ar12[None, :]) % 12
        vd, ve = self.m_dist.gather(1, idx), self.m_edad.gather(1, idx)
        d, theta = self._objetivo()
        uno = torch.ones_like(d)
        obs = torch.cat([
            (2 * (d / K.diag).clamp(max=1.0) - 1)[:, None], torch.sin(theta)[:, None], torch.cos(theta)[:, None],
            torch.where(self.edad_pose == 0, uno, -uno)[:, None],
            (2 * self.edad_pose.clamp(max=K.edad_obj_max).to(self.dtype) / K.edad_obj_max - 1)[:, None],
            2 * (vd / K.alcance).clamp(0.0, 1.0) - 1, 2 * ve.to(self.dtype) / K.edad_max - 1,
            torch.where(self.bl, uno, -uno)[:, None], torch.where(self.br, uno, -uno)[:, None],
            (self.acc_prev[:, None] == self.ar12[None, :5]).to(self.dtype)], 1)
        arg = (self.s_frente, vd, ve, self.bl, self.br, theta, self.edad_pose, self.re_seg, K)
        self.mask_avz = mascara_lote("avanzada", *arg)
        if self.variante == "avanzada" and self.abl in (None, "sin_rumbo"):
            self.mask_agente = self.mask_avz
        else:
            self.mask_agente = mascara_lote(self.variante, *arg, hombros=self.abl != "sin_hombros", sonar=self.abl != "sin_sonar")
        return obs

    def _grabar(self, a, s, cam, rec, obs):
        if self.grabar:
            c = lambda x: None if x is None else x.detach().cpu().clone()
            self.traza.append({"a": c(a), "s": c(s), "cam": c(cam), "rec": c(rec), "obs": c(obs), "est": c(self.est),
                               "edad_pose": c(self.edad_pose), "m_dist": c(self.m_dist), "m_edad": c(self.m_edad),
                               "mask": c(self.mask_agente), "pos": c(self.pos), "psi": c(self.psi), "activo": c(self.activo)})

    # --- un paso de decisión ---
    @torch.no_grad()
    def step(self, a):
        K, R, N = self.K, self.cfg.recompensa, self.N
        a = torch.as_tensor(a, device=self.dev).long().clone()   # copia: no se comparte memoria con el buffer de SB3
        permitida = self.mask_agente.gather(1, a[:, None])[:, 0]
        riesgosa = ~self.mask_avz.gather(1, a[:, None])[:, 0]
        self.st["viol"] += (~permitida).sum()
        self.st["riesgo"] += riesgosa.sum()
        self.st["acc"] += torch.bincount(a, minlength=5)
        self.st["bloq"] += (~self.mask_agente).sum(0)
        self.st["pasos"] += N

        # mover y medir
        zn, zu = self._ruido(N)
        xe, ye, pe = self.est.unbind(1)
        contacto, bl, br, recorrido, pedido = self.mover(a, pe, zn, zu)
        s, cam, rec = self.sensar(slice(None), zn, zu)
        if self.abl == "sin_sonar":
            s = torch.full_like(s, K.alc_max)
        if self.hw != "H1":
            bl, br = torch.zeros_like(bl), torch.zeros_like(br)

        # estimador de pose: la de la cámara si llegó; si no, el movimiento nominal
        es_giro = (a == GI) | (a == GD)
        ds_nom = self.ds_t[a]
        p_nom = torch.where(es_giro, t_envolver(pe + pedido), pe)
        nominal = torch.stack([xe + ds_nom * torch.cos(pe), ye + ds_nom * torch.sin(pe), p_nom], 1)
        est = torch.where(rec[:, None], cam, nominal)
        if self.abl == "sin_rumbo":           # ablación: el robot no usa el rumbo de la cámara
            est = torch.cat([est[:, :2], p_nom[:, None]], 1)
        self.edad_pose = torch.where(rec, torch.zeros_like(self.edad_pose), self.edad_pose + 1)
        dxy = est[:, :2] - self.est[:, :2]
        self.est = est

        # memoria por sectores: avanzar corre las distancias; todo envejece un paso
        proj = dxy[:, 0:1] * self.cosJ[None, :] + dxy[:, 1:2] * self.sinJ[None, :]
        self.m_dist = torch.where(self.m_edad < K.edad_max, (self.m_dist - proj).clamp(min=0.0), self.m_dist)
        self.m_edad = (self.m_edad + 1).clamp(max=K.edad_max)
        self.m_dist = torch.where(self.m_edad < K.edad_max, self.m_dist, torch.full_like(self.m_dist, K.alcance))
        self._insertar(self.ar, s)

        # fin de episodio
        d_real = (self.pos - self.obj).norm(dim=1)
        d_est, _ = self._objetivo()
        declara = rec & (d_est <= K.d_llegada)
        if self.hw == "H1":                   # con paragolpes un contacto no termina; termina si dura demasiado
            self.cont_seg = torch.where(contacto, self.cont_seg + 1, torch.zeros_like(self.cont_seg))
            choque = self.cont_seg > K.contacto_max
            r_col = -R.R_contacto * contacto.to(self.dtype)
        else:
            choque = contacto
            r_col = -R.R_col * contacto.to(self.dtype)
        exito = declara & (d_real <= K.d_exito) & ~choque
        falsa = declara & ~exito & ~choque
        tiempo = (self.t >= K.pasos_max) & ~(choque | exito | falsa)
        done = choque | exito | falsa | tiempo
        res = torch.where(exito, EXITO, torch.where(choque, CHOQUE, torch.where(falsa, FALSA, TIEMPO)))

        # recompensa, término por término
        terminos = torch.stack([
            R.w_p * (self.d_prev - d_real) / R.ds_max_m,
            -R.w_s * (1.0 - self.s_frente / R.d_seg_m).clamp(min=0.0),
            -R.c_t * self.tau_t[a],
            R.R_obj * (1.0 - 0.5 * self.t.to(self.dtype) / K.pasos_max) * exito.to(self.dtype),
            r_col], 1)
        rew = terminos.sum(1)

        self.d_prev, self.bl, self.br = d_real, bl, br
        self.re_seg = torch.where(a == RE, self.re_seg + 1, torch.zeros_like(self.re_seg))
        self.acc_prev = a
        self.ep_ret += rew; self.ep_term += terminos; self.ep_tau += self.tau_t[a]; self.ep_dist += recorrido
        self.ep_len += 1; self.ep_giros += es_giro.long(); self.ep_cont += contacto.long(); self.ep_riesgo += riesgosa.long()

        obs_terminal = None
        if self.modo == "fijo":               # un solo episodio por entorno: se anota y se deja de contar
            nuevo = done & self.activo
            for k, v in (("resultado", res), ("pasos", self.ep_len), ("giros", self.ep_giros), ("contactos", self.ep_cont),
                         ("riesgosas", self.ep_riesgo), ("retorno", self.ep_ret), ("tau", self.ep_tau), ("distancia", self.ep_dist)):
                self.fin[k] = torch.where(nuevo, v, self.fin[k])
            activo_antes = self.activo
            self.activo = self.activo & ~done
            obs = self._observar()
            if self.grabar:
                self.activo, activo_ahora = activo_antes, self.activo
                self._grabar(a, s, cam, rec, obs)
                self.activo = activo_ahora
        else:                                 # entrenamiento: se anota el episodio y el entorno se reinicia solo
            if done.any():
                idx = done.nonzero()[:, 0]
                self.st["ret"].append(self.ep_ret[idx]); self.st["len"].append(self.ep_len[idx]); self.st["res"].append(res[idx])
                self.st["term"] += self.ep_term[idx].sum(0)
                if tiempo.any():
                    obs_terminal = self._observar()    # última observación del episodio truncado
                self._iniciar(idx)
            obs = self._observar()
        return obs, rew, done, tiempo, obs_terminal

    def resultados(self):
        """Modo fijo: una fila por episodio."""
        B = self.banco
        r = {k: v.cpu().numpy() for k, v in self.fin.items()}
        r["mapa"], r["tipo"], r["camino"] = self.mapa.cpu().numpy(), B.tipo[self.mapa].cpu().numpy(), B.camino[self.mapa].cpu().numpy()
        return r


def correr_episodios(env, politica):
    """Corre un episodio por entorno (modo fijo) con politica(obs, mascara) -> acciones."""
    obs = env.reset()
    while bool(env.activo.any()):
        obs = env.step(politica(obs, env.mask_agente))[0]
    return env.resultados()


# %% [markdown]
# ### 5.3 Políticas y adaptador para Stable-Baselines3
#
# - **Aleatoria**: elige al azar entre las acciones que la máscara permite.
# - **Heurística**: una regla escrita a mano. Gira hacia el objetivo, mira los dos hombros del rumbo al
#   que quiere avanzar, avanza, y si queda bloqueada rodea hacia el lado con más lugar.
# - **Actor**: la red entrenada, calculada a mano desde sus pesos (3 matrices y 3 sesgos). Permite evaluar
#   sin cargar el checkpoint de SB3, que es un archivo que ejecuta código al abrirse.
#
# El adaptador presenta el entorno en lote como un entorno vectorizado de SB3. `MaskablePPO` pide las
# máscaras con `env_method("action_masks")`; el adaptador contesta con las N máscaras de una vez. Cuando
# un episodio se trunca por tiempo, la última observación va en `infos` con la marca
# `TimeLimit.truncated`, que es lo que SB3 usa para calcular el valor del estado final.

# %%
def pol_aleatoria(semilla, device):
    g = torch.Generator(device=device)
    g.manual_seed(int(semilla))
    return lambda obs, mask: torch.multinomial(mask.to(torch.float32), 1, generator=g)[:, 0]


class PolHeuristica:
    def __init__(self, K):
        self.K, self.t_rel, self.desvio, self.lado = K, None, None, None

    def __call__(self, obs, mask):
        K, N, dev = self.K, obs.shape[0], obs.device
        ar = torch.arange(N, device=dev)
        if self.t_rel is None or self.t_rel.shape[0] != N:
            self.t_rel, self.desvio, self.lado = (torch.zeros(N, dtype=torch.long, device=dev) for _ in range(3))
        previa = obs[:, 31:36]
        self.desvio = torch.where(previa.sum(1) == 0, torch.zeros_like(self.desvio), self.desvio)        # episodio nuevo
        self.t_rel = self.t_rel - (previa[:, GI] > 0.5).long() + (previa[:, GD] > 0.5).long()            # el rumbo buscado, visto desde el robot
        self.desvio = (self.desvio - ((previa[:, AV] > 0.5) | (previa[:, AL] > 0.5)).long()).clamp(min=0)
        theta = torch.atan2(obs[:, 1], obs[:, 2])
        dist, vencida = obs[:, 5:17], obs[:, 17:29] > 1 - 1e-6
        t = torch.where(self.desvio > 0, self.t_rel, torch.round(theta / K.grilla).long())
        t = (t + 6) % 12 - 6                                                                             # a [-6, 5]
        # 1) mirar los hombros del rumbo buscado
        q1, q2 = (t + 1 + 6) % 12 - 6, (t - 1 + 6) % 12 - 6
        f1, f2 = vencida[ar, q1 % 12] & (q1 != 0), vencida[ar, q2 % 12] & (q2 != 0)
        q = torch.where(f1 & f2, torch.where(q1.abs() <= q2.abs(), q1, q2), torch.where(f1, q1, q2))
        mirar = f1 | f2
        # 2) girar hacia el rumbo buscado; 3) avanzar; 4) si está bloqueada, rodear
        bloqueada = ~mirar & (t == 0) & ~mask[:, AV]
        empieza = bloqueada & (self.desvio == 0)
        mas_lugar_izq = dist[:, 2] + dist[:, 3] >= dist[:, 10] + dist[:, 9]
        self.lado = torch.where(empieza, torch.where(mas_lugar_izq, 1, -1), self.lado)
        self.t_rel = torch.where(bloqueada, self.lado * torch.where(empieza, 2, 1), self.t_rel)
        self.desvio = torch.where(bloqueada, torch.full_like(self.desvio, 3), self.desvio)
        hacia = torch.where(mirar, q, torch.where(bloqueada, self.lado, t))
        a = torch.where(hacia > 0, GI, GD)
        a = torch.where(~mirar & (t == 0) & mask[:, AV], torch.where(mask[:, AL], AL, AV), a)
        # si la máscara no deja, la primera permitida de una lista fija
        ok = mask[ar, a]
        for alt in (GI, GD, AV, RE, AL):
            a = torch.where(ok, a, torch.full_like(a, alt))
            ok = mask[ar, a]
        return a


def actor_logits_numpy(pesos, obs):
    """La red del actor en numpy float32: 36 -> 64 -> 64 -> 5, con tanh. Es la misma cuenta que el C del firmware."""
    x = np.asarray(obs, np.float32)
    h1 = np.tanh(x @ pesos["W1"].T + pesos["b1"])
    h2 = np.tanh(h1 @ pesos["W2"].T + pesos["b2"])
    return h2 @ pesos["W3"].T + pesos["b3"]


def pol_actor(pesos, device, dtype=torch.float32):
    """Política determinista: la acción permitida con el logit más alto."""
    W = {k: torch.as_tensor(v, dtype=dtype, device=device) for k, v in pesos.items()}

    def logits(obs):
        h = torch.tanh(obs.to(dtype) @ W["W1"].T + W["b1"])
        return torch.tanh(h @ W["W2"].T + W["b2"]) @ W["W3"].T + W["b3"]

    f = lambda obs, mask: logits(obs).masked_fill(~mask, -math.inf).argmax(1)
    f.logits = logits
    return f


if ENTRENA:
    def extraer_actor(model):
        """Las 3 matrices y los 3 sesgos del actor de SB3, como arreglos float32."""
        p = model.policy
        capas = (p.mlp_extractor.policy_net[0], p.mlp_extractor.policy_net[2], p.action_net)
        r = {}
        for i, capa in enumerate(capas, 1):
            r[f"W{i}"] = capa.weight.detach().cpu().numpy().astype(np.float32).copy()
            r[f"b{i}"] = capa.bias.detach().cpu().numpy().astype(np.float32).copy()
        return r

    class VecEnvRobot(VecEnv):
        """Presenta un EntornoLote como entorno vectorizado de SB3."""

        def __init__(self, nucleo):
            self.nucleo = nucleo
            super().__init__(nucleo.N, spaces.Box(-1.0, 1.0, (36,), np.float32), spaces.Discrete(5))

        def reset(self):
            return self.nucleo.reset().cpu().numpy().astype(np.float32)

        def step_async(self, actions):
            self._acciones = actions

        def step_wait(self):
            obs, rew, done, trunc, obs_term = self.nucleo.step(self._acciones)
            infos = [{} for _ in range(self.num_envs)]
            if obs_term is not None:
                obs_term = obs_term.cpu().numpy().astype(np.float32)
                for i in trunc.nonzero()[:, 0].tolist():
                    infos[i] = {"terminal_observation": obs_term[i], "TimeLimit.truncated": True}
            return (obs.cpu().numpy().astype(np.float32), rew.cpu().numpy().astype(np.float32), done.cpu().numpy(), infos)

        def action_masks(self):
            return self.nucleo.mask_agente.cpu().numpy()

        def env_method(self, method_name, *args, indices=None, **kwargs):
            if method_name == "action_masks":
                return self.action_masks()          # las N máscaras de una vez: [N, 5]
            raise AttributeError(method_name)

        def get_attr(self, attr_name, indices=None):
            if attr_name == "render_mode":
                return [None] * self.num_envs
            if attr_name == "action_masks":
                return [self.action_masks] * self.num_envs
            raise AttributeError(attr_name)

        def set_attr(self, attr_name, value, indices=None):
            raise AttributeError(attr_name)

        def env_is_wrapped(self, wrapper_class, indices=None):
            return [False] * self.num_envs

        def close(self):
            pass

# %% [markdown]
# ## 6. Pruebas del entorno
#
# Incluye la "prueba del primer día" del plan: un entorno mínimo que comprueba el contrato con
# `MaskablePPO` (máscaras, acciones prohibidas y valor del estado final de un episodio truncado).

# %%
if ENTRENA and not SOLO_ENTRENAR:
    print("Pruebas del entorno")

    # 6.1 Referencia contra lote: observación, pose estimada y máscaras, paso a paso
    def _comparar_entorno(nivel_hw, pasos=60):
        cfg = congelar(fusionar(descongelar(CFG), {"hardware": {"nivel": nivel_hw}}))
        B = banco_a_tensores(BANCO_PRUEBA, "cpu", torch.float64)
        env = EntornoLote(cfg, B, B.n, "cpu", semilla=21, modo="fijo", dtype=torch.float64)
        obs = env.reset()
        zn, zu = env.ult_ruido
        refs, sal = [], []
        for i in range(B.n):
            r = EntornoRef(cfg, B.seg[i].tolist(), B.circ[i].tolist(), {p: env.ep[p][i].item() for p in env.PARAMS_EP},
                           *B.pos[i].tolist(), B.psi[i].item())
            sal.append(r.iniciar(env.obj_med[i].tolist(), zn[i].tolist(), zu[i].tolist()))
            refs.append(r)
        pol, vivos, dif, n = pol_aleatoria(4, "cpu"), [True] * B.n, 0.0, 0
        simple = lambda: mascara_lote("simple", env.s_frente, None, None, env.bl, env.br, None, None, env.re_seg, env.K)
        for paso in range(pasos + 1):
            m_simple = simple()
            for i in range(B.n):
                if vivos[i]:
                    o_r, m_r, ms_r = sal[i][:3]
                    dif = max(dif, max(abs(x - y) for x, y in zip(o_r, obs[i].tolist())),
                              max(abs(x - y) for x, y in zip(refs[i].est[:2], env.est[i, :2].tolist())))
                    assert m_r == env.mask_avz[i].tolist(), f"máscara avanzada distinta (entorno {i}, paso {paso})"
                    assert ms_r == m_simple[i].tolist(), f"máscara simple distinta (entorno {i}, paso {paso})"
                    n += 1
            a = pol(obs, env.mask_avz)
            obs = env.step(a)[0]
            zn, zu = env.ult_ruido
            for i in range(B.n):
                if vivos[i]:
                    sal[i] = refs[i].paso(a[i].item(), zn[i].tolist(), zu[i].tolist())
                    vivos[i] = bool(env.activo[i])      # se compara mientras dure el episodio del entorno en lote
        return dif, n
    for hw in ("H0", "H1", "HS"):
        dif, n = _comparar_entorno(hw)
        registrar_prueba(6, f"Referencia y lote dan la misma observación y las mismas máscaras ({hw})", dif < 1e-9,
                         f"{n} pasos comparados, diferencia máxima {dif:.1e}")

    # 6.2 Máscara: nunca vacía en estados al azar, y la versión en lote coincide con la escalar
    n_est = CFG.pruebas.estados_mascara
    g = torch.Generator().manual_seed(0)
    r_ = lambda *f: torch.rand(*f, generator=g, dtype=torch.float64)
    s_, dist_, edad_ = r_(n_est) * 1.6, r_(n_est, 12) * 1.7, torch.randint(0, K_.edad_max + 1, (n_est, 12), generator=g)
    bl_, br_ = r_(n_est) < 0.1, r_(n_est) < 0.1
    th_, ep_, re_ = (r_(n_est) * 2 - 1) * math.pi, torch.randint(0, 14, (n_est,), generator=g), torch.randint(0, 4, (n_est,), generator=g)
    arg_ = (s_, dist_, edad_, bl_, br_, th_, ep_, re_, K_)
    masc = {v: mascara_lote(v, *arg_) for v in ("ninguna", "simple", "avanzada")}
    masc["sin_hombros"], masc["sin_sonar"] = mascara_lote("avanzada", *arg_, hombros=False), mascara_lote("avanzada", *arg_, sonar=False)
    registrar_prueba(6, f"La máscara nunca queda vacía en {n_est:,} estados al azar (5 variantes)",
                     all(bool(m.any(1).all()) for m in masc.values()))
    iguales = all(mascara_avanzada(s_[i].item(), dist_[i].tolist(), edad_[i].tolist(), bl_[i].item(), br_[i].item(), th_[i].item(),
                                   ep_[i].item(), re_[i].item(), K_) == masc["avanzada"][i].tolist() for i in range(20_000))
    registrar_prueba(6, "La máscara avanzada en lote coincide con la escalar en 20.000 estados", iguales)
    print("     Despejes de la regla 3 (m): ±30° corto %.3f, ±30° largo %.3f, ±60° corto %.3f" %
          (despeje(1, K_.ds[AV], K_), despeje(1, K_.ds[AL], K_), despeje(2, K_.ds[AV], K_)))

    # 6.3 Estimador y memoria con ruido cero, con y sin pasos sin pose
    cfg0 = congelar(fusionar(descongelar(CFG), {"aleatorizacion": {"escala": 0.0}}))
    B = banco_a_tensores(BANCO_PRUEBA, "cpu", torch.float64)
    env = EntornoLote(cfg0, B, B.n, "cpu", semilla=2, modo="fijo", dtype=torch.float64)
    obs = env.reset()
    env.ep["p_sin"][:] = 0.3              # se pierde el 30 % de las poses
    pol, dif, sin_pose = pol_aleatoria(9, "cpu"), 0.0, 0
    for _ in range(80):
        obs = env.step(pol(obs, env.mask_agente))[0]
        d_est, th_est = env._objetivo()
        v = env.obj - env.pos
        e = torch.maximum((d_est - v.norm(dim=1)).abs(), t_envolver(th_est - (torch.atan2(v[:, 1], v[:, 0]) - env.psi)).abs())
        dif = max(dif, e[env.activo].max().item() if env.activo.any() else 0.0)
        sin_pose += int((env.edad_pose > 0)[env.activo].sum())
    registrar_prueba(6, "Con ruido cero, la distancia y el ángulo estimados coinciden con los verdaderos", dif < 1e-9,
                     f"{sin_pose} pasos sin pose incluidos, diferencia máxima {dif:.1e}")

    env = EntornoLote(cfg0, B, B.n, "cpu", semilla=2, modo="fijo", dtype=torch.float64)
    env.reset()
    hist = []
    for _ in range(12):                   # una vuelta completa de giros a la izquierda
        env.step(torch.full((B.n,), GI))
        hist.append((env.h.clone(), env.s_frente.clone()))
    ok = True
    for edad_esperada, (h, s) in enumerate(reversed(hist[-K_.edad_max:])):
        ok &= bool((env.m_edad[env.ar, h] == edad_esperada).all()) and bool(((env.m_dist[env.ar, h] - (s + K_.sonar_al_eje)).abs() < 1e-12).all())
    ok &= bool(((env.m_edad < K_.edad_max).sum(1) == K_.edad_max).all())
    registrar_prueba(6, "Después de una vuelta de giros, cada lectura está en el sector donde se tomó", ok)

    # 6.4 Invariantes con toda la aleatorización, en los tres niveles de hardware
    for hw in ("H0", "H1", "HS"):
        cfg = congelar(fusionar(descongelar(CFG), {"hardware": {"nivel": hw}, "aleatorizacion": {"escala": 2.0}}))
        Bt = banco_a_tensores(BANCO_PRUEBA, "cpu", niveles=[[0], [1], [2], [3], [4, 5]])
        env = EntornoLote(cfg, Bt, 512, "cpu", semilla=3)
        env.nivel = 4
        obs, pol = env.reset(), pol_aleatoria(1, "cpu")
        rango, vacia, holgura = 0.0, False, math.inf
        for _ in range(200):
            obs = env.step(pol(obs, env.mask_agente))[0]
            rango = max(rango, obs.abs().max().item())
            vacia |= not bool(env.mask_agente.any(1).all())
            holgura = min(holgura, (dist_obst_lote(env.pos[:, None, :], env.seg, env.circ)[0][:, 0] - env.ep["radio"]).min().item())
        st = env.vaciar_estadisticas()
        registrar_prueba(6, f"Invariantes en {hw}: observación en [−1, 1], máscara nunca vacía, ninguna acción prohibida, robot fuera de los obstáculos",
                         rango <= 1 + 1e-6 and not vacia and st["viol"] == 0 and holgura >= -1e-5 and bool(torch.isfinite(obs).all()),
                         f"{st['pasos']:,} pasos, {len(st['ret']):,} episodios, |obs| máx {rango:.3f}")

    # 6.5 Contrato con SB3 (prueba del primer día): entorno mínimo de 5 acciones
    class VecEnvJuguete(VecEnv):
        """Episodios de 8 pasos que siempre terminan truncados. La máscara deja 2 de las 5 acciones; una sola da recompensa."""

        def __init__(self, n=16, largo=8):
            self.n, self.largo, self.t, self.prohibidas, self.truncados = n, largo, np.zeros(n, int), 0, 0
            super().__init__(n, spaces.Box(0.0, 1.0, (largo + 1,), np.float32), spaces.Discrete(5))

        def _obs(self):
            o = np.zeros((self.n, self.largo + 1), np.float32)
            o[np.arange(self.n), self.t] = 1
            return o

        def action_masks(self):
            m = np.zeros((self.n, 5), bool)
            m[np.arange(self.n), self.t % 5] = True
            m[np.arange(self.n), (self.t + 2) % 5] = True
            return m

        def reset(self):
            self.t[:] = 0
            return self._obs()

        def step_async(self, actions):
            self._a = actions

        def step_wait(self):
            self.prohibidas += int((~self.action_masks()[np.arange(self.n), self._a]).sum())
            rew = (self._a == self.t % 5).astype(np.float32)
            self.t += 1
            done, infos = self.t >= self.largo, [{} for _ in range(self.n)]
            if done.any():
                final = self._obs()
                for i in np.nonzero(done)[0]:
                    infos[i] = {"terminal_observation": final[i], "TimeLimit.truncated": True}
                self.truncados += int(done.sum())
                self.t[done] = 0
            return self._obs(), rew, done, infos

        def env_method(self, method_name, *args, indices=None, **kwargs):
            return getattr(self, method_name)()

        def get_attr(self, attr_name, indices=None):
            if attr_name == "render_mode":
                return [None] * self.n
            return [getattr(self, attr_name)] * self.n

        def set_attr(self, *a, **k): pass
        def env_is_wrapped(self, wrapper_class, indices=None): return [False] * self.n
        def close(self): pass

    juguete = VecEnvJuguete()
    modelo = MaskablePPO("MlpPolicy", juguete, n_steps=32, batch_size=128, n_epochs=4, learning_rate=3e-3, seed=0, device="cpu", verbose=0)
    original, vistos = modelo.policy.predict_values, []

    def espia(obs):
        vistos.append(obs.detach().cpu().numpy())
        return original(obs)
    modelo.policy.predict_values = espia
    PASOS_JUGUETE = 16 * 32 * 30
    modelo.learn(PASOS_JUGUETE, log_interval=None)
    modelo.policy.predict_values = original
    finales = sum(int(v[:, juguete.largo].sum()) for v in vistos if v.shape[0] == 1)
    obs, total = juguete.reset(), 0.0
    for _ in range(juguete.largo):
        a, _ = modelo.predict(obs, action_masks=juguete.action_masks(), deterministic=True)
        juguete.step_async(a)
        obs, rew, _, _ = juguete.step_wait()
        total += rew.mean()
    registrar_prueba(6, "SB3: MaskablePPO nunca ejecuta una acción prohibida", juguete.prohibidas == 0, f"{PASOS_JUGUETE:,} pasos")
    registrar_prueba(6, "SB3: el valor de cada episodio truncado se calcula con la observación terminal",
                     finales > 0 and finales >= PASOS_JUGUETE // 8, f"{finales} evaluaciones del estado final")
    registrar_prueba(6, "SB3: el agente resuelve el entorno mínimo", total >= juguete.largo - 0.5, f"retorno {total:.2f} de {juguete.largo}")

    # 6.6 Adaptador: episodios truncados bien marcados y registro por episodio igual a un conteo independiente
    Bt = banco_a_tensores(BANCO_PRUEBA, "cpu", niveles=[[0], [1], [2], [3], [4, 5]])
    nucleo = EntornoLote(CFG, Bt, 64, "cpu", semilla=5)
    venv = VecEnvRobot(nucleo)
    obs, g = venv.reset(), np.random.default_rng(0)
    acum, retornos, truncados, marca_ok = np.zeros(64), [], 0, True
    for _ in range(400):
        m = venv.env_method("action_masks")
        a = np.array([g.choice(np.nonzero(fila)[0]) for fila in m])
        a = np.where(g.random(64) < 0.5, np.where(m[:, GI], GI, a), a)      # muchos giros: hay episodios que agotan el tiempo
        venv.step_async(a)
        obs, rew, done, infos = venv.step_wait()
        acum += rew
        for i in np.nonzero(done)[0]:
            retornos.append(acum[i]); acum[i] = 0
            if infos[i].get("TimeLimit.truncated"):
                truncados += 1
                marca_ok &= infos[i]["terminal_observation"].shape == (36,) and not np.array_equal(infos[i]["terminal_observation"], obs[i])
        marca_ok &= all(("terminal_observation" in infos[i]) <= bool(done[i]) for i in range(64))
    st = nucleo.vaciar_estadisticas()
    registrar_prueba(6, "Los episodios truncados llevan la observación terminal y la marca de truncado",
                     marca_ok and truncados == int((st["res"] == TIEMPO).sum()) and truncados > 0, f"{truncados} truncados")
    registrar_prueba(6, "El registro por episodio del entorno coincide con un conteo independiente",
                     len(retornos) == len(st["ret"]) and abs(sum(retornos) - st["ret"].sum()) < 1e-2 and st["viol"] == 0,
                     f"{len(retornos)} episodios, suma de retornos {sum(retornos):.2f} y {st['ret'].sum():.2f}")

# %% [markdown]
# ## 7. Mapas
#
# Genera los tres bancos desde sus semillas, valida que cada mapa tenga camino y comprueba el hash contra
# el que figura en la configuración. Los bancos de validación (120 mapas) y evaluación (600 mapas, 100
# por dificultad) son los mismos en `SMOKE` y en `FULL`; el de entrenamiento de `SMOKE` es más chico.

# %%
if ENTRENA:
    M_ = CFG.mapas
    DEV_MAPAS = "cuda" if torch.cuda.is_available() and DEVICE != "cpu" else "cpu"   # solo acelera; el resultado es el mismo
    t0 = time.time()
    por_tipo = lambda niveles, n: [(t, n // len(ts) + (1 if j < n % len(ts) else 0)) for ts in niveles for j, t in enumerate(ts)]
    BANCOS = {
        "entrenamiento": generar_banco(M_.semilla_entrenamiento, por_tipo(CFG.curriculum.tipos_por_nivel, M_.por_nivel_entrenamiento), M_, DEV_MAPAS),
        "validacion": generar_banco(M_.semilla_validacion, [(t, M_.por_tipo_validacion) for t in range(6)], M_, DEV_MAPAS),
        "evaluacion": generar_banco(M_.semilla_evaluacion, [(t, M_.por_tipo_evaluacion) for t in range(6)], M_, DEV_MAPAS),
    }
    print(f"Bancos generados en {time.time() - t0:.0f} s ({DEV_MAPAS})")
    HASHES = {k: hash_banco(b) for k, b in BANCOS.items()}
    for k, b in BANCOS.items():
        esperado = M_.hash[k]
        print(f"  {k:14s} {len(b['tipo']):6d} mapas   sha256 {HASHES[k]}")
        registrar_prueba(7, f"Hash del banco de {k}", (not esperado) or esperado == HASHES[k],
                         "coincide con la configuración" if esperado else "SIN HASH DECLARADO en la configuración: no se comprobó")
    BT_VAL, BT_EVAL = banco_a_tensores(BANCOS["validacion"], "cpu"), banco_a_tensores(BANCOS["evaluacion"], "cpu")

if ENTRENA and not SOLO_ENTRENAR:          # los procesos de entrenamiento no escriben archivos compartidos
    (RUN_DIR / "mapas_hash.json").write_text(json.dumps(HASHES, indent=1), encoding="utf-8")
    np.savez_compressed(RUN_DIR / "mapas_validacion.npz", **BANCOS["validacion"])
    np.savez_compressed(RUN_DIR / "mapas_evaluacion.npz", **BANCOS["evaluacion"])
    fig, ejes = plt.subplots(2, 6, figsize=(13, 3.6))
    nombres_tipo = ("vacía, objetivo cerca", "vacía", "1–2 obstáculos", "3–4 obstáculos", "5–6 obstáculos", "pared con hueco")
    for t in range(6):
        for fila in range(2):
            i = t * M_.por_tipo_evaluacion + fila
            dibujar_mapa(ejes[fila, t], BANCOS["evaluacion"], i, f"Tipo {t}: {nombres_tipo[t]}" if fila == 0 else None)
    fig.suptitle("Muestra del banco de evaluación: dos mapas de cada dificultad", fontsize=9)
    fig.tight_layout()
    fig.savefig(RUN_DIR / "figuras" / "P2_muestra_mapas.svg")
    plt.show()

# %% [markdown]
# ## 8. Líneas de base sin aprendizaje
#
# Cuatro políticas que no aprenden, sobre el banco de validación y el de evaluación: aleatoria, aleatoria
# con cada máscara y heurística. Dan la escala para leer el retorno y dicen cuánto resuelve la máscara
# sola. La validación y la evaluación corren siempre en CPU, para que los números se puedan repetir en
# cualquier máquina. Todos los agentes ven los mismos mapas y el mismo ruido.
#
# La política heurística tiene que resolver los niveles sin obstáculos; si no, hay un error en el entorno
# y no tiene sentido entrenar.

# %%
COLUMNAS_EVAL = ("banco", "exp", "agente", "semilla", "condicion", "mapa", "tipo", "resultado", "pasos", "retorno", "tau",
                 "giros", "distancia", "camino", "contactos", "riesgosas")
FILAS_EVAL = []


def evaluar(cfg, banco_t, politica, semilla, ablacion=None, grabar=False):
    """Un episodio por mapa del banco, en CPU. Devuelve una fila por episodio (y el entorno, si se graba)."""
    env = EntornoLote(cfg, banco_t, banco_t.n, "cpu", semilla, modo="fijo", ablacion=ablacion, grabar=grabar)
    r = correr_episodios(env, politica)
    return (r, env) if grabar else r


def anotar(r, banco, exp, agente, semilla, condicion="estandar"):
    for i in range(len(r["mapa"])):
        FILAS_EVAL.append((banco, exp, agente, semilla, condicion, int(r["mapa"][i]), int(r["tipo"][i]), int(r["resultado"][i]),
                           int(r["pasos"][i]), round(float(r["retorno"][i]), 4), round(float(r["tau"][i]), 1), int(r["giros"][i]),
                           round(float(r["distancia"][i]), 4), round(float(r["camino"][i]), 3), int(r["contactos"][i]), int(r["riesgosas"][i])))


def wilson(k, n, z=1.96):
    """Intervalo de Wilson al 95 % para k éxitos en n."""
    if n == 0:
        return 0.0, 0.0
    p, d = k / n, 1 + z * z / n
    c, m = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - m, c + m


def metricas(r):
    """Métricas de un conjunto de episodios (dict de arreglos)."""
    res, pasos = np.asarray(r["resultado"]), np.asarray(r["pasos"], float)
    ex = res == EXITO
    n = len(res)
    m = {"n": n, "exito": ex.mean(), "choque": (res == CHOQUE).mean(), "tiempo": (res == TIEMPO).mean(), "falsa": (res == FALSA).mean(),
         "exito_limpio": (ex & (np.asarray(r["contactos"]) == 0)).mean(), "pasos": pasos.mean(), "retorno": np.asarray(r["retorno"], float).mean(),
         "tau": np.asarray(r["tau"], float).mean(), "giros_frac": np.asarray(r["giros"], float).sum() / max(pasos.sum(), 1),
         "riesgosas_frac": np.asarray(r["riesgosas"], float).sum() / max(pasos.sum(), 1)}
    m["pasos_exito"] = pasos[ex].mean() if ex.any() else float("nan")
    m["tau_exito"] = np.asarray(r["tau"], float)[ex].mean() if ex.any() else float("nan")
    m["eficiencia"] = float(np.median(np.asarray(r["distancia"], float)[ex] / np.asarray(r["camino"], float)[ex])) if ex.any() else float("nan")
    m["exito_ic"] = wilson(int(ex.sum()), n)
    return {k: (float(v) if not isinstance(v, tuple) else v) for k, v in m.items()}


BASES = {"aleatoria": "ninguna", "aleatoria_simple": "simple", "aleatoria_avanzada": "avanzada", "heuristica": "avanzada"}
if ENTRENA and not SOLO_ENTRENAR:
    for banco, bt, semilla in (("val", BT_VAL, CFG.evaluacion.semilla_validacion), ("eval", BT_EVAL, CFG.evaluacion.semilla_evaluacion)):
        for nombre, variante in BASES.items():
            cfg = congelar(fusionar(descongelar(CFG), {"mascara": {"variante": variante}}))
            pol = PolHeuristica(derivar(cfg)) if nombre == "heuristica" else pol_aleatoria(semilla + 1, "cpu")
            anotar(evaluar(cfg, bt, pol, semilla), banco, "T0", nombre, 0)
    faciles = [f for f in FILAS_EVAL if f[0] == "eval" and f[2] == "heuristica" and f[6] in (0, 1)]
    exito_h = np.mean([f[7] == EXITO for f in faciles])
    registrar_prueba(8, "La heurística resuelve los niveles sin obstáculos (tipos 0 y 1)", exito_h >= CFG.pruebas.heuristica_exito_min,
                     f"éxito {100 * exito_h:.1f} % en {len(faciles)} mapas; mínimo {100 * CFG.pruebas.heuristica_exito_min:.0f} %")

# %% [markdown]
# ## 9. Entrenamiento
#
# Primero se mide el rendimiento (pasos por segundo del simulador solo y del entrenamiento completo, en
# CPU y en GPU); con `DEVICE = "auto"` se usa el dispositivo más rápido. Después corre el bucle sobre
# experimentos, agentes y semillas. Una corrida que ya terminó no se repite: si la notebook se corta,
# al volver a correrla sigue desde la corrida siguiente.
#
# Cada corrida deja `train.csv` (una fila por actualización de PPO, con todos los episodios terminados en
# esa actualización), `val.csv` (la política determinista sobre los 120 mapas de validación), el último
# checkpoint de SB3 y los pesos del actor en `actor.npz`. Se reporta el último checkpoint; no se elige el
# mejor.

# %% tags=["entrenamiento"]
if ENTRENA:
    _BT_TRAIN = {}

    def banco_train(dev):
        if dev not in _BT_TRAIN:
            _BT_TRAIN[dev] = banco_a_tensores(BANCOS["entrenamiento"], dev, niveles=CFG.curriculum.tipos_por_nivel)
        return _BT_TRAIN[dev]

    def sembrar(semilla):
        random.seed(semilla); np.random.seed(semilla); torch.manual_seed(semilla)

    def crear_modelo(cfg, venv, semilla, dev):
        p = cfg.ppo
        lr0 = p.lr
        return MaskablePPO("MlpPolicy", venv, learning_rate=(lambda f: f * lr0) if p.lr_lineal else lr0, n_steps=p.n_steps,
                           batch_size=p.batch_size, n_epochs=p.n_epochs, gamma=p.gamma, gae_lambda=p.gae_lambda,
                           clip_range=p.clip_range, ent_coef=p.ent_coef, vf_coef=p.vf_coef, max_grad_norm=p.max_grad_norm,
                           policy_kwargs=dict(net_arch=dict(pi=list(p.red), vf=list(p.red))), seed=semilla, device=dev, verbose=0)

    def medir(dev, n_envs, segundos=1.0):
        """Pasos por segundo del simulador solo (política aleatoria) y del entrenamiento completo."""
        cfg = congelar(fusionar(descongelar(CFG), {"ppo": {"n_envs": n_envs, "batch_size": min(CFG.ppo.batch_size, n_envs * CFG.ppo.n_steps)}}))
        nucleo = EntornoLote(cfg, banco_train(dev), n_envs, dev, 0)
        nucleo.nivel = len(CFG.curriculum.pasos_M) - 1
        obs, pol = nucleo.reset(), pol_aleatoria(0, dev)
        for _ in range(5):
            obs = nucleo.step(pol(obs, nucleo.mask_agente))[0]
        t0, n = time.time(), 0
        while time.time() - t0 < segundos:
            obs = nucleo.step(pol(obs, nucleo.mask_agente))[0]
            n += n_envs
        if dev == "cuda":
            torch.cuda.synchronize()
        sim = n / (time.time() - t0)
        modelo = crear_modelo(cfg, VecEnvRobot(EntornoLote(cfg, banco_train(dev), n_envs, dev, 0)), 0, dev)
        modelo.learn(n_envs * cfg.ppo.n_steps, log_interval=None)       # calentamiento
        t0 = time.time()
        modelo.learn(n_envs * cfg.ppo.n_steps * 2, log_interval=None)
        return {"device": dev, "n_envs": n_envs, "sim_pasos_s": round(sim), "entrenamiento_pasos_s": round(n_envs * cfg.ppo.n_steps * 2 / (time.time() - t0))}

    dispositivos = ["cpu"] + (["cuda"] if torch.cuda.is_available() else [])
    if DEVICE != "auto":
        dispositivos = [DEVICE]
if ENTRENA and SOLO_ENTRENAR:          # proceso de entrenamiento en paralelo: no mide, usa el dispositivo pedido
    DEV = DEVICE if DEVICE != "auto" else dispositivos[-1]
    print(f"Proceso {PARTE or '0/1'}: solo entrena, en {DEV}, con {torch.get_num_threads()} hilos de CPU.")
elif ENTRENA:
    RENDIMIENTO = [medir(d, n) for d in dispositivos for n in CFG.run.medir_n_envs]
    display(Markdown("| Dispositivo | Entornos | Simulador solo (pasos/s) | Entrenamiento completo (pasos/s) |\n| --- | --- | --- | --- |\n" +
                     "\n".join(f"| {r['device']} | {r['n_envs']} | {r['sim_pasos_s']:,} | {r['entrenamiento_pasos_s']:,} |" for r in RENDIMIENTO)))
    propios = [r for r in RENDIMIENTO if r["n_envs"] == CFG.ppo.n_envs] or RENDIMIENTO
    DEV = max(propios, key=lambda r: r["entrenamiento_pasos_s"])["device"]
    print(f"Dispositivo de entrenamiento: {DEV}. Con {CFG.ppo.n_envs} entornos (los de la configuración).")
    (RUN_DIR / "rendimiento.json").write_text(json.dumps({"mediciones": RENDIMIENTO, "elegido": DEV}, indent=1), encoding="utf-8")

if ENTRENA:
    class Registro(BaseCallback):
        """Curriculum, registro por actualización (train.csv) y validación periódica (val.csv)."""

        def __init__(self, nucleo, cfg, carpeta):
            super().__init__()
            self.nucleo, self.cfg, self.carpeta = nucleo, cfg, carpeta
            self.umbrales = np.cumsum(cfg.curriculum.pasos_M) * 1e6
            self.pendiente, self.prox_val, self.ult_val = None, 0, -1

        def _nivel(self):
            return int(min(np.searchsorted(self.umbrales, self.num_timesteps, side="right"), len(self.umbrales) - 1))

        def _escribir(self, nombre, fila):
            ruta = self.carpeta / nombre
            nuevo = not ruta.exists()
            with open(ruta, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if nuevo:
                    w.writerow(fila.keys())
                w.writerow([f"{v:.6g}" if isinstance(v, float) else v for v in fila.values()])

        def _validar(self):
            cfg = self.cfg
            r = evaluar(cfg, BT_VAL, pol_actor(extraer_actor(self.model), "cpu"), cfg.evaluacion.semilla_validacion)
            m = metricas(r)
            self._escribir("val.csv", {"pasos": self.num_timesteps, "nivel": self._nivel(), "retorno": m["retorno"], "exito": m["exito"],
                                       "choque": m["choque"], "tiempo": m["tiempo"], "falsa": m["falsa"], "pasos_exito": m["pasos_exito"]})
            self.ult_val = self.num_timesteps
            while self.prox_val <= self.num_timesteps:
                self.prox_val += cfg.evaluacion.validar_cada

        def _volcar(self):
            if self.pendiente is None:
                return
            L = self.model.logger.name_to_value
            ahora = time.time()
            self.pendiente.update({
                "kl": float(L.get("train/approx_kl", float("nan"))), "clip_frac": float(L.get("train/clip_fraction", float("nan"))),
                "entropia": -float(L.get("train/entropy_loss", float("nan"))), "perdida_critico": float(L.get("train/value_loss", float("nan"))),
                "var_explicada": float(L.get("train/explained_variance", float("nan"))), "lr": float(L.get("train/learning_rate", float("nan"))),
                "pasos_por_seg": self.pasos_rollout / max(ahora - self.t_rollout, 1e-9), "t_reloj": ahora - self.t0})
            self._escribir("train.csv", self.pendiente)
            self.pendiente = None

        def _on_training_start(self):
            self.t0 = self.t_rollout = time.time()
            self._validar()

        def _on_rollout_start(self):
            self._volcar()
            self.nucleo.nivel = self._nivel()
            self.t_rollout = time.time()

        def _on_step(self):
            return True

        def _on_rollout_end(self):
            st = self.nucleo.vaciar_estadisticas()
            n, ret, res = len(st["ret"]), st["ret"], st["res"]
            self.pasos_rollout = st["pasos"]
            f = {"pasos": self.num_timesteps, "nivel": self.nucleo.nivel, "episodios": n,
                 "ret_media": float(ret.mean()) if n else float("nan"), "ret_desvio": float(ret.std()) if n else float("nan")}
            for q in (10, 50, 90):
                f[f"ret_p{q}"] = float(np.percentile(ret, q)) if n else float("nan")
            f["largo_media"] = float(st["len"].mean()) if n else float("nan")
            for i, nom in enumerate(NOMBRES_RES):
                f[nom] = float((res == i).mean()) if n else float("nan")
            for i, nom in enumerate(("progreso", "proximidad", "tiempo", "llegada", "choque")):
                f[f"r_{nom}"] = float(st["term"][i] / n) if n else float("nan")
            for i, nom in enumerate(NOMBRES_ACC):
                f[f"uso_{nom}"] = float(st["acc"][i] / st["pasos"])
            f["giros_frac"] = float((st["acc"][GI] + st["acc"][GD]) / st["pasos"])
            for i, nom in enumerate(NOMBRES_ACC):
                f[f"bloq_{nom}"] = float(st["bloq"][i] / st["pasos"])
            f["riesgosas"], f["violaciones"] = float(st["riesgo"] / st["pasos"]), st["viol"]
            self.pendiente = f
            if self.num_timesteps >= self.prox_val:
                self._validar()

        def _on_training_end(self):
            self._volcar()
            if self.ult_val != self.num_timesteps:
                self._validar()

    def entrenar_corrida(nombre, semilla):
        carpeta = dir_corrida(nombre, semilla)
        if (carpeta / "LISTO.json").exists():
            return json.loads((carpeta / "LISTO.json").read_text()), True
        carpeta.mkdir(parents=True, exist_ok=True)
        for viejo in ("train.csv", "val.csv"):
            (carpeta / viejo).unlink(missing_ok=True)
        cfg = cfg_agente(nombre)
        sembrar(semilla)
        nucleo = EntornoLote(cfg, banco_train(DEV), cfg.ppo.n_envs, DEV, semilla)
        modelo = crear_modelo(cfg, VecEnvRobot(nucleo), semilla, DEV)
        t0 = time.time()
        modelo.learn(cfg.ppo.pasos_totales, callback=Registro(nucleo, cfg, carpeta), log_interval=None)
        t1 = time.time()
        modelo.save(carpeta / "modelo_final.zip")
        np.savez(carpeta / "actor.npz", **extraer_actor(modelo))
        # los pesos sueltos y el checkpoint de SB3 tienen que elegir las mismas acciones
        obs = torch.as_tensor(np.random.default_rng(0).uniform(-1, 1, (2000, 36)).astype(np.float32))
        mask = torch.as_tensor(np.random.default_rng(1).random((2000, 5)) < 0.6)
        mask[:, GI] = True
        a_sb3, _ = modelo.predict(obs.numpy(), action_masks=mask.numpy(), deterministic=True)
        iguales = bool((pol_actor(dict(np.load(carpeta / "actor.npz")), "cpu")(obs, mask).numpy() == a_sb3).all())
        assert iguales, "actor.npz y el checkpoint de SB3 eligen acciones distintas"
        listo = {"agente": nombre, "semilla": semilla, "pasos": int(modelo.num_timesteps), "segundos": round(t1 - t0, 1),
                 "inicio": round(t0, 1), "fin": round(t1, 1), "proceso": PARTE or "0/1", "hilos": torch.get_num_threads(),
                 "device": DEV, "config_hash": hash_json(descongelar(cfg)), "paridad_actor": iguales}
        (carpeta / "LISTO.json").write_text(json.dumps(listo, indent=1), encoding="utf-8")
        return listo, False

    plan = corridas_del_plan()
    if PARTE:                          # reparto fijo: no depende de qué corridas ya terminaron los otros procesos
        i_parte, n_partes = (int(x) for x in PARTE.split("/"))
        plan = plan[i_parte::n_partes]
    t_total = time.time()
    for i, (nombre, semilla) in enumerate(plan, 1):
        listo, ya = entrenar_corrida(nombre, semilla)
        print(f"[{i}/{len(plan)}] {nombre} semilla {semilla}: {listo['pasos']:,} pasos en {listo['segundos']:.0f} s "
              f"({listo['pasos'] / max(listo['segundos'], 1e-9):,.0f} pasos/s){' — ya estaba entrenada' if ya else ''}")
    print(f"Entrenamiento: {time.time() - t_total:.0f} s en total")

# %% [markdown]
# ## 10. Curvas
#
# Desde acá todo se dibuja leyendo los CSV de la corrida: es lo que rehace el modo `INFORME`.
#
# - **F1** es la curva de convergencia en entrenamiento: retorno medio de todos los episodios terminados
#   en cada actualización. El curriculum la corta: en cada cambio de nivel (líneas verticales) los mapas
#   se vuelven más difíciles y el retorno baja. No es que el agente desaprenda.
# - **F2** es la curva de convergencia en validación: la política determinista sobre los mismos 120 mapas
#   durante toda la corrida y para todos los agentes. Es la que permite comparar.
# - Entrenamiento y validación no dan el mismo número: en el entrenamiento la política explora.

# %%
def leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8") as f:
        filas = list(csv.reader(f))

    def num(x):
        try:
            return float(x)
        except ValueError:
            return x
    return {c: np.array([num(fila[i]) for fila in filas[1:]]) for i, c in enumerate(filas[0])}


def guardar_eval():
    if ENTRENA:
        with open(RUN_DIR / "eval_episodios.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(COLUMNAS_EVAL)
            w.writerows(FILAS_EVAL)
    return leer_csv(RUN_DIR / "eval_episodios.csv")


def sel(E, **cond):
    m = np.ones(len(E["mapa"]), bool)
    for k, v in cond.items():
        m &= E[k] == v
    return {k: v[m] for k, v in E.items()}


def existe(nombre):
    return all((dir_corrida(nombre, s) / "LISTO.json").exists() for s in semillas_de(nombre)) and len(semillas_de(nombre)) > 0


def curvas(nombre, archivo, columna):
    """Pasos y una fila por semilla de la columna pedida."""
    datos = [leer_csv(dir_corrida(nombre, s) / archivo) for s in semillas_de(nombre)]
    n = min(len(d["pasos"]) for d in datos)
    return datos[0]["pasos"][:n], np.stack([d[columna][:n].astype(float) for d in datos])


def por_semilla(E, banco, nombre, condicion="estandar"):
    exp, ag = ALIAS.get(nombre, nombre).split("/")
    r = {}
    for s in semillas_de(nombre):
        f = sel(E, banco=banco, exp=exp, agente=ag, semilla=float(s), condicion=condicion)
        if len(f["mapa"]):
            r[s] = metricas(f)
    return r


def resumen(valores):
    v = np.array([x for x in valores if not np.isnan(x)], float)
    if len(v) == 0:
        return {"media": float("nan"), "desvio": float("nan"), "min": float("nan"), "max": float("nan"), "n": 0}
    return {"media": float(v.mean()), "desvio": float(v.std(ddof=1)) if len(v) > 1 else 0.0, "min": float(v.min()), "max": float(v.max()), "n": len(v)}


def media_movil(y, ventana):
    """Media móvil centrada; en los bordes usa los puntos que haya."""
    k = ventana // 2
    return np.array([np.nanmean(y[max(0, i - k):i + k + 1]) for i in range(len(y))])


def pc(x, dec=1):
    return "—" if x is None or np.isnan(x) else f"{100 * x:.{dec}f}".replace(".", ",")


def nu(x, dec=1):
    return "—" if x is None or np.isnan(x) else f"{x:.{dec}f}".replace(".", ",")


def tabla(nombre, titulo, cabecera, filas, nota=""):
    md = f"**{titulo}**\n\n| " + " | ".join(cabecera) + " |\n|" + " --- |" * len(cabecera) + "\n" + \
         "\n".join("| " + " | ".join(str(c) for c in fila) + " |" for fila in filas)
    if ES_SMOKE:
        nota = (nota + " " if nota else "") + LEYENDA_SMOKE + "."
    if nota:
        md += f"\n\n{nota}"
    (RUN_DIR / "tablas" / f"{nombre}.md").write_text(md + "\n", encoding="utf-8")
    display(Markdown(md))


plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#e4e3df", "grid.linewidth": 0.6, "axes.edgecolor": "#52514e", "axes.labelcolor": "#0b0b0b",
                     "xtick.color": "#52514e", "ytick.color": "#52514e", "figure.facecolor": "white", "axes.facecolor": "white",
                     "legend.frameon": False, "svg.fonttype": "none", "lines.linewidth": 2})
N_SEM = {}


def terminar(fig, nombre, epigrafe):
    """Epígrafe al pie, leyenda de SMOKE si corresponde, y guarda en SVG y PDF."""
    pie = epigrafe + f" Corrida {RUN_ID}."
    if ES_SMOKE:
        pie += f" {LEYENDA_SMOKE}."
    fig.text(0.01, -0.02, pie, ha="left", va="top", fontsize=7.5, color="#52514e", wrap=True)
    fig.tight_layout()
    for ext in ("svg", "pdf"):
        fig.savefig(RUN_DIR / "figuras" / f"{nombre}.{ext}", bbox_inches="tight")
    plt.show()


def dibujar_curva(ax, nombre, archivo, columna, cruda=False):
    """Media entre semillas con banda de ± un desvío. cruda=True: punto crudo fino y media móvil encima."""
    clave = nombre.split("/")[1]
    color, trazo, etiqueta = CFG.estilo[clave]
    pasos, Y = curvas(nombre, archivo, columna)
    x, media = pasos / 1e6, np.nanmean(Y, 0)
    desvio = np.nanstd(Y, 0, ddof=1) if len(Y) > 1 else np.zeros_like(media)
    if cruda:
        ax.plot(x, media, color=color, lw=0.6, alpha=0.45)
        media, desvio = media_movil(media, CFG.run.media_movil), media_movil(desvio, CFG.run.media_movil)
    ax.fill_between(x, media - desvio, media + desvio, color=color, alpha=0.15, lw=0)
    ax.plot(x, media, color=color, ls=trazo, label=etiqueta)
    N_SEM[nombre] = len(Y)
    return x


def marcar_niveles(ax):
    for i, u in enumerate(np.cumsum(CFG.curriculum.pasos_M)[:-1], 1):
        ax.axvline(u, color="#52514e", lw=0.7, ls=(0, (1, 2)))
        ax.annotate(f"N{i}", (u, 1.0), xycoords=("data", "axes fraction"), xytext=(2, -9), textcoords="offset points", fontsize=7, color="#52514e")


E = guardar_eval()
AG_E1 = [f"E1/{a}" for a in CFG.run.agentes_E1 if existe(f"E1/{a}")]
x_max = CFG.ppo.pasos_totales / 1e6

if AG_E1:
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    for n in AG_E1:
        dibujar_curva(ax, n, "train.csv", "ret_media", cruda=True)
    marcar_niveles(ax)
    ax.set(xlabel="Pasos de decisión (millones)", ylabel="Retorno medio por episodio", xlim=(0, x_max),
           title="F1 · Convergencia en entrenamiento: retorno por episodio")
    ax.legend(loc="lower right")
    terminar(fig, "F1_convergencia_entrenamiento",
             f"Media de {N_SEM[AG_E1[0]]} semilla(s); banda: ± un desvío entre semillas. Trazo fino: valor de cada actualización; "
             f"trazo grueso: media móvil de {CFG.run.media_movil} actualizaciones. Líneas verticales: cambios de nivel del curriculum.")

    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    for n in AG_E1:
        dibujar_curva(ax, n, "val.csv", "retorno")
    for base in ("heuristica", "aleatoria_avanzada"):
        f = sel(E, banco="val", exp="T0", agente=base)
        color, trazo, etiqueta = CFG.estilo[base]
        ax.axhline(f["retorno"].mean(), color=color, ls=trazo, lw=1.2, label=etiqueta)
    ax.set(xlabel="Pasos de decisión (millones)", ylabel="Retorno medio en los 120 mapas de validación", xlim=(0, x_max),
           title="F2 · Convergencia en validación: retorno con política determinista")
    ax.legend(loc="lower right")
    terminar(fig, "F2_convergencia_validacion",
             f"Media de {N_SEM[AG_E1[0]]} semilla(s); banda: ± un desvío. Sin suavizar. Líneas horizontales: políticas sin aprendizaje sobre los mismos mapas.")

    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    for n in AG_E1:
        _, Y = curvas(n, "val.csv", "exito")
        x = dibujar_curva(ax, n, "val.csv", "exito")
        for y in Y:
            ax.plot(x, y, color=CFG.estilo[n.split("/")[1]][0], lw=0.5, alpha=0.4)
    ax.axhline(CFG.evaluacion.umbral_exito, color="#0b0b0b", lw=0.8, ls=(0, (4, 2)))
    ax.annotate(f"umbral {pc(CFG.evaluacion.umbral_exito, 0)} %", (0, CFG.evaluacion.umbral_exito), xytext=(3, 3), textcoords="offset points", fontsize=7)
    ax.set(xlabel="Pasos de decisión (millones)", ylabel="Éxito en validación", xlim=(0, x_max), ylim=(-0.02, 1.02),
           title="F3 · Éxito en los 120 mapas de validación")
    ax.legend(loc="lower right")
    terminar(fig, "F3_exito_validacion", f"Trazo grueso: media de {N_SEM[AG_E1[0]]} semilla(s); trazos finos: cada semilla. Cada punto de una semilla tiene un error de unos ±5 puntos (120 episodios).")

AG_E0 = [n for n in ("E0/hp_plan", "E0/hp_paper") if "E0" in CFG.run.experimentos and existe(n)]
if len(AG_E0) == 2:
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    for n in AG_E0:
        dibujar_curva(ax, n, "val.csv", "retorno")
    ax.set(xlabel="Pasos de decisión (millones)", ylabel="Retorno medio en validación", xlim=(0, x_max),
           title="F4 · Convergencia con dos juegos de hiperparámetros (máscara avanzada)")
    ax.legend(loc="lower right")
    terminar(fig, "F4_convergencia_hiperparametros", f"Media de {N_SEM[AG_E0[0]]} semilla(s); banda: ± un desvío. Solo cambian γ y el coeficiente de entropía: no reproduce la configuración completa del paper.")

# Figuras de diagnóstico (van a la notebook; al anexo del informe si explican un inconveniente)
if AG_E1:
    fig, ejes = plt.subplots(1, 3, figsize=(11, 2.8))
    for ax, (col, tit) in zip(ejes, (("kl", "KL aproximada"), ("entropia", "Entropía de la política"), ("var_explicada", "Varianza explicada del crítico"))):
        for n in AG_E1:
            dibujar_curva(ax, n, "train.csv", col)
        ax.set(title=tit, xlabel="Pasos (millones)", xlim=(0, x_max))
    ejes[0].legend(fontsize=7)
    terminar(fig, "D1_diagnostico_ppo", "La entropía no se compara entre agentes: una máscara que deja menos acciones la baja sin que el agente haya aprendido nada.")

    paleta5 = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4")
    fig, ejes = plt.subplots(1, len(AG_E1), figsize=(3.7 * len(AG_E1), 2.8), sharey=True, squeeze=False)
    for ax, n in zip(ejes[0], AG_E1):
        for (col, etq), color in zip((("r_progreso", "progreso"), ("r_proximidad", "proximidad"), ("r_tiempo", "tiempo"), ("r_llegada", "llegada"), ("r_choque", "choque")), paleta5):
            pasos, Y = curvas(n, "train.csv", col)
            ax.plot(pasos / 1e6, np.nanmean(Y, 0), color=color, lw=1.5, label=etq)
        ax.set(title=CFG.estilo[n.split("/")[1]][2], xlabel="Pasos (millones)", xlim=(0, x_max))
    ejes[0, 0].set_ylabel("Suma media por episodio")
    ejes[0, 0].legend(fontsize=7)
    terminar(fig, "D2_terminos_recompensa", "Cada término de la recompensa, sumado por episodio y promediado entre semillas.")

    fig, ejes = plt.subplots(1, len(AG_E1), figsize=(3.7 * len(AG_E1), 2.8), sharey=True, squeeze=False)
    for ax, n in zip(ejes[0], AG_E1):
        for acc, color in zip(NOMBRES_ACC, paleta5):
            pasos, Y = curvas(n, "train.csv", f"uso_{acc}")
            ax.plot(pasos / 1e6, np.nanmean(Y, 0), color=color, lw=1.5, label=acc)
        ax.set(title=CFG.estilo[n.split("/")[1]][2], xlabel="Pasos (millones)", xlim=(0, x_max))
    ejes[0, 0].set_ylabel("Fracción de los pasos")
    ejes[0, 0].legend(fontsize=7, ncol=5)
    terminar(fig, "D3_uso_acciones", "AV avance corto, AL avance largo, GI y GD giros, RE retroceso. Los giros son el costo de mirar.")

# %% [markdown]
# ## 11. Evaluación final
#
# El último checkpoint de cada corrida, con política determinista, sobre los 600 mapas del banco de
# evaluación. Este banco se toca solo acá. `eval_episodios.csv` tiene una fila por episodio; las tablas
# se calculan desde ese archivo.
#
# La unidad estadística es la semilla: el resultado de un agente es la media de sus semillas con el
# desvío entre ellas. Cada porcentaje de una semilla lleva su intervalo de Wilson al 95 %. No se juntan
# los episodios de todas las semillas en un solo intervalo.

# %%
if ENTRENA:
    for nombre, semilla in corridas_del_plan():
        exp, ag = nombre.split("/")
        pesos = dict(np.load(dir_corrida(nombre, semilla) / "actor.npz"))
        anotar(evaluar(cfg_agente(nombre), BT_EVAL, pol_actor(pesos, "cpu"), CFG.evaluacion.semilla_evaluacion), "eval", exp, ag, semilla)
    E = guardar_eval()


def convergencia(nombre):
    """Por semilla: pasos hasta el umbral (None si no llega), área bajo la curva de éxito y retorno final."""
    r = {}
    for s in semillas_de(nombre):
        v = leer_csv(dir_corrida(nombre, s) / "val.csv")
        ok = v["exito"] >= CFG.evaluacion.umbral_exito
        llega = [v["pasos"][i] for i in range(len(ok) - 1) if ok[i] and ok[i + 1]]
        r[s] = {"pasos_umbral": llega[0] if llega else None, "area": float(v["exito"][1:].mean()), "retorno_final": float(v["retorno"][-1])}
    return r


# T0: líneas de base
filas = []
for base, etiqueta in (("aleatoria", "Aleatoria, sin máscara"), ("aleatoria_simple", "Aleatoria + máscara simple"),
                       ("aleatoria_avanzada", "Aleatoria + máscara avanzada"), ("heuristica", "Heurística + máscara avanzada")):
    fila = [etiqueta]
    for banco in ("val", "eval"):
        m = metricas(sel(E, banco=banco, exp="T0", agente=base))
        fila += [pc(m["exito"]), pc(m["choque"]), nu(m["pasos"]), nu(m["retorno"], 2)]
        if banco == "eval":
            NUM[f"T0.{base}.exito"], NUM[f"T0.{base}.retorno"] = m["exito"], m["retorno"]
    filas.append(fila)
tabla("T0_lineas_de_base", "T0 · Líneas de base sin aprendizaje",
      ["Política", "Val: éxito %", "Val: choque %", "Val: pasos", "Val: retorno", "Eval: éxito %", "Eval: choque %", "Eval: pasos", "Eval: retorno"], filas,
      "Val: 120 mapas de validación. Eval: 600 mapas de evaluación. Un episodio por mapa.")

# T1: resultado principal
if AG_E1:
    filas, detalle, RES_E1 = [], [], {}
    for n in AG_E1:
        ps, cv = por_semilla(E, "eval", n), convergencia(n)
        ag = n.split("/")[1]
        r = {k: resumen([m[k] for m in ps.values()]) for k in ("exito", "choque", "tiempo", "falsa", "pasos_exito", "giros_frac", "eficiencia", "retorno")}
        RES_E1[n] = r
        llegan = [c["pasos_umbral"] for c in cv.values() if c["pasos_umbral"] is not None]
        filas.append([CFG.estilo[ag][2], f"{pc(r['exito']['media'])} ± {pc(r['exito']['desvio'])}", f"{pc(r['exito']['min'])} – {pc(r['exito']['max'])}",
                      pc(r["choque"]["media"]), pc(r["tiempo"]["media"]), pc(r["falsa"]["media"]), nu(r["pasos_exito"]["media"]),
                      pc(r["giros_frac"]["media"]), nu(r["eficiencia"]["media"], 2),
                      f"{np.median(llegan) / 1e6:.2f} M".replace(".", ",") if llegan else "no llega", f"{len(llegan)} de {len(cv)}"])
        for k in r:
            NUM[f"E1.{ag}.{k}_media"], NUM[f"E1.{ag}.{k}_desvio"] = r[k]["media"], r[k]["desvio"]
        NUM[f"E1.{ag}.semillas_que_llegan"], NUM[f"E1.{ag}.area_media"] = len(llegan), float(np.mean([c["area"] for c in cv.values()]))
        NUM[f"E1.{ag}.retorno_final_validacion"] = float(np.mean([c["retorno_final"] for c in cv.values()]))
        for s, m in ps.items():
            detalle.append([CFG.estilo[ag][2], s, f"{pc(m['exito'])} [{pc(m['exito_ic'][0])}; {pc(m['exito_ic'][1])}]", pc(m["choque"]), pc(m["tiempo"]),
                            nu(m["pasos_exito"]), nu(cv[s]["pasos_umbral"] / 1e6, 2) + " M" if cv[s]["pasos_umbral"] is not None else "no llega", pc(cv[s]["area"])])
    tabla("T1_resultado_principal", "T1 · Resultado principal (banco de evaluación, 600 mapas)",
          ["Agente", "Éxito % (media ± desvío)", "Éxito % (mín – máx)", "Choque %", "Tiempo agotado %", "Llegada falsa %", "Pasos (episodios exitosos)",
           "Giros % de los pasos", "Eficiencia del camino", "Pasos hasta el umbral (mediana)", "Semillas que llegan"], filas,
          "Media y desvío entre semillas. Referencia del paper (otro robot, otros sensores y otros mapas; no se comparan uno a uno): "
          "sin máscara 43,7 ± 20,9; máscara simple 64,1 ± 23,1; máscara avanzada 98,8 ± 0,2.")
    tabla("T1b_por_semilla", "T1b · Detalle por semilla", ["Agente", "Semilla", "Éxito % [Wilson 95 %]", "Choque %", "Tiempo agotado %",
          "Pasos (exitosos)", "Pasos hasta el umbral", "Área bajo la curva de éxito %"], detalle)

    # Criterio fijado de antemano: un agente supera a otro si la diferencia de medias es mayor que la suma de los desvíos
    for i, a in enumerate(AG_E1):
        for b in AG_E1[i + 1:]:
            ra, rb = RES_E1[a]["exito"], RES_E1[b]["exito"]
            dif, suma = abs(ra["media"] - rb["media"]), ra["desvio"] + rb["desvio"]
            mejor, peor = (a, b) if ra["media"] > rb["media"] else (b, a)
            veredicto = f"{mejor} supera a {peor}" if dif > suma and min(ra["n"], rb["n"]) > 1 else "no se pueden separar" + (" (hace falta más de una semilla)" if min(ra["n"], rb["n"]) < 2 else "")
            print(f"{a} contra {b}: diferencia de éxito {pc(dif)} puntos, suma de desvíos {pc(suma)} -> {veredicto}")
            NUM[f"E1.comparacion.{a.split('/')[1]}_vs_{b.split('/')[1]}"] = veredicto

    # F5: éxito por dificultad
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    ancho = 0.8 / len(AG_E1)
    for j, n in enumerate(AG_E1):
        color, trazo, etiqueta = CFG.estilo[n.split("/")[1]]
        exp, ag = n.split("/")
        Y = np.array([[metricas(sel(E, banco="eval", exp=exp, agente=ag, semilla=float(s), condicion="estandar", tipo=float(t)))["exito"]
                       for t in range(6)] for s in semillas_de(n)])
        xs = np.arange(6) + (j - (len(AG_E1) - 1) / 2) * ancho
        for y in Y:
            ax.plot(xs, y, ls="none", marker="o", ms=4, color=color, alpha=0.45, mec="white", mew=0.6)
        ax.plot(xs, Y.mean(0), ls="none", marker="_", ms=16, mew=2.5, color=color, label=etiqueta)
    ax.set_xticks(range(6), ["Vacía,\nobjetivo cerca", "Vacía", "1–2\nobstáculos", "3–4\nobstáculos", "5–6\nobstáculos", "Pared\ncon hueco"])
    ax.set(ylabel="Éxito", ylim=(-0.03, 1.03), title="F5 · Éxito por dificultad (100 mapas por dificultad)")
    ax.legend(loc="lower left")
    terminar(fig, "F5_exito_por_dificultad", "Puntos: cada semilla. Raya: media entre semillas.")

    # F6: cómo terminan los episodios
    fig, ax = plt.subplots(figsize=(7.2, 1.3 + 0.55 * len(AG_E1)))
    colores_res = {"exito": "#2a78d6", "choque": "#eb6834", "tiempo": "#eda100", "falsa": "#e87ba4"}
    etq_res = {"exito": "Éxito", "choque": "Choque", "tiempo": "Tiempo agotado", "falsa": "Llegada falsa"}
    for j, n in enumerate(AG_E1):
        izq = 0.0
        for k in NOMBRES_RES:
            v = RES_E1[n][k]["media"] if k in RES_E1[n] else 0.0
            ax.barh(j, v, left=izq, color=colores_res[k], edgecolor="white", lw=2, height=0.6, label=etq_res[k] if j == 0 else None)
            if v > 0.06:
                ax.text(izq + v / 2, j, pc(v, 0) + " %", ha="center", va="center", fontsize=7.5, color="#0b0b0b")
            izq += v
    ax.set_yticks(range(len(AG_E1)), [CFG.estilo[n.split("/")[1]][2] for n in AG_E1])
    ax.set(xlim=(0, 1), xlabel="Fracción de los 600 episodios")
    ax.set_title("F6 · Cómo terminan los episodios", pad=24)
    ax.invert_yaxis(); ax.grid(False)
    ax.legend(ncol=4, loc="lower center", bbox_to_anchor=(0.5, 1.0), fontsize=7.5)
    terminar(fig, "F6_como_terminan", "Media entre semillas.")

# %% [markdown]
# ## 12. Ablaciones
#
# - **E2** no entrena: evalúa la política con máscara avanzada de E1 con tres recortes (sin la regla de
#   los hombros; sin sonar, es decir sin lecturas y sin las reglas 2 a 4; sin el rumbo de la cámara en
#   los giros y en la memoria), y la máscara sola con política aleatoria.
# - **E3** compara los niveles de hardware: H0 (sonar fijo), H1 (más paragolpes) y HS (más servo).
# - **E4** compara entrenar con y sin aleatorización de dominio, evaluando con los rangos de la
#   configuración, con valores nominales y con los rangos al doble.
#
# El retorno no se compara entre niveles de hardware: en H1 un contacto no termina el episodio.

# %%
BASE = "E1/avanzada"
if ENTRENA and existe(BASE):
    for semilla in semillas_de(BASE):
        pesos = dict(np.load(dir_corrida(BASE, semilla) / "actor.npz"))
        for abl in ("sin_hombros", "sin_sonar", "sin_rumbo"):
            anotar(evaluar(cfg_agente(BASE), BT_EVAL, pol_actor(pesos, "cpu"), CFG.evaluacion.semilla_evaluacion, ablacion=abl), "eval", "E1", "avanzada", semilla, abl)
    if "E4" in CFG.run.experimentos:
        for nombre in ("E4/con_aleat", "E4/sin_aleat"):
            exp, ag = ALIAS.get(nombre, nombre).split("/")
            for semilla in semillas_de(nombre):
                pesos = dict(np.load(dir_corrida(nombre, semilla) / "actor.npz"))
                for escala in (0.0, 2.0):
                    cfg = congelar(fusionar(descongelar(cfg_agente(nombre)), {"aleatorizacion": {"escala": escala}}))
                    anotar(evaluar(cfg, BT_EVAL, pol_actor(pesos, "cpu"), CFG.evaluacion.semilla_evaluacion), "eval", exp, ag, semilla, f"aleat_x{escala:g}")
    E = guardar_eval()


def fila_resumen(etiqueta, ps, claves):
    return [etiqueta] + [(f"{pc(resumen([m[k] for m in ps.values()])['media'])} ± {pc(resumen([m[k] for m in ps.values()])['desvio'])}" if k not in ("pasos_exito", "tau_exito")
                          else nu(resumen([m[k] for m in ps.values()])["media"])) for k in claves]


if existe(BASE) and len(sel(E, condicion="sin_hombros")["mapa"]):
    claves = ("exito", "choque", "tiempo", "pasos_exito")
    filas = [fila_resumen("Política completa (máscara avanzada)", por_semilla(E, "eval", BASE), claves)]
    for abl, etq in (("sin_hombros", "Sin la regla de los hombros"), ("sin_sonar", "Sin sonar"), ("sin_rumbo", "Sin el rumbo de la cámara")):
        ps = por_semilla(E, "eval", BASE, abl)
        filas.append(fila_resumen(etq, ps, claves))
        NUM[f"E2.{abl}.exito_media"] = resumen([m["exito"] for m in ps.values()])["media"]
    m = metricas(sel(E, banco="eval", exp="T0", agente="aleatoria_avanzada"))
    filas.append(["Máscara sola, con política aleatoria", pc(m["exito"]), pc(m["choque"]), pc(m["tiempo"]), nu(m["pasos_exito"])])
    if "E4" in CFG.run.experimentos and existe("E4/sin_aleat"):
        filas.append(fila_resumen("Entrenada sin aleatorización de dominio", por_semilla(E, "eval", "E4/sin_aleat"), claves))
    tabla("T2_ablaciones", "T2 · Ablaciones (banco de evaluación)", ["Variante", "Éxito %", "Choque %", "Tiempo agotado %", "Pasos (exitosos)"], filas,
          "Media ± desvío entre semillas. La máscara sola es una única corrida de 600 episodios.")

if "E4" in CFG.run.experimentos and existe("E4/sin_aleat"):
    filas = []
    for nombre in ("E4/con_aleat", "E4/sin_aleat"):
        fila = [CFG.estilo[nombre.split("/")[1]][2]]
        for cond in ("aleat_x0", "estandar", "aleat_x2"):
            r = resumen([m["exito"] for m in por_semilla(E, "eval", nombre, cond).values()])
            fila.append(f"{pc(r['media'])} ± {pc(r['desvio'])}")
            NUM[f"E4.{nombre.split('/')[1]}.{cond}.exito_media"] = r["media"]
        filas.append(fila)
    tabla("T2b_aleatorizacion", "T2b · E4: éxito % según con qué se evalúa", ["Entrenamiento", "Valores nominales", "Rangos de la configuración", "Rangos al doble"], filas)

AG_E3 = [n for n in ("E3/H0", "E3/H1", "E3/HS") if "E3" in CFG.run.experimentos and existe(n)]
if len(AG_E3) > 1:
    filas, PS3 = [], {n: por_semilla(E, "eval", n) for n in AG_E3}
    for n in AG_E3:
        filas.append(fila_resumen(CFG.estilo[n.split("/")[1]][2], PS3[n], ("exito", "exito_limpio", "pasos_exito", "tau_exito")))
        for k in ("exito", "exito_limpio", "pasos_exito"):
            NUM[f"E3.{n.split('/')[1]}.{k}_media"] = resumen([m[k] for m in PS3[n].values()])["media"]
    tabla("T3_niveles_de_hardware", "T3 · Niveles de hardware (máscara avanzada)", ["Nivel", "Éxito %", "Éxito limpio %", "Pasos (exitosos)", "Tiempo nominal (exitosos)"], filas,
          "Éxito limpio: llega sin ningún contacto. Tiempo nominal: pasos ponderados por su duración (el avance largo cuenta 2).")
    fig, ejes = plt.subplots(1, 2, figsize=(7.2, 3))
    for ax, (k, tit) in zip(ejes, (("exito", "Éxito"), ("pasos_exito", "Pasos por episodio exitoso"))):
        for j, n in enumerate(AG_E3):
            color = CFG.estilo[n.split("/")[1]][0]
            ys = [m[k] for m in PS3[n].values()]
            ax.plot([j] * len(ys), ys, ls="none", marker="o", ms=5, color=color, alpha=0.5, mec="white", mew=0.6)
            ax.plot(j, np.mean(ys), marker="_", ms=22, mew=2.5, color=color)
        ax.set_xticks(range(len(AG_E3)), [n.split("/")[1] for n in AG_E3])
        ax.set(title=tit, xlim=(-0.6, len(AG_E3) - 0.4))
    ejes[0].set_ylim(-0.03, 1.03)
    fig.suptitle("F8 · Niveles de hardware: ¿alcanza con girar el chasis?", fontsize=10)
    terminar(fig, "F8_niveles_de_hardware", "H0: sonar fijo. H1: más paragolpes. HS: más servo (solo simulación). Puntos: cada semilla. Raya: media.")

# %% [markdown]
# ## 13. Episodios de muestra
#
# Trayectorias de cada agente de E1 (primera semilla) sobre tres mapas fijos del banco de evaluación. Son
# los mismos episodios de la sección 11: mismo mapa, mismos parámetros sorteados y mismo ruido.

# %%
if ENTRENA and AG_E1:
    muestra = CFG.evaluacion.mapas_muestra
    fig, ejes = plt.subplots(len(AG_E1), len(muestra), figsize=(3.6 * len(muestra), 2.9 * len(AG_E1)), squeeze=False)
    for fila, n in enumerate(AG_E1):
        s0 = semillas_de(n)[0]
        r, env = evaluar(cfg_agente(n), BT_EVAL, pol_actor(dict(np.load(dir_corrida(n, s0) / "actor.npz")), "cpu"), CFG.evaluacion.semilla_evaluacion, grabar=True)
        color = CFG.estilo[n.split("/")[1]][0]
        for col, i in enumerate(muestra):
            ax = ejes[fila, col]
            T = int(r["pasos"][i])
            xy = np.array([env.traza[t]["pos"][i].numpy() for t in range(T + 1)])
            acc = np.array([env.traza[t]["a"][i].item() for t in range(1, T + 1)])
            dibujar_mapa(ax, BANCOS["evaluacion"], i, f"Mapa {i}: {etq_res[NOMBRES_RES[int(r['resultado'][i])]].lower()} en {T} pasos")
            if col == 0:
                ax.set_ylabel(CFG.estilo[n.split("/")[1]][2], fontsize=10)
            ax.plot(xy[:, 0], xy[:, 1], color=color, lw=1.6)
            giros = np.nonzero((acc == GI) | (acc == GD))[0] + 1
            ax.plot(xy[giros, 0], xy[giros, 1], ls="none", marker="o", ms=3.5, color=color, mec="white", mew=0.5)
            ax.plot(xy[-1, 0], xy[-1, 1], marker="s", ms=5, color="#0b0b0b")
    fig.suptitle("F7 · Trayectorias sobre tres mapas fijos", fontsize=10)
    terminar(fig, "F7_trayectorias", "Línea: recorrido del eje de giro. Puntos: paradas en las que el robot giró para mirar. Cuadrado: fin del episodio. Verde: objetivo. Círculo punteado: inicio.")

# %% [markdown]
# ## 14. Exportación
#
# Saca del actor las 3 matrices y los 3 sesgos y los escribe en `policy_weights.h` como arreglos
# `const float`. No se usa ONNX ni TFLite: para un perceptrón de este tamaño, 30 líneas de C son más
# fáciles de auditar. Los **vectores dorados** son episodios de evaluación con las entradas crudas de
# cada paso (acción ejecutada, lectura del sonar y pose recibida) y lo que tiene que salir (pose
# estimada, memoria, observación, máscara, logits y acción). El firmware los corre al arrancar.
#
# En `SMOKE` también se exporta, para probar el recorrido: el encabezado del archivo lo dice.

# %%
if ENTRENA and existe(BASE):
    s0 = semillas_de(BASE)[0]
    carpeta = dir_corrida(BASE, s0)
    pesos = dict(np.load(carpeta / "actor.npz"))
    sha_pesos = hashlib.sha256((carpeta / "actor.npz").read_bytes()).hexdigest()
    n_param = sum(v.size for v in pesos.values())

    def arreglo_c(nombre, a):
        if a.ndim == 1:
            return f"static const float {nombre}[{a.shape[0]}] = {{" + ", ".join(f"{x:.9g}f" for x in a) + "};\n"
        return f"static const float {nombre}[{a.shape[0]}][{a.shape[1]}] = {{\n" + ",\n".join("  {" + ", ".join(f"{x:.9g}f" for x in fila) + "}" for fila in a) + "\n};\n"
    cab = (f"// policy_weights.h — generado por entrenamiento_auditable.ipynb. No editar a mano.\n"
           f"// Corrida {RUN_ID} · agente {BASE} · semilla {s0} · configuración {CFG_HASH[:16]} ({CFG.version})\n"
           f"// actor.npz sha256 {sha_pesos}\n// Red 36 -> 64 -> 64 -> 5, tanh. {n_param} parámetros float32 ({n_param * 4} bytes).\n")
    if ES_SMOKE:
        cab += "// ATENCION: corrida SMOKE. Sirve para probar el recorrido; NO es una política para el robot.\n"
    (RUN_DIR / "export" / "policy_weights.h").write_text(
        cab + "#pragma once\n" + "".join(arreglo_c(k, pesos[k]) for k in ("W1", "b1", "W2", "b2", "W3", "b3")), encoding="utf-8")

    # Vectores dorados: episodios completos de la evaluación, hasta juntar la cantidad de pasos pedida
    r, env = evaluar(cfg_agente(BASE), BT_EVAL, pol_actor(pesos, "cpu"), CFG.evaluacion.semilla_evaluacion, grabar=True)
    lista = lambda t: [round(float(x), 7) for x in t.tolist()]
    episodios, n_pasos, orden = [], 0, [t * 100 + j for j in range(100) for t in range(6)]
    obs_todas, mask_todas, acc_todas = [], [], []
    for i in orden:
        if n_pasos >= CFG.evaluacion.vectores_dorados:
            break
        T, tz = int(r["pasos"][i]), env.traza
        ep = {"mapa": i, "objetivo_medido": lista(env.obj_med[i]), "resultado": NOMBRES_RES[int(r["resultado"][i])], "pasos": []}
        for t in range(T + 1):
            p = tz[t]
            logits = actor_logits_numpy(pesos, p["obs"][i].numpy())
            mask = p["mask"][i].numpy()
            accion = int(np.where(mask, logits, -np.inf).argmax())
            ep["pasos"].append({
                "entrada": {"accion": int(p["a"][i]), "sonar_m": lista(p["s"][i]),
                            "pose": lista(p["cam"][i]) if bool(p["rec"][i]) else None},
                "salida": {"pose_est": lista(p["est"][i]), "edad_pose": int(p["edad_pose"][i]), "mem_dist": lista(p["m_dist"][i]),
                           "mem_edad": [int(x) for x in p["m_edad"][i]], "obs": lista(p["obs"][i]),
                           "mask": int(sum(1 << b for b in range(5) if mask[b])), "logits": [round(float(x), 6) for x in logits], "accion": accion}})
            obs_todas.append(p["obs"][i].numpy()); mask_todas.append(mask)
            if t < T:
                acc_todas.append((accion, int(tz[t + 1]["a"][i])))
        n_pasos += T + 1
        episodios.append(ep)
    dorados = {"corrida": RUN_ID, "agente": BASE, "semilla": s0, "config_hash": CFG_HASH, "actor_sha256": sha_pesos, "modo": CFG.run.modo,
               "formato": "entrada.accion = -1 en el primer paso (inicio del episodio). mask: bit a = acción a permitida. Ángulos en radianes, distancias en metros.",
               "tolerancia_logits": 1e-4, "n_pasos": n_pasos, "episodios": episodios}
    (RUN_DIR / "export" / "golden_vectors.json").write_text(json.dumps(dorados), encoding="utf-8")

    # Paridad en la PC: numpy float32 (la misma cuenta que el C) contra la red de SB3
    modelo = MaskablePPO.load(carpeta / "modelo_final.zip", device="cpu")
    X = torch.as_tensor(np.array(obs_todas, np.float32))
    with torch.no_grad():
        logits_sb3 = modelo.policy.action_net(modelo.policy.mlp_extractor.forward_actor(X)).numpy()
    dif = float(np.abs(actor_logits_numpy(pesos, X.numpy()) - logits_sb3).max())
    a_sb3, _ = modelo.predict(X.numpy(), action_masks=np.array(mask_todas), deterministic=True)
    a_np = np.where(np.array(mask_todas), actor_logits_numpy(pesos, X.numpy()), -np.inf).argmax(1)
    registrar_prueba(14, "Paridad de logits entre numpy float32 y SB3 en los vectores dorados", dif < 1e-4, f"{len(X)} pasos, diferencia máxima {dif:.1e} (tolerancia 1e-4)")
    registrar_prueba(14, "La acción de los vectores dorados es la que eligió SB3 y la que se ejecutó en la evaluación",
                     bool((a_np == a_sb3).all()) and all(x == y for x, y in acc_todas), f"{len(acc_todas)} acciones ejecutadas")
    NUM["export.parametros"], NUM["export.bytes_float32"], NUM["export.paridad_logits_max"] = n_param, n_param * 4, dif
    print(f"policy_weights.h: {n_param} parámetros, {n_param * 4 / 1024:.1f} KB en float32. Vectores dorados: {len(episodios)} episodios, {n_pasos} pasos.")

# %% [markdown]
# ## 15. Cierre
#
# Tabla de pruebas, configuración (T4), costo (T5), `numeros.json` con cada cifra que cita el informe, y
# el manifiesto con el SHA-256 de cada archivo de la corrida.

# %%
if ENTRENA:
    tabla("P0_pruebas", "Pruebas ejecutadas en esta corrida", ["Sección", "Prueba", "Resultado", "Detalle"],
          [[s, n, "pasa" if ok else "FALLA", d] for s, n, ok, d in PRUEBAS])
    (RUN_DIR / "pruebas.json").write_text(json.dumps(PRUEBAS, indent=1, ensure_ascii=False), encoding="utf-8")

p, hashes_mapas = CFG.ppo, json.loads((RUN_DIR / "mapas_hash.json").read_text())
tabla("T4_configuracion", "T4 · Configuración", ["Parámetro", "Valor"], [
    ["Versión y hash de la configuración", f"{CFG.version} · `{CFG_HASH}`"],
    ["Algoritmo", "MaskablePPO (sb3-contrib), actor y crítico separados " + "-".join(str(x) for x in p.red) + ", tanh"],
    ["Entornos × pasos por actualización", f"{p.n_envs} × {p.n_steps} = {p.n_envs * p.n_steps:,}"],
    ["Lote, pasadas", f"{p.batch_size}, {p.n_epochs}"], ["Tasa de aprendizaje", f"{p.lr:g}" + (" con caída lineal" if p.lr_lineal else "")],
    ["γ, λ de GAE, recorte", f"{p.gamma}, {p.gae_lambda}, {p.clip_range}"],
    ["Coeficientes de entropía y del crítico; norma máxima del gradiente", f"{p.ent_coef}, {p.vf_coef}; {p.max_grad_norm}"],
    ["Pasos por corrida", f"{p.pasos_totales:,}"], ["Curriculum (millones de pasos por nivel)", ", ".join(str(x) for x in CFG.curriculum.pasos_M)],
    ["Semillas", f"E1: {list(CFG.run.semillas_E1)}; resto: {list(CFG.run.semillas_resto)}"],
    ["Semillas de validación y evaluación", f"{CFG.evaluacion.semilla_validacion}, {CFG.evaluacion.semilla_evaluacion}"]] +
    [[f"Banco de {k} (sha256)", f"`{v}`"] for k, v in hashes_mapas.items()])

listos = [json.loads(Path(f).read_text()) for f in sorted(glob.glob(str(RUN_DIR / "E*" / "*" / "s*" / "LISTO.json")))]
if listos:
    rend = json.loads((RUN_DIR / "rendimiento.json").read_text())
    ent = json.loads((RUN_DIR / "entorno.json").read_text())
    seg = [l["segundos"] for l in listos]
    pps = [l["pasos"] / l["segundos"] for l in listos]
    procesos = max(int(l.get("proceso", "0/1").split("/")[1]) for l in listos)
    con_reloj = [l for l in listos if "inicio" in l]
    reloj = (max(l["fin"] for l in con_reloj) - min(l["inicio"] for l in con_reloj)) if len(con_reloj) == len(listos) else float("nan")
    tabla("T5_costo", "T5 · Costo", ["Concepto", "Valor"], [
        ["Equipo", f"{ent['gpu'] or 'sin GPU'} · {ent['plataforma']}"],
        ["Dispositivo de entrenamiento", ", ".join(sorted({l["device"] for l in listos}))],
        ["Corridas; procesos en paralelo", f"{len(listos)}; {procesos}"],
        ["Pasos por segundo de cada corrida (media)", f"{np.mean(pps):,.0f}"],
        ["Minutos por corrida (media)", nu(np.mean(seg) / 60, 2)], ["Horas de entrenamiento sumando las corridas", nu(np.sum(seg) / 3600, 2)],
        ["Horas de reloj del entrenamiento (de la primera corrida a la última)", nu(reloj / 3600, 2)],
        ["Pasos por segundo en total (todas las corridas sobre el tiempo de reloj)", f"{sum(l['pasos'] for l in listos) / reloj:,.0f}" if reloj == reloj else "—"]] +
        [[f"Medición previa: {r['device']}, {r['n_envs']} entornos", f"simulador {r['sim_pasos_s']:,} pasos/s; entrenamiento {r['entrenamiento_pasos_s']:,} pasos/s"] for r in rend["mediciones"]])
    NUM["costo.pasos_por_segundo"], NUM["costo.horas_totales"], NUM["costo.corridas"] = float(np.mean(pps)), float(np.sum(seg) / 3600), len(listos)
    NUM["costo.procesos"], NUM["costo.horas_reloj"] = procesos, reloj / 3600

NUM.update({"corrida": RUN_ID, "modo": CFG.run.modo, "config_hash": CFG_HASH, "config_version": CFG.version})
(RUN_DIR / "numeros.json").write_text(json.dumps(NUM, indent=1, ensure_ascii=False, default=float), encoding="utf-8")

if ENTRENA:
    violaciones = sum(int(leer_csv(Path(f))["violaciones"].sum()) for f in glob.glob(str(RUN_DIR / "E*" / "*" / "s*" / "train.csv")))
    registrar_prueba(15, "Ninguna acción prohibida ejecutada en ninguna corrida de entrenamiento", violaciones == 0, f"{violaciones} violaciones")
    informe = [f"# Informe de la corrida {RUN_ID}", "", f"- Modo: {CFG.run.modo}" + (f" ({LEYENDA_SMOKE})" if ES_SMOKE else ""),
               f"- Fecha: {ENTORNO['fecha']}", f"- Commit: {ENTORNO['git_commit'] or 'sin git'}" + (" (con cambios sin confirmar)" if ENTORNO["git_sucio"] else ""),
               f"- Configuración: {CFG.version}, hash {CFG_HASH}", f"- Dispositivo: {DEV} ({ENTORNO['gpu'] or 'sin GPU'})",
               f"- Corridas entrenadas: {len(listos)}; pruebas: {sum(ok for _, _, ok, _ in PRUEBAS)} de {len(PRUEBAS)} pasan",
               f"- Acciones prohibidas ejecutadas: {violaciones}", "", "Tablas en `tablas/`, figuras en `figuras/`, cifras en `numeros.json`."]
    (RUN_DIR / "RUN_REPORT.md").write_text("\n".join(informe) + "\n", encoding="utf-8")
    excluir = ("MANIFEST.sha256", "notebook_ejecutada.ipynb", "notebook_ejecutada.html")
    archivos = sorted(f for f in RUN_DIR.rglob("*") if f.is_file() and f.name not in excluir)
    (RUN_DIR / "MANIFEST.sha256").write_text("".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.relative_to(RUN_DIR).as_posix()}\n" for f in archivos), encoding="utf-8")
    print(f"Manifiesto: {len(archivos)} archivos. Para comprobarlo: sha256sum -c MANIFEST.sha256 (dentro de {RUN_DIR.name}/)")
print(f"Listo: {RUN_DIR}")
