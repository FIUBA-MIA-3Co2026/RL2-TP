"""GIF de un episodio con la copia en color de la cámara (`Camara.grabar` en pc/localizador.py).

Encima del video dibuja:
- el objetivo y el círculo de llegada del árbitro (d_exito) sobre el piso;
- las cajas (obstáculos), con su base en el piso y su tapa;
- el recorrido del robot con las poses que contestó la cámara;
- el episodio, el paso, la acción elegida, la distancia al objetivo y el tiempo.

El GIF queda en la carpeta del episodio (pc/ensayos/..., que git ignora). Son imágenes de la cámara: no se suben ni
se publican sin la validación del usuario.

    python pc/video.py <carpeta del episodio>     vuelve a armar el GIF con video.npz y eventos.json de esa carpeta
    python pc/video.py <carpeta> --completo        si el episodio siguió con `continuar`, arma episodio_completo.gif
                                                   con todos los tramos (desde la carpeta del último)
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

from protocolo import ACCIONES

VERDE, CIAN, BLANCO, NEGRO, ROJO = (60, 220, 60), (255, 230, 0), (255, 255, 255), (0, 0, 0), (40, 40, 230)


def proyectar(geo, P):
    """Puntos (n, 3) del marco de la arena, en metros, a píxeles de la imagen completa."""
    rv = cv2.Rodrigues(geo.R)[0]
    return cv2.projectPoints(np.asarray(P, float).reshape(-1, 1, 3), rv, geo.t, geo.K, geo.D)[0].reshape(-1, 2)


def _texto(img, txt, org, escala=0.5):
    cv2.putText(img, txt, org, cv2.FONT_HERSHEY_SIMPLEX, escala, NEGRO, 3, cv2.LINE_AA)
    cv2.putText(img, txt, org, cv2.FONT_HERSHEY_SIMPLEX, escala, BLANCO, 1, cv2.LINE_AA)


def armar_gif(cuadros, destino, geo=None, objetivo=None, d_exito=0.15, eventos=(), titulo="", fps=10, ancho_gif=480,
              cajas=()):
    """cuadros: [(t, jpeg)] con t en time.perf_counter(). eventos: [(t, {...})] con las claves que haya de paso,
    accion, d (distancia al objetivo) y x, y (pose de la cámara). Devuelve la ruta del GIF, o None sin cuadros."""
    if not cuadros:
        return None
    imgs = [cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_COLOR) for _, j in cuadros]
    alto, ancho = imgs[0].shape[:2]
    t0 = cuadros[0][0]
    esc = None
    circulo = centro = None
    if geo is not None and geo.R is not None:
        esc = ancho / geo.tam_imagen[0]
        if objetivo is not None:
            a = np.linspace(0, 2 * np.pi, 48)
            P = np.column_stack([objetivo[0] + d_exito * np.cos(a), objetivo[1] + d_exito * np.sin(a), np.zeros_like(a)])
            circulo = (proyectar(geo, P) * esc).astype(np.int32)
            centro = tuple(int(v) for v in proyectar(geo, [[objetivo[0], objetivo[1], 0.0]])[0] * esc)
    poligonos = []  # (base, tapa) de cada caja, en píxeles del GIF
    if esc is not None:
        for c in cajas:
            e = np.array(c["esquinas"], float)
            base = proyectar(geo, np.column_stack([e, np.zeros(4)])) * esc
            tapa = proyectar(geo, np.column_stack([e, np.full(4, c["alto"])])) * esc
            poligonos.append((base.astype(np.int32), tapa.astype(np.int32)))
    eventos = sorted(eventos, key=lambda e: e[0])
    ruta = []   # el recorrido en píxeles, en el orden de los eventos con pose
    if esc is not None:
        for t, e in eventos:
            if "x" in e:
                ruta.append((t, proyectar(geo, [[e["x"], e["y"], 0.0]])[0] * esc))
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("no encuentro ffmpeg en el PATH")
    destino = Path(destino)
    # Sin quitar el ruido del sensor, cada cuadro cambia entero y el GIF pesa ~1,2 MB por segundo (640 px). Con
    # hqdn3d, 480 px y 96 colores sin tramado: ~0,2 MB por segundo, y el texto se sigue leyendo.
    filtro = (f"hqdn3d=4:3:12:10,scale={ancho_gif}:-2,split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];"
              "[b][p]paletteuse=dither=none:diff_mode=rectangle")
    p = subprocess.Popen([exe, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-s", f"{ancho}x{alto}", "-r", str(fps), "-i", "-", "-vf", filtro, "-loop", "0", str(destino)],
                         stdin=subprocess.PIPE)
    estado = {}
    k = 0
    for (t, _), img in zip(cuadros, imgs):
        while k < len(eventos) and eventos[k][0] <= t:
            estado.update(eventos[k][1])
            k += 1
        for base, tapa in poligonos:
            cv2.polylines(img, [base], True, ROJO, 1, cv2.LINE_AA)
            cv2.polylines(img, [tapa], True, ROJO, 2, cv2.LINE_AA)
        if circulo is not None:
            cv2.polylines(img, [circulo], True, VERDE, 1, cv2.LINE_AA)
            cv2.drawMarker(img, centro, VERDE, cv2.MARKER_CROSS, 10, 2)
        pts = np.array([q for tq, q in ruta if tq <= t], np.int32)
        if len(pts) > 1:
            cv2.polylines(img, [pts], False, CIAN, 2, cv2.LINE_AA)
        if len(pts):
            cv2.circle(img, tuple(int(v) for v in pts[-1]), 4, CIAN, -1, cv2.LINE_AA)
        _texto(img, titulo, (8, 18))
        linea = f"t {t - t0:5.1f} s"
        if "paso" in estado:
            acc = estado.get("accion")
            linea += f"   paso {estado['paso']}"
            if acc is not None:
                linea += f"  {ACCIONES[acc] if acc < len(ACCIONES) else 'fin'}"
        if estado.get("d") is not None:
            linea += f"   d {estado['d']:.2f} m"
        _texto(img, linea, (8, alto - 10))
        p.stdin.write(img.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg no pudo armar el GIF")
    return destino


def guardar_crudo(carpeta, cuadros, eventos, objetivo, d_exito, titulo, geo=None, cajas=()):
    """Guarda los cuadros, los eventos y la pose de la cámara en la carpeta del episodio, para rearmar el GIF."""
    carpeta = Path(carpeta)
    np.savez(carpeta / "video.npz", t=np.array([t for t, _ in cuadros]),
             jpeg=np.array([np.frombuffer(j, np.uint8) for _, j in cuadros], dtype=object))
    camara = {"R": geo.R.tolist(), "t": geo.t.tolist()} if geo is not None and geo.R is not None else None
    (carpeta / "eventos.json").write_text(json.dumps({"objetivo": objetivo, "d_exito": d_exito, "titulo": titulo,
                                                      "camara": camara, "cajas": list(cajas), "eventos": eventos}),
                                       encoding="utf-8")


def tramos(carpeta):
    """Las carpetas de un episodio que siguió con `continuar` (pc_en_el_lazo.py), de la primera a `carpeta`, con el
    paso del episodio en el que empieza cada una."""
    carpeta = Path(carpeta)
    v = []
    while True:
        meta = json.loads((carpeta / "meta.json").read_text(encoding="utf-8"))
        sigue = meta.get("continua")
        v.append((carpeta, sigue["paso_offset"] if sigue else 0))
        if not sigue:
            return v[::-1]
        carpeta = carpeta.parent.parent / sigue["carpeta"]


def unir_tramos(lista):
    """Cuadros y eventos de los tramos, uno detrás del otro: cada tramo empieza 0,1 s después del final del anterior
    (la pausa entre tramos no se ve) y sus pasos llevan el desplazamiento del tramo."""
    cuadros, eventos = [], []
    for carpeta, offset in lista:
        v = np.load(carpeta / "video.npz", allow_pickle=True)
        ev = json.loads((carpeta / "eventos.json").read_text(encoding="utf-8"))
        t = v["t"].astype(float)
        if not len(t):
            continue
        corr = cuadros[-1][0] + 0.1 - t[0] if cuadros else 0.0
        cuadros += [(float(ti) + corr, bytes(j)) for ti, j in zip(t, v["jpeg"])]
        for te, e in ev["eventos"]:
            e = dict(e)
            if "paso" in e:
                e["paso"] += offset
            eventos.append((te + corr, e))
    return cuadros, eventos


def armar_gif_completo(carpeta, geo=None):
    """episodio_completo.gif en la carpeta del último tramo. geo: la de la cámara al armarlo (si es None, la del
    eventos.json del último tramo). Devuelve (ruta, cuadros)."""
    carpeta = Path(carpeta)
    lista = tramos(carpeta)
    cuadros, eventos = unir_tramos(lista)
    ev = json.loads((carpeta / "eventos.json").read_text(encoding="utf-8"))
    if geo is None and ev.get("camara"):
        from localizador import Geometria, ARENA
        geo = Geometria(ARENA)
        geo.R, geo.t = np.array(ev["camara"]["R"]), np.array(ev["camara"]["t"])
    meta0 = json.loads((lista[0][0] / "meta.json").read_text(encoding="utf-8"))
    titulo = f"ep {meta0['episodio']}" + (f"  disp. {meta0['disposicion']}" if meta0.get("disposicion") else "") + (
        f"  {len(lista)} tramos" if len(lista) > 1 else "")
    # Las cajas del último tramo que las haya medido (10/12/2026: al reabrir la cámara el foco bajó y el tramo 2 no
    # vio sus marcadores; las cajas no se habían movido).
    cajas = next((c for c in (json.loads((t / "eventos.json").read_text(encoding="utf-8")).get("cajas")
                              for t, _ in reversed(lista)) if c), [])
    ruta = armar_gif(cuadros, carpeta / "episodio_completo.gif", geo, ev["objetivo"], ev["d_exito"], eventos, titulo,
                     cajas=cajas)
    return ruta, len(cuadros)


def main():
    from localizador import Geometria, ARENA
    carpeta = Path(sys.argv[1])
    if "--completo" in sys.argv[2:]:
        return print(armar_gif_completo(carpeta))
    v = np.load(carpeta / "video.npz", allow_pickle=True)
    cuadros = list(zip(v["t"].tolist(), [bytes(j) for j in v["jpeg"]]))
    ev = json.loads((carpeta / "eventos.json").read_text(encoding="utf-8"))
    geo = Geometria(ARENA)
    if ev.get("camara"):
        geo.R, geo.t = np.array(ev["camara"]["R"]), np.array(ev["camara"]["t"])
    print(armar_gif(cuadros, carpeta / "episodio.gif", geo if geo.R is not None else None, ev["objetivo"],
                    ev["d_exito"], [tuple(e) for e in ev["eventos"]], ev["titulo"], cajas=ev.get("cajas", [])))


if __name__ == "__main__":
    main()
