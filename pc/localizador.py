"""Localizador (plan, 13.9): pose del robot y del objetivo con la cámara cenital y los AprilTag 36h11.

- La lente calibrada sale de `pc/calibracion/lente_setup_A.json`; la arena y los marcadores, de
  `pc/calibracion/arena_setup_A.json`.
- La pose de la cámara se calcula al empezar la sesión con los cuatro marcadores de las esquinas (16 puntos).
- El robot: se intersecan los rayos de las cuatro esquinas de su marcador (ID 4) con el plano a la altura del
  marcador. El centro es la posición; del borde de abajo al de arriba, el rumbo.
- El objetivo (ID 5): lo mismo con el plano del piso.
- Un pedido de pose se contesta con un cuadro capturado después de recibirlo (13.1). La hora de captura sale
  de la marca de tiempo de cada cuadro en ffmpeg (ver `Camara`).

Prueba sin el robot:

    python pc/localizador.py                       la cámara en vivo: calibra y muestra las poses cada 0,5 s
    python pc/localizador.py --imagen foto.jpg     una imagen guardada (no escribe nada)

No guarda imágenes.
"""
import argparse
import collections
import json
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

AQUI = Path(__file__).resolve().parent
CAL = AQUI / "calibracion"
ARENA = CAL / "arena_setup_A.json"
CAMARA = "Logitech StreamCam"


def detector():
    """El detector ajustado para esta cámara (7/12/2026): ventanas de umbral de 3 a 53 px y esquinas subpíxel.

    errorCorrectionRate 1.0 (8/12): con el foco blando, el marcador del robot aparecía como candidato pero con bits
    mal leídos y se descartaba (0 de 6 cuadros). Con 1.0 corrige hasta 5 bits (36h11 tiene distancia mínima 11):
    6 de 6, la misma pose donde los dos lo veían y ningún ID falso en 27 imágenes."""
    A = cv2.aruco
    par = A.DetectorParameters()
    par.adaptiveThreshWinSizeMin = 3
    par.adaptiveThreshWinSizeMax = 53
    par.adaptiveThreshWinSizeStep = 4
    par.cornerRefinementMethod = A.CORNER_REFINE_SUBPIX
    par.errorCorrectionRate = 1.0
    return A.ArucoDetector(A.getPredefinedDictionary(A.DICT_APRILTAG_36h11), par)


def detectar(det, gris, roi=None, ids=None):
    """{id: esquinas (4, 2) en píxeles de la imagen completa, en el orden de OpenCV}."""
    x0 = y0 = 0
    if roi is not None:
        x0, y0, x1, y1 = roi
        gris = gris[y0:y1, x0:x1]
    esq, encontrados, _ = det.detectMarkers(gris)
    r = {}
    if encontrados is not None:
        for q, i in zip(esq, encontrados.ravel()):
            i = int(i)
            if ids is None or i in ids:
                r[i] = q.reshape(4, 2).astype(np.float64) + (x0, y0)
    return r


def _local(lado):
    h = lado / 2
    return np.array([[-h, h], [h, h], [h, -h], [-h, -h]])  # arriba-izq., arriba-der., abajo-der., abajo-izq.


def caja(centro, giro_rad, largo, ancho, alto, id_marcador=None):
    """Una caja en el marco de la arena: el largo va en la dirección giro_rad. Las esquinas son las de la base."""
    c = np.asarray(centro, float)
    u, v = np.array([np.cos(giro_rad), np.sin(giro_rad)]), np.array([-np.sin(giro_rad), np.cos(giro_rad)])
    esq = np.array([c + sx * largo / 2 * u + sy * ancho / 2 * v for sx, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1))])
    return {"id": id_marcador, "centro": [float(c[0]), float(c[1])], "giro_rad": float(giro_rad), "largo": largo,
            "ancho": ancho, "alto": alto, "esquinas": esq.tolist()}


def caja_blanca(gris, geo, alto, tags=(), umbral=200, lados=(0.08, 0.32)):
    """La caja de tapa blanca más grande (cajas_blancas), o None."""
    v = cajas_blancas(gris, geo, alto, tags, 1, umbral, lados)
    return v[0] if v else None


def cajas_blancas(gris, geo, alto, tags=(), n=1, umbral=200, lados=(0.08, 0.32)):
    """Cajas de tapa blanca, sin marcador legible: las manchas claras con forma de rectángulo que no contienen ningún
    marcador detectado (tags: {id: esquinas}) y cuya tapa, cortada con el plano a la altura `alto`, tiene los lados
    entre `lados` y cae dentro de la arena. Devuelve hasta n cajas (caja(...)), de la más grande a la más chica. Dos
    cajas a menos de unos 15 píxeles (1–2 cm) se ven como una sola mancha y no pasan el control de forma."""
    m = (gris > umbral).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    centros = [np.asarray(e, float).mean(axis=0) for e in tags.values()]
    ancho_a, alto_a = geo.arena["ancho_m"], geo.arena["alto_m"]
    validas = []
    for k in cnts:
        area = cv2.contourArea(k)
        if area < 2000:
            continue
        rect = cv2.minAreaRect(k)
        if area / max(rect[1][0] * rect[1][1], 1) < 0.8:
            continue
        if any(cv2.pointPolygonTest(k, (float(c[0]), float(c[1])), False) >= 0 for c in centros):
            continue
        P = geo.al_plano(cv2.boxPoints(rect), alto)[:, :2]
        l = sorted(np.linalg.norm(P[i] - P[(i + 1) % 4]) for i in range(4))
        cen = P.mean(axis=0)
        if not (lados[0] <= l[0] and l[3] <= lados[1]):
            continue
        if not (0.05 < cen[0] < ancho_a - 0.05 and 0.05 < cen[1] < alto_a - 0.05):
            continue
        validas.append((area, P))
    salida = []
    for _, P in sorted(validas, key=lambda v: -v[0])[:n]:
        a, b = P[1] - P[0], P[2] - P[1]
        largo_v, ancho_v = (a, b) if np.linalg.norm(a) >= np.linalg.norm(b) else (b, a)
        giro = float(np.arctan2(largo_v[1], largo_v[0]))
        giro = (giro + np.pi / 2) % np.pi - np.pi / 2   # la dirección del largo, entre -90° y 90°
        salida.append(caja(P.mean(axis=0), giro, float(np.linalg.norm(largo_v)), float(np.linalg.norm(ancho_v)), alto))
    return salida


class Geometria:
    def __init__(self, arena=ARENA):
        arena = Path(arena)
        self.arena = json.loads(arena.read_text(encoding="utf-8"))
        L = json.loads((arena.parent / self.arena["lente"]).read_text(encoding="utf-8"))
        self.K, self.D = np.array(L["K"], float), np.array(L["dist"], float)
        self.tam_imagen = tuple(L["imagen"])
        self.R = self.t = self.C = None
        self.informe = None

    def esquinas_mundo(self, i):
        e = self.arena["esquinas"]
        tag = e["tags"][str(i)]
        th = np.radians(tag["giro_deg"])
        c, s = np.cos(th), np.sin(th)
        P = _local(e["lado_m"]) @ np.array([[c, s], [-s, c]]) + tag["centro"]
        return np.column_stack([P, np.zeros(4)])

    def calibrar(self, detecciones):
        """Pose de la cámara con los marcadores de las esquinas. detecciones: lista de {id: esquinas} de varios
        cuadros; se usa la mediana de cada esquina."""
        ids = [int(i) for i in self.arena["esquinas"]["tags"]]
        med = {}
        for i in ids:
            v = [d[i] for d in detecciones if i in d]
            if v:
                med[i] = np.median(np.array(v), axis=0)
        if len(med) < 3:
            raise RuntimeError(f"se ven {len(med)} de los 4 marcadores de las esquinas ({sorted(med)}); hacen falta 3")
        obj = np.vstack([self.esquinas_mundo(i) for i in med])
        img = np.vstack([med[i] for i in med])
        ok, rv, tv = cv2.solvePnP(obj, img, self.K, self.D, flags=cv2.SOLVEPNP_IPPE)
        rv, tv = cv2.solvePnPRefineLM(obj, img, self.K, self.D, rv, tv)
        R = cv2.Rodrigues(rv)[0]
        proy = cv2.projectPoints(obj, rv, tv, self.K, self.D)[0].reshape(-1, 2)
        err = np.linalg.norm(proy - img, axis=1)
        self.R, self.t = R, tv.ravel()
        self.C = -R.T @ self.t
        eje = R.T @ np.array([0, 0, 1.0])
        self.informe = {
            "marcadores": sorted(med),
            "error_px": {str(i): float(err[k * 4:(k + 1) * 4].max()) for k, i in enumerate(med)},
            "error_rms_px": float(np.sqrt(np.mean(err ** 2))),
            "altura_lente_m": float(self.C[2]),
            "inclinacion_deg": float(np.degrees(np.arccos(-eje[2]))),
            "lente_sobre_el_piso_m": [float(self.C[0]), float(self.C[1])],
            "esquinas_con_cinta": bool(self.arena["esquinas"].get("medido_con_cinta")),
        }
        return self.informe

    def ajustar_esquinas(self, detecciones):
        """Mientras no estén medidas con cinta: ajusta en conjunto la pose de la cámara y la posición y el giro de
        los marcadores de las esquinas, con el lado conocido (como capturas_camara/medir_esquinas.py). Conserva el
        centro del primer marcador y toma la dirección del primero al segundo como eje x. Cambia la arena en
        memoria y devuelve el informe de la calibración con las posiciones nuevas."""
        from scipy.optimize import least_squares
        e = self.arena["esquinas"]
        ids = sorted(int(i) for i in e["tags"])
        med = {}
        for i in ids:
            v = [d[i] for d in detecciones if i in d]
            if not v:
                raise RuntimeError(f"no se ve el marcador {i}: hacen falta los cuatro para ajustar")
            med[i] = np.median(np.array(v), axis=0)
        self.calibrar(detecciones)
        rv0 = cv2.Rodrigues(self.R)[0].ravel()
        c0 = np.array(e["tags"][str(ids[0])]["centro"], float)
        ini = [*rv0, *self.t]
        for k, i in enumerate(ids):
            tag = e["tags"][str(i)]
            d = np.array(tag["centro"], float) - c0
            th = np.radians(tag["giro_deg"])
            ini += [th] if k == 0 else ([d[0], th] if k == 1 else [d[0], d[1], th])
        lado = e["lado_m"]

        def tags_de(v):
            r, j = {}, 6
            for k, i in enumerate(ids):
                if k == 0:
                    r[i], j = (0.0, 0.0, v[j]), j + 1
                elif k == 1:
                    r[i], j = (v[j], 0.0, v[j + 1]), j + 2
                else:
                    r[i], j = (v[j], v[j + 1], v[j + 2]), j + 3
            return r

        def puntos(dx, dy, th):
            c, s = np.cos(th), np.sin(th)
            return np.column_stack([_local(lado) @ np.array([[c, s], [-s, c]]) + c0 + (dx, dy), np.zeros(4)])

        def residuos(v):
            t = tags_de(v)
            obj = np.vstack([puntos(*t[i]) for i in ids])
            proy = cv2.projectPoints(obj, v[:3], v[3:6], self.K, self.D)[0].reshape(-1, 2)
            return (proy - np.vstack([med[i] for i in ids])).ravel()

        sol = least_squares(residuos, np.array(ini, float))
        for i, (dx, dy, th) in tags_de(sol.x).items():
            e["tags"][str(i)] = {"centro": [round(float(c0[0] + dx), 4), round(float(c0[1] + dy), 4)],
                                 "giro_deg": round(float(np.degrees(np.arctan2(np.sin(th), np.cos(th)))), 2)}
        return self.calibrar(detecciones)

    def guardar_arena(self, ruta, nota):
        self.arena["esquinas"]["nota"] = nota
        Path(ruta).write_text(json.dumps(self.arena, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    def al_plano(self, px, z):
        """Puntos de la imagen (N, 2) -> puntos del plano horizontal z del marco de la arena (N, 3)."""
        n = cv2.undistortPoints(np.asarray(px, float).reshape(-1, 1, 2), self.K, self.D).reshape(-1, 2)
        d = (self.R.T @ np.column_stack([n, np.ones(len(n))]).T).T
        s = (z - self.C[2]) / d[:, 2]
        return self.C + s[:, None] * d

    def pose_robot(self, esq):
        r = self.arena["robot"]
        P = self.al_plano(esq, r["altura_m"])[:, :2]
        centro = P.mean(axis=0)
        frente = (P[0] + P[1]) / 2 - (P[3] + P[2]) / 2
        psi = float(np.arctan2(frente[1], frente[0]))
        dx, dy = r.get("desplazamiento_m", (0.0, 0.0))
        c, s = np.cos(psi), np.sin(psi)
        eje = centro + dx * np.array([c, s]) + dy * np.array([-s, c])
        lado = float(np.mean([np.linalg.norm(P[k] - P[(k + 1) % 4]) for k in range(4)]))
        return float(eje[0]), float(eje[1]), psi, lado

    def punto(self, esq, z):
        return tuple(float(v) for v in self.al_plano(esq, z)[:, :2].mean(axis=0))


class Camara:
    """La cámara por ffmpeg (DirectShow, MJPEG 1080p a 60 cuadros/s): el OpenCV del venv no la abre. Un hilo lee sin parar y
    guarda el último cuadro en gris, con su número y la hora de llegada.

    Otro hilo lee el registro de ffmpeg: el filtro showinfo da la marca de tiempo de cada cuadro, la hora de la PC en
    que ffmpeg lo recibe del driver (-use_video_device_timestamps 0: las marcas de la cámara derivan 2,8 ms/s). La
    llegada menos esa marca es un desfase fijo más la cola que haya en la cadena dshow → ffmpeg → pipe → Python. El
    menor desfase visto es la referencia sin cola. Con eso, `captura(n)` estima cuándo se capturó el cuadro n y
    `cola_ms(n)` cuánto esperó. El 8/12, en el A3, una cola de ~0,5 s que no se vaciaba le pasó al robot poses de un
    paso antes.

    Copia en color para los GIF de los episodios: ffmpeg manda por TCP local una segunda salida chica (por omisión
    640 × 360 a 10 cuadros/s) y un tercer hilo la guarda en JPEG mientras se graba (`grabar`, `dejar_de_grabar`).
    No sale de la PC: queda en la carpeta del episodio, que git ignora."""

    RE_SHOWINFO = re.compile(rb"\bn:\s*(\d+)\s+pts:\s*-?\d+\s+pts_time:\s*(-?[0-9.]+)")

    def __init__(self, dispositivo=CAMARA, ancho=1920, alto=1080, fps=60, video=(640, 360, 10)):
        # MJPEG 1080p a 60: probado el 8/12. video: (ancho, alto, cuadros/s) de la copia en color, o None.
        self.exe = shutil.which("ffmpeg")
        if not self.exe:
            raise SystemExit("no encuentro ffmpeg en el PATH")
        self.dispositivo, self.ancho, self.alto, self.fps, self.video = dispositivo, ancho, alto, fps, video
        self.n, self.t, self.cuadro = 0, 0.0, None
        self._grab = None                                                   # [(perf_counter, jpeg)] al grabar
        self._previo = collections.deque(maxlen=video[2] if video else 1)  # el último segundo, para empezar con él
        self._cond = threading.Condition()
        self._vivo = True
        self.proc = None
        self._abrir()

    def _abrir(self):
        cmd = [self.exe, "-hide_banner", "-nostdin", "-nostats", "-loglevel", "info", "-f", "dshow", "-rtbufsize", "64M",
               "-vcodec", "mjpeg", "-video_size", f"{self.ancho}x{self.alto}", "-framerate", str(self.fps),
               "-use_video_device_timestamps", "0", "-i", f"video={self.dispositivo}", "-fps_mode", "passthrough", "-vf", "showinfo=checksum=0",
               "-pix_fmt", "gray", "-f", "rawvideo", "-"]
        srv = None
        if self.video:
            va, vh, vf = self.video
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.bind(("127.0.0.1", 0))
            srv.listen(1)
            srv.settimeout(10.0)
            cmd += ["-vf", f"fps={vf},scale={va}:{vh}", "-pix_fmt", "bgr24", "-f", "rawvideo",
                    f"tcp://127.0.0.1:{srv.getsockname()[1]}"]
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                bufsize=self.ancho * self.alto * 2)
        with self._cond:
            self.proc = proc
            self._n0 = self.n          # los cuadros de este ffmpeg son n0 + 1, n0 + 2, ...
            self._pts, self._llegada, self._desfase = {}, {}, {}
            self._base = None          # el menor desfase (llegada - pts) visto: la referencia sin cola
            self._registro = collections.deque(maxlen=20)  # líneas del registro que no son de showinfo
        threading.Thread(target=self._leer, args=(proc,), daemon=True, name="camara").start()
        threading.Thread(target=self._leer_registro, args=(proc,), daemon=True, name="camara-registro").start()
        if srv is not None:
            threading.Thread(target=self._leer_video, args=(proc, srv), daemon=True, name="camara-video").start()
        if self.siguiente(self.n, espera=8.0) is None:
            err = "\n".join(self._registro) if proc.poll() is not None else ""
            self.cerrar()
            raise SystemExit(f"la cámara '{self.dispositivo}' no entrega cuadros. {err}".strip())

    def _unir(self, n):
        """Con la llegada y la marca de tiempo del cuadro n, su desfase. Se llama con el candado tomado."""
        if n in self._pts and n in self._llegada:
            d = self._llegada[n] - self._pts[n]
            self._desfase[n] = d
            self._base = d if self._base is None else min(self._base, d)
            for v in (self._pts, self._llegada, self._desfase):
                for k in [k for k in v if k < n - 300]:
                    del v[k]

    def _leer(self, proc):
        n = self.ancho * self.alto
        while self._vivo and self.proc is proc:
            buf = proc.stdout.read(n)
            if not buf or len(buf) < n:
                break
            img = np.frombuffer(buf, np.uint8).reshape(self.alto, self.ancho)
            with self._cond:
                if self.proc is not proc:
                    break
                self.n += 1
                self.t = time.time()
                self.cuadro = img
                self._llegada[self.n] = time.perf_counter()
                self._unir(self.n)
                self._cond.notify_all()

    def _leer_registro(self, proc):
        for linea in iter(proc.stderr.readline, b""):
            m = self.RE_SHOWINFO.search(linea)
            with self._cond:
                if self.proc is not proc:
                    break
                if not m:
                    self._registro.append(linea.decode(errors="replace").rstrip())
                    continue
                k = self._n0 + int(m.group(1)) + 1
                self._pts[k] = float(m.group(2))
                self._unir(k)
                self._cond.notify_all()

    def _leer_video(self, proc, srv):
        try:
            con, _ = srv.accept()
        except OSError:
            return
        finally:
            srv.close()
        va, vh, _ = self.video
        n = va * vh * 3
        buf = bytearray(n)
        vista = memoryview(buf)
        with con:
            while self._vivo and self.proc is proc:
                k = 0
                while k < n:
                    try:
                        r = con.recv_into(vista[k:], n - k)
                    except OSError:
                        return
                    if not r:
                        return
                    k += r
                t = time.perf_counter()
                ok, jpg = cv2.imencode(".jpg", np.frombuffer(buf, np.uint8).reshape(vh, va, 3),
                                       [cv2.IMWRITE_JPEG_QUALITY, 85])
                if not ok:
                    continue
                with self._cond:
                    (self._grab if self._grab is not None else self._previo).append((t, jpg.tobytes()))

    def grabar(self):
        """Empieza a guardar la copia en color, con el último segundo antes de la llamada."""
        with self._cond:
            self._grab = list(self._previo)

    def dejar_de_grabar(self):
        """Termina la grabación y devuelve [(time.perf_counter(), jpeg)]."""
        with self._cond:
            g, self._grab = self._grab, None
            self._previo.clear()
        return g or []

    def _esperar_desfase(self, n, espera):
        """(llegada, cola en s) del cuadro n, esperando su marca de tiempo hasta `espera` s; (None, None) si no hay."""
        fin = time.time() + espera
        with self._cond:
            while n not in self._desfase:
                resto = fin - time.time()
                if resto <= 0 or n <= self._n0:
                    return None, None
                self._cond.wait(resto)
            return self._llegada[n], self._desfase[n] - self._base

    def captura(self, n, espera=0.2):
        """Hora estimada de captura del cuadro n, en time.perf_counter(); None si no llegó su marca de tiempo."""
        llegada, cola = self._esperar_desfase(n, espera)
        return None if llegada is None else llegada - cola

    def cola_ms(self, n=None, espera=0.2):
        """Cuánto esperó el cuadro n (por omisión el último) en la cadena, por encima del mínimo visto."""
        _, cola = self._esperar_desfase(self.n if n is None else n, espera)
        return None if cola is None else 1000 * cola

    def reiniciar(self):
        """Cierra ffmpeg y lo vuelve a abrir: vacía cualquier cola. Tarda uno o dos segundos."""
        viejo = self.proc
        with self._cond:
            self.proc = None
        try:
            viejo.kill()
        except OSError:
            pass
        self._abrir()

    def siguiente(self, despues_de, espera=1.0):
        """(n, t, cuadro) del primer cuadro con número mayor que despues_de, o None."""
        fin = time.time() + espera
        with self._cond:
            while self.n <= despues_de:
                resto = fin - time.time()
                if resto <= 0:
                    return None
                self._cond.wait(resto)
            return self.n, self.t, self.cuadro

    def cerrar(self):
        self._vivo = False
        try:
            self.proc.kill()
        except (OSError, AttributeError):
            pass


class Localizador:
    def __init__(self, camara, geo, objetivo_fijo=None):
        self.cam, self.geo = camara, geo
        self.det = detector()
        self.id_robot = geo.arena["robot"]["id"]
        self.id_obj = geo.arena["objetivo"]["id"]
        self.objetivo = tuple(objetivo_fijo) if objetivo_fijo is not None else None
        self.objetivo_fijo = objetivo_fijo is not None
        self.ultimo_px = None
        self.ultima = None  # la última pose del robot entregada
        self._lock = threading.Lock()

    def _cuadros(self, n, espera=2.0):
        ult = self.cam.n
        for _ in range(n):
            r = self.cam.siguiente(ult, espera)
            if r is None:
                break
            ult = r[0]
            yield r

    def calibrar(self, n=10):
        with self._lock:
            dets = [detectar(self.det, c) for _, _, c in self._cuadros(n)]
            return self.geo.calibrar(dets)

    def ajustar_esquinas(self, n=15):
        with self._lock:
            dets = [detectar(self.det, c) for _, _, c in self._cuadros(n)]
            return self.geo.ajustar_esquinas(dets)

    def medir_objetivo(self, n=5):
        """Posición del ID 5 (mediana de n cuadros). Con un objetivo fijo dado por la línea de comandos, ese."""
        if self.objetivo_fijo:
            return self.objetivo
        with self._lock:
            v = []
            for _, _, c in self._cuadros(n):
                d = detectar(self.det, c, ids={self.id_obj})
                if self.id_obj in d:
                    v.append(self.geo.punto(d[self.id_obj], self.geo.arena["objetivo"]["altura_m"]))
            if not v:
                return None
            self.objetivo = tuple(float(c) for c in np.median(np.array(v), axis=0))
            return self.objetivo

    def medir_obstaculo(self, largo, ancho, alto, id_marcador=6, n=5):
        """Caja con un marcador arriba, centrado, con los bordes paralelos a los de la caja y el borde de arriba
        (según OpenCV) a lo largo de la caja. Devuelve {centro, giro_rad, largo, ancho, alto, esquinas (4 × 2, en el
        piso)} con la mediana de n cuadros, o None si no se ve el marcador.

        Si el marcador no se lee en el cuadro, lo busca en el cuadro ampliado al doble (8/12/2026): un marcador de 7 cm
        sobre una caja en el centro de la arena sale chico y borroso, y así sí se lee."""
        with self._lock:
            c, a = [], []
            for _, _, cuadro in self._cuadros(n):
                d = detectar(self.det, cuadro, ids={id_marcador})
                if id_marcador not in d:
                    grande = cv2.resize(cuadro, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
                    d = {k: (q + 0.5) / 2 - 0.5 for k, q in detectar(self.det, grande, ids={id_marcador}).items()}
                if id_marcador in d:
                    P = self.geo.al_plano(d[id_marcador], alto)[:, :2]
                    frente = (P[0] + P[1]) / 2 - (P[3] + P[2]) / 2
                    c.append(P.mean(axis=0))
                    a.append(np.arctan2(frente[1], frente[0]))
            if not c:
                return None
        centro = np.median(np.array(c), axis=0)
        giro = float(np.arctan2(np.median(np.sin(a)), np.median(np.cos(a))))
        return caja(centro, giro, largo, ancho, alto, id_marcador)

    def medir_cajas_blancas(self, alto, cajas=1, n=5):
        """Hasta `cajas` cajas de tapa blanca (cajas_blancas) en la mediana de n cuadros."""
        with self._lock:
            cs = [c for _, _, c in self._cuadros(n)]
        g = np.median(np.array(cs), axis=0).astype(np.uint8)
        return cajas_blancas(g, self.geo, alto, detectar(self.det, g), cajas)

    def _buscar_robot(self, cuadro):
        if self.ultimo_px is not None:
            cx, cy = self.ultimo_px
            m = 320
            roi = (max(0, int(cx) - m), max(0, int(cy) - m), min(cuadro.shape[1], int(cx) + m),
                   min(cuadro.shape[0], int(cy) + m))
            d = detectar(self.det, cuadro, roi, ids={self.id_robot})
            if self.id_robot in d:
                return d[self.id_robot]
        d = detectar(self.det, cuadro, ids={self.id_robot})
        return d.get(self.id_robot)

    def pedir_pose(self, cuadros=3, espera=1.0):
        """Pose del robot con un cuadro capturado después del pedido. Prueba hasta `cuadros` cuadros. Descarta los
        capturados antes del pedido (por una cola en la cadena de la cámara) y espera uno nuevo hasta `espera` s."""
        t0 = time.time()
        p0 = time.perf_counter()
        with self._lock:
            ult = self.cam.n + 1  # el que está llegando pudo empezar a capturarse antes del pedido
            probados = descartados = 0
            cola = None
            while probados < cuadros:
                r = self.cam.siguiente(ult, 0.5)
                if r is None:
                    break
                n, t, cuadro = r
                ult = n
                cap = self.cam.captura(n) if hasattr(self.cam, "captura") else None
                if cap is not None and cap < p0:
                    descartados += 1
                    if time.perf_counter() - p0 > espera:
                        break
                    continue
                probados += 1
                cola = self.cam.cola_ms(n, 0.0) if cap is not None else None
                esq = self._buscar_robot(cuadro)
                if esq is None:
                    continue
                self.ultimo_px = esq.mean(axis=0)
                x, y, psi, lado = self.geo.pose_robot(esq)
                self.ultima = {"cuadro": n, "detectado": 1, "x": x, "y": y, "psi": psi, "lado_m": lado,
                               "t_ms": (time.time() - t0) * 1000, "cola_ms": cola, "descartados": descartados}
                return dict(self.ultima)
            self.ultimo_px = None
            return {"cuadro": ult, "detectado": 0, "t_ms": (time.time() - t0) * 1000, "cola_ms": cola,
                    "descartados": descartados}


class LocalizadorFijo:
    """Sin cámara (banco, con las ruedas en el aire): contesta siempre la misma pose."""

    def __init__(self, pose, objetivo):
        self.pose, self.objetivo = tuple(pose), tuple(objetivo)
        self.ultima = None
        self.n = 0
        self.informe = {"sin_camara": True}

    def calibrar(self, n=0):
        return self.informe

    def medir_objetivo(self, n=0):
        return self.objetivo

    def pedir_pose(self, cuadros=0):
        self.n += 1
        x, y, psi = self.pose
        self.ultima = {"cuadro": self.n, "detectado": 1, "x": x, "y": y, "psi": psi, "t_ms": 0.0}
        return dict(self.ultima)

    def cerrar(self):
        pass


def imprimir_informe(inf):
    print(f"Cámara: marcadores {inf['marcadores']}, error de reproyección {inf['error_rms_px']:.2f} px "
          f"(máximo por marcador {max(inf['error_px'].values()):.2f} px)")
    print(f"        lente a {inf['altura_lente_m']:.3f} m, inclinada {inf['inclinacion_deg']:.1f}°, sobre el punto "
          f"({inf['lente_sobre_el_piso_m'][0]:+.2f}; {inf['lente_sobre_el_piso_m'][1]:+.2f}) m")
    if max(inf["error_px"].values()) > 3:
        print("  ATENCIÓN: error mayor que 3 px. ¿Se movió la cámara o algún marcador, o las posiciones del "
              "arena_*.json no son las reales?")
    if not inf["esquinas_con_cinta"]:
        print("  ATENCIÓN: las posiciones de las esquinas son provisorias (falta medirlas con cinta).")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--imagen", help="una imagen guardada en lugar de la cámara")
    ap.add_argument("--arena", default=str(ARENA))
    ap.add_argument("--camara", default=CAMARA)
    ap.add_argument("--ajustar-esquinas", action="store_true",
                    help="ajusta las posiciones de las esquinas con la imagen y las guarda en el --arena (provisorio, "
                         "hasta medirlas con cinta)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    geo = Geometria(a.arena)
    det = detector()
    if a.imagen:
        gris = cv2.imread(a.imagen, cv2.IMREAD_GRAYSCALE)
        t0 = time.time()
        d = detectar(det, gris)
        print(f"Detectados {sorted(d)} en {1000 * (time.time() - t0):.0f} ms")
        imprimir_informe(geo.calibrar([d]))
        r, o = geo.arena["robot"]["id"], geo.arena["objetivo"]["id"]
        if r in d:
            x, y, psi, lado = geo.pose_robot(d[r])
            print(f"Robot: x = {x:.3f} m, y = {y:.3f} m, psi = {np.degrees(psi):+.1f}° (lado medido {lado * 100:.1f} cm)")
        if o in d:
            print("Objetivo: x = {:.3f} m, y = {:.3f} m".format(*geo.punto(d[o], geo.arena["objetivo"]["altura_m"])))
        return
    cam = Camara(a.camara)
    loc = Localizador(cam, geo)
    try:
        imprimir_informe(loc.calibrar())
        if a.ajustar_esquinas:
            inf = loc.ajustar_esquinas()
            print("Ajuste de las esquinas con la imagen:")
            for i, t in geo.arena["esquinas"]["tags"].items():
                print(f"  ID {i}: ({t['centro'][0]:.3f}; {t['centro'][1]:.3f}) m, giro {t['giro_deg']:+.1f}°")
            imprimir_informe(inf)
            geo.guardar_arena(a.arena, "PROVISORIO. Ajustado con la imagen (pc/localizador.py --ajustar-esquinas, "
                                       f"{time.strftime('%Y-%m-%d %H:%M')}), con el ID 0 supuesto en su centro anterior y "
                                       "el eje x del ID 0 al ID 1. Reemplazar por la medición con cinta de cada centro "
                                       "en el marco de la arena y poner medido_con_cinta en true.")
            print(f"Guardado en {a.arena}")
        o = loc.medir_objetivo()
        print(f"Objetivo (ID 5): ({o[0]:.3f}; {o[1]:.3f}) m" if o else "Objetivo (ID 5): no se ve")
        while True:
            p = loc.pedir_pose()
            if p["detectado"]:
                print(f"cuadro {p['cuadro']}: x = {p['x']:.3f} y = {p['y']:.3f} psi = {np.degrees(p['psi']):+6.1f}° "
                      f"({p['t_ms']:.0f} ms)")
            else:
                print(f"cuadro {p['cuadro']}: robot no detectado ({p['t_ms']:.0f} ms)")
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        cam.cerrar()


if __name__ == "__main__":
    main()
