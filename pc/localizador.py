"""Localizador (plan, 13.9): pose del robot y del objetivo con la cámara cenital y los AprilTag 36h11.

- La lente calibrada sale de `pc/calibracion/lente_setup_A.json`; la arena y los marcadores, de
  `pc/calibracion/arena_setup_A.json`.
- La pose de la cámara se calcula al empezar la sesión con los cuatro marcadores de las esquinas (16 puntos).
- El robot: se intersecan los rayos de las cuatro esquinas de su marcador (ID 4) con el plano a la altura del
  marcador. El centro es la posición; del borde de abajo al de arriba, el rumbo.
- El objetivo (ID 5): lo mismo con el plano del piso.
- Un pedido de pose se contesta con un cuadro capturado después de recibirlo (13.1).

Prueba sin el robot:

    python pc/localizador.py                       la cámara en vivo: calibra y muestra las poses cada 0,5 s
    python pc/localizador.py --imagen foto.jpg     una imagen guardada (no escribe nada)

No guarda imágenes.
"""
import argparse
import json
import shutil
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
    """El detector ajustado para esta cámara (7/12/2026): ventanas de umbral de 3 a 53 px y esquinas subpíxel."""
    A = cv2.aruco
    par = A.DetectorParameters()
    par.adaptiveThreshWinSizeMin = 3
    par.adaptiveThreshWinSizeMax = 53
    par.adaptiveThreshWinSizeStep = 4
    par.cornerRefinementMethod = A.CORNER_REFINE_SUBPIX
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
    """La cámara por ffmpeg (DirectShow, MJPEG 1080p): el OpenCV del venv no la abre. Un hilo lee sin parar y
    guarda el último cuadro en gris, con su número y la hora de llegada."""

    def __init__(self, dispositivo=CAMARA, ancho=1920, alto=1080, fps=30):
        exe = shutil.which("ffmpeg")
        if not exe:
            raise SystemExit("no encuentro ffmpeg en el PATH")
        self.ancho, self.alto = ancho, alto
        cmd = [exe, "-hide_banner", "-loglevel", "error", "-f", "dshow", "-rtbufsize", "32M", "-vcodec", "mjpeg",
               "-video_size", f"{ancho}x{alto}", "-framerate", str(fps), "-i", f"video={dispositivo}",
               "-pix_fmt", "gray", "-f", "rawvideo", "-"]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=ancho * alto * 2)
        self.n, self.t, self.cuadro = 0, 0.0, None
        self._cond = threading.Condition()
        self._vivo = True
        threading.Thread(target=self._leer, daemon=True, name="camara").start()
        if self.siguiente(0, espera=8.0) is None:
            err = self.proc.stderr.read1(2000).decode(errors="replace") if self.proc.poll() is not None else ""
            self.cerrar()
            raise SystemExit(f"la cámara '{dispositivo}' no entrega cuadros. {err}".strip())

    def _leer(self):
        n = self.ancho * self.alto
        while self._vivo:
            buf = self.proc.stdout.read(n)
            if not buf or len(buf) < n:
                break
            img = np.frombuffer(buf, np.uint8).reshape(self.alto, self.ancho)
            with self._cond:
                self.n += 1
                self.t = time.time()
                self.cuadro = img
                self._cond.notify_all()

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
        except OSError:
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

    def pedir_pose(self, cuadros=3):
        """Pose del robot con un cuadro capturado después del pedido. Prueba hasta `cuadros` cuadros."""
        t0 = time.time()
        with self._lock:
            ult = self.cam.n + 1  # el que está llegando pudo empezar a capturarse antes del pedido
            for _ in range(cuadros):
                r = self.cam.siguiente(ult, 0.5)
                if r is None:
                    break
                n, t, cuadro = r
                ult = n
                esq = self._buscar_robot(cuadro)
                if esq is None:
                    continue
                self.ultimo_px = esq.mean(axis=0)
                x, y, psi, lado = self.geo.pose_robot(esq)
                self.ultima = {"cuadro": n, "detectado": 1, "x": x, "y": y, "psi": psi, "lado_m": lado,
                               "t_ms": (time.time() - t0) * 1000}
                return dict(self.ultima)
            self.ultimo_px = None
            return {"cuadro": ult, "detectado": 0, "t_ms": (time.time() - t0) * 1000}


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
