"""Conexión con el robot: el lazo UDP (plan, 13.6) y la administración por HTTP. Solo biblioteca estándar.

    enl = Enlace(resolver_robot())
    enl.al_pedido_pose = lambda ep, paso, intento: {...} o None
    enl.conectar()                                   # apretón de manos; arranca la recepción y el latido
    codigo, texto = enl.comando(Cmd.PRIMITIVA, accion=0, modo=Modo.MANUAL)
    enl.cerrar()

La PC empieza la conversación (HOLA) desde el puerto 4211 y el robot contesta a esa dirección. Así Windows deja
pasar las respuestas sin una regla de entrada en el firewall. El descubrimiento por difusión (`escuchar_anuncios`)
sí necesita la regla para UDP 4211 entrante.
"""
import json
import os
import queue
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import protocolo as P
from protocolo import Cmd, Tipo

RAIZ = Path(__file__).resolve().parents[1]
LATIDO_S = 0.25
ROBOT_PERDIDO_S = 3.0  # sin ESTADO del robot: se repite el apretón de manos


def leer_env(clave):
    """Un valor del .env de la raíz del repo. Nunca se imprime."""
    ruta = RAIZ / ".env"
    if ruta.exists():
        for linea in ruta.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea.startswith(clave + "="):
                return linea.split("=", 1)[1].strip().strip("'\"")
    if clave in os.environ:
        return os.environ[clave]
    raise SystemExit(f"falta {clave} en el .env de la raíz del repo")


def resolver_robot(direccion=None):
    """IP del robot: la dada, ROBOT_IP, o el nombre mDNS robot-rl2.local."""
    d = direccion or os.environ.get("ROBOT_IP") or "robot-rl2.local"
    try:
        return socket.gethostbyname(d)
    except OSError:
        raise SystemExit(f"no encuentro '{d}'. Probá con --robot <ip> (la IP sale por la consola USB del robot "
                         f"con 'estado') o con `python pc/robot.py descubrir`.")


def escuchar_anuncios(segundos=4.0, puerto=P.PUERTO_PC):
    """Robots que se anuncian por difusión (cada 2 s mientras no tienen PC). Necesita la regla del firewall."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", puerto))
    s.settimeout(0.3)
    vistos, fin = {}, time.time() + segundos
    while time.time() < fin:
        try:
            datos, (ip, _) = s.recvfrom(2048)
        except (socket.timeout, ConnectionResetError):
            continue
        m = P.leer(datos)
        if m and m[0] == Tipo.ANUNCIO:
            vistos[ip] = m[2]
    s.close()
    return vistos


class Enlace:
    def __init__(self, ip, puerto_local=P.PUERTO_PC):
        self.ip = ip
        self.dest = (ip, P.PUERTO_ROBOT)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("", puerto_local))
        self.sock.settimeout(0.2)
        self.ficha = P.ficha_hola(leer_env("OTA_PASSWORD"))
        self._seq = 0
        self._lock_tx = threading.Lock()
        self._respuestas = {}
        self._cond = threading.Condition()
        self._vivo = False
        self.latido_activo = True
        self.anuncio = None
        self.estado = None
        self.t_estado = 0.0
        self.t_anuncio = 0.0
        # Llamadas de vuelta (se ejecutan en hilos del enlace; las de pose y decisión en su propio hilo)
        self.al_pedido_pose = None      # (episodio, paso, intento) -> dict de campos de POSE, o None
        self.al_pedido_decision = None  # (episodio, paso, obs, mascara) -> 5 logits, o None
        self.al_telemetria = None       # (campos)
        self.al_cabecera = None
        self.al_fin = None
        self.al_estado = None           # (campos, estado_anterior)
        self.al_aviso = print
        self._q_pose = queue.Queue()
        self.recibidos = {}  # datagramas recibidos por IP de origen (diagnóstico: comando `hilos` del servidor)
        self._q_dec = queue.Queue()

    # --- envío ---
    def enviar(self, tipo, **campos):
        with self._lock_tx:
            self._seq += 1
            seq = self._seq
            self.sock.sendto(P.armar(tipo, seq, **campos), self.dest)
        return seq

    def _hola(self):
        self.enviar(Tipo.HOLA, ficha=self.ficha)

    # --- conexión ---
    def conectar(self, espera=6.0):
        """Apretón de manos. Devuelve el anuncio del robot."""
        self._vivo = True
        threading.Thread(target=self._rx, daemon=True, name="enlace-rx").start()
        fin = time.time() + espera
        while time.time() < fin:
            self._hola()
            t0 = time.time()
            while time.time() - t0 < 0.5:
                if self.t_anuncio:
                    break
                time.sleep(0.02)
            if self.t_anuncio:
                break
        if not self.t_anuncio:
            self._vivo = False
            raise SystemExit(f"el robot {self.ip} no contestó el HOLA. ¿Está encendido y en la misma red? ¿La clave "
                             f"del .env es la misma con la que se compiló el firmware?")
        self.t_estado = time.time()
        for destino, nombre in ((self._latido, "latido"), (self._trabajar_pose, "pose"),
                                (self._trabajar_decision, "decision")):
            threading.Thread(target=destino, daemon=True, name=f"enlace-{nombre}").start()
        return self.anuncio

    def cerrar(self):
        self._vivo = False
        time.sleep(0.3)
        self.sock.close()

    def robot_vivo(self):
        return time.time() - self.t_estado < ROBOT_PERDIDO_S

    # --- comandos ---
    def comando(self, cmd, espera=2.0, **campos):
        """Manda un COMANDO y espera la RESPUESTA. Devuelve (codigo, texto); (None, ...) si no contestó."""
        seq = self.enviar(Tipo.COMANDO, cmd=int(cmd), **campos)
        fin = time.time() + espera
        with self._cond:
            while seq not in self._respuestas:
                resto = fin - time.time()
                if resto <= 0:
                    return None, "sin respuesta del robot"
                self._cond.wait(resto)
            return self._respuestas.pop(seq)

    def parar(self):
        """PARAR por UDP, tres veces (es idempotente) y sin esperar."""
        for _ in range(3):
            self.enviar(Tipo.COMANDO, cmd=int(Cmd.PARAR))

    # --- hilos ---
    def _latido(self):
        ult_hola = 0.0
        while self._vivo:
            if self.latido_activo:
                try:
                    self.enviar(Tipo.LATIDO, t_pc_ms=int(time.monotonic() * 1000) & 0xFFFFFFFF)
                    if not self.robot_vivo() and time.time() - ult_hola > 1.0:
                        self._hola()  # el robot se reinició o perdió la PC
                        ult_hola = time.time()
                except OSError:
                    pass
            time.sleep(LATIDO_S)

    def _rx(self):
        while self._vivo:
            try:
                datos, (ip, _) = self.sock.recvfrom(2048)
            except (socket.timeout, ConnectionResetError):
                continue
            except OSError as ex:
                if not self._vivo:
                    break
                # Antes cortaba la recepción sin avisar: el 8/12 el robot se quedó sin pose inicial y el servidor no se
                # enteró del fin del episodio. Se avisa y se sigue.
                self.al_aviso(f"[enlace] error recibiendo: {ex!r}")
                time.sleep(0.05)
                continue
            self.recibidos[ip] = self.recibidos.get(ip, 0) + 1
            if ip != self.ip:
                continue
            m = P.leer(datos)
            if not m:
                continue
            tipo, _, c = m
            try:
                self._despachar(tipo, c)
            except Exception as ex:  # una llamada de vuelta con error no tiene que cortar la recepción
                self.al_aviso(f"[enlace] error atendiendo {tipo.name}: {ex!r}")

    def _despachar(self, tipo, c):
        if tipo == Tipo.ANUNCIO:
            self.anuncio, self.t_anuncio = c, time.time()
        elif tipo == Tipo.ESTADO:
            anterior = self.estado
            self.estado, self.t_estado = c, time.time()
            if self.al_estado:
                self.al_estado(c, anterior)
        elif tipo == Tipo.RESPUESTA:
            with self._cond:
                self._respuestas[c["seq_cmd"]] = (c["codigo"], c["texto"])
                if len(self._respuestas) > 200:
                    self._respuestas.pop(next(iter(self._respuestas)))
                self._cond.notify_all()
        elif tipo == Tipo.PEDIDO_POSE:
            self._q_pose.put(c)
        elif tipo == Tipo.PEDIDO_DECISION:
            self._q_dec.put(c)
        elif tipo == Tipo.TELEMETRIA and self.al_telemetria:
            self.al_telemetria(c)
        elif tipo == Tipo.CABECERA_EP and self.al_cabecera:
            self.al_cabecera(c)
        elif tipo == Tipo.FIN_EP and self.al_fin:
            self.al_fin(c)

    @staticmethod
    def _ultimo(q, primero):
        """Descarta los pedidos repetidos que se acumularon: se contesta el más nuevo."""
        c = primero
        while True:
            try:
                c = q.get_nowait()
            except queue.Empty:
                return c

    def _trabajar_pose(self):
        while self._vivo:
            try:
                c = self._q_pose.get(timeout=0.3)
            except queue.Empty:
                continue
            c = self._ultimo(self._q_pose, c)
            try:
                r = self.al_pedido_pose(c["episodio"], c["paso"], c["intento"]) if self.al_pedido_pose else None
            except Exception as ex:  # sin esto, un error mataba el hilo y el robot se quedaba sin poses
                self.al_aviso(f"[enlace] error armando la pose: {ex!r}")
                r = None
            campos = {"episodio": c["episodio"], "paso": c["paso"], "detectado": 0}
            if r:
                campos.update(r)
            self.enviar(Tipo.POSE, **campos)

    def _trabajar_decision(self):
        while self._vivo:
            try:
                c = self._q_dec.get(timeout=0.3)
            except queue.Empty:
                continue
            c = self._ultimo(self._q_dec, c)
            if not self.al_pedido_decision:
                continue
            logits = self.al_pedido_decision(c["episodio"], c["paso"], c["obs"], c["mascara"])
            if logits is not None:
                self.enviar(Tipo.DECISION, episodio=c["episodio"], paso=c["paso"], logits=[float(x) for x in logits])


class Http:
    """Administración por HTTP (plan, 13.6). Los cambios mandan la clave en X-Clave."""

    def __init__(self, ip):
        self.base = f"http://{ip}"
        self.clave = leer_env("OTA_PASSWORD")

    def _pedir(self, metodo, ruta, datos=None, cabeceras=None, espera=5.0, clave=True):
        h = dict(cabeceras or {})
        if clave:
            h["X-Clave"] = self.clave
        req = urllib.request.Request(self.base + ruta, data=datos, method=metodo, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=espera) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as ex:
            return ex.code, ex.read()

    def _json(self, metodo, ruta, **kw):
        st, cuerpo = self._pedir(metodo, ruta, **kw)
        try:
            return st, json.loads(cuerpo.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            return st, {"ok": False, "error": cuerpo.decode("utf-8", errors="replace")}

    def estado(self):
        return self._json("GET", "/estado")[1]

    def config(self):
        return self._pedir("GET", "/config")[1].decode("utf-8")

    def poner_config(self, texto):
        return self._json("PUT", "/config", datos=texto.encode(), cabeceras={"Content-Type": "text/plain"})

    def subir(self, ruta_http, nombre, datos, extra=None, espera=120.0):
        limite = uuid.uuid4().hex
        cuerpo = (f"--{limite}\r\nContent-Disposition: form-data; name=\"archivo\"; filename=\"{nombre}\"\r\n"
                  f"Content-Type: application/octet-stream\r\n\r\n").encode() + datos + f"\r\n--{limite}--\r\n".encode()
        h = {"Content-Type": f"multipart/form-data; boundary={limite}"}
        h.update(extra or {})
        return self._json("POST", ruta_http, datos=cuerpo, cabeceras=h, espera=espera)

    def subir_politica(self, ruta):
        ruta = Path(ruta)
        return self.subir("/politica", ruta.name, ruta.read_bytes(), espera=60.0)

    def revertir_politica(self):
        return self._json("POST", "/politica/revertir", espera=60.0)

    def log(self):
        st, cuerpo = self._pedir("GET", "/log", espera=10.0)
        if st != 200:
            raise RuntimeError(f"/log: {st}")
        n = P.TAMANOS[Tipo.TELEMETRIA]
        return [P.leer(cuerpo[i:i + n])[2] for i in range(0, len(cuerpo) - n + 1, n)]

    def parar(self):
        return self._json("POST", "/parar", clave=False, espera=2.0)

    def reiniciar(self):
        return self._json("POST", "/reiniciar")
