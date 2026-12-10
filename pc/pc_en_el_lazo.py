"""Servidor de la PC para los ensayos (plan, 12.3, 12.5 y 13.9): mantiene el latido, contesta los pedidos de
pose con la cámara, contesta las decisiones en modo REMOTO con la política que se le pase, inicia y cierra cada
episodio, guarda la telemetría, recalcula cada paso en Python y aplica el árbitro.

    python pc/pc_en_el_lazo.py --modo remoto                     la política del paquete activo del robot, en la PC
    python pc/pc_en_el_lazo.py --modo a_bordo                    la red corre en el robot
    python pc/pc_en_el_lazo.py --modo remoto --politica otra.pol (mismo params_hash que el paquete del robot)
    python pc/pc_en_el_lazo.py --sin-camara --pose-fija 0.4,0.3,90 --objetivo 1.2,0.9   banco, ruedas en el aire

Con el servidor andando se escriben comandos (Enter inicia un episodio; `ayuda` los lista). Ctrl+C o `q`
paran al robot antes de salir. Si este programa se cierra, el robot deja de recibir el latido y se detiene solo.
"""
import argparse
import json
import queue
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np

import contrato as C
import politicas
from arbitro import D_EXITO, arbitrar, bloqueo, texto_bloqueo
from enlace import Enlace, Http, resolver_robot
from paquete import Paquete
from protocolo import ACCIONES, SONAR_ESTADOS, Cmd, EstadoRobot, Modo, Motivo
from registrador import CARPETA, Registrador

AQUI = Path(__file__).resolve().parent
PAQUETES = AQUI / "paquetes"
MODOS = {"a_bordo": Modo.A_BORDO, "remoto": Modo.REMOTO, "fija": Modo.FIJA}
COLA_MAX_MS = 150    # cola de la cámara a partir de la que se avisa y, al iniciar un episodio, se la reinicia
SALTO_MAX_M = 0.03   # diferencia máxima entre la pose del último paso y la final con el robot quieto

AYUDA = """Comandos:
  Enter | i            iniciar un episodio
  p                    parar (también Ctrl+C)
  r                    reanudar (sale de PAUSA)
  o | o x,y            medir el objetivo (ID 5) con la cámara, o fijarlo a mano (metros, marco de la arena)
  c                    recalibrar la cámara con los marcadores de las esquinas
  ob | ob L,A,H | ob no medir la caja (ID 6 arriba); con medidas en metros, fijarlas antes; no: sin caja
  ob fija x,y,grados,L,A,H   una caja medida aparte, sin marcador (metros; grados: dirección del largo)
  ob blanca [alto] [n] n cajas de tapa blanca, sin marcador: se miden solas en cada episodio (alto en metros)
  ob marcador ID L,A,H una caja más, ubicada por su marcador (centrado y alineado; metros)
  revisar              medir objetivo, caja y robot, y controlar las reglas del banco de mapas
  foto                 guardar un cuadro en pc/ensayos/fotos/ (diagnóstico; ignorada por git)
  pose                 pedir una pose ahora
  e                    estado del robot
  av | al | re | gi [grados] | gd [grados]   primitiva suelta (con medición después)
  m                    medir sonar y pose sin moverse
  modo a_bordo|remoto|fija
  continuar EPISODIO   seguir un episodio que se paró, desde donde está el robot (tramo nuevo, mismos pasos totales)
  bloqueos no|si       si un giro o avance bloqueado (cámara) cuenta para parar al robot por atascado
  latido no|si         cortar el latido (prueba: el robot tiene que quedar en pausa)
  q                    salir"""


def grados(r):
    return float(np.degrees(r))


def a_caja(caja, x, y):
    """Distancia (m) de un punto a la base de una caja; 0 adentro."""
    c, g = caja["centro"], caja["giro_rad"]
    dx, dy = x - c[0], y - c[1]
    lx, ly = dx * np.cos(g) + dy * np.sin(g), -dx * np.sin(g) + dy * np.cos(g)
    return float(np.hypot(max(abs(lx) - caja["largo"] / 2, 0), max(abs(ly) - caja["ancho"] / 2, 0)))


def revisar_disposicion(ancho, alto, robot, objetivo, cajas=None):
    """Las reglas del banco de mapas (sim2real/LEEME.md): el objetivo a 30 cm o más de todo, el inicio (eje del robot)
    a 17 cm o más y 40 cm o más entre los dos. Además avisa (sin rechazar) si un paso entre una caja y una pared, o
    entre dos cajas, mide entre 2 y 27 cm: la disposición B los evitaba, pero el entrenamiento los tiene, porque solo
    pide que haya algún camino libre. cajas: una caja, una lista o None. Devuelve (líneas, problemas)."""
    if cajas is None:
        cajas = []
    elif isinstance(cajas, dict):
        cajas = [cajas]
    nombre = (lambda i: "la caja") if len(cajas) == 1 else (lambda i: f"la caja {i + 1}")

    def a_paredes(x, y):
        return min(x, ancho - x, y, alto - y)

    def a_cajas(x, y):
        return [a_caja(c, x, y) for c in cajas]

    lineas, mal = [], []
    for i, caja in enumerate(cajas):
        e = np.array(caja["esquinas"])
        pasos = {"la pared de los ID 0 y 3": e[:, 0].min(), "la pared de los ID 1 y 2": ancho - e[:, 0].max(),
                 "la pared cercana": e[:, 1].min(), "la pared del fondo": alto - e[:, 1].max()}
        for j in range(i):
            otra = cajas[j]
            pasos[nombre(j)] = min(min(a_caja(otra, *p) for p in e), min(a_caja(caja, *p) for p in otra["esquinas"]))
        lineas.append(f"{nombre(i)}: centro ({caja['centro'][0]:.2f}; {caja['centro'][1]:.2f}), giro "
                      f"{grados(caja['giro_rad']):+.0f}°, {100 * caja['largo']:.0f} × {100 * caja['ancho']:.0f} cm; "
                      "pasos: " + ", ".join(f"{100 * g:.0f} cm a {k}" for k, g in pasos.items()))
        for k, g in pasos.items():
            if g < -0.01:
                mal.append(f"{nombre(i)} se sale de la arena por {k}")
            elif 0.02 < g < 0.27:
                lineas.append(f"aviso: paso de {100 * g:.0f} cm entre {nombre(i)} y {k} (más angosto que 27 cm; "
                              "el entrenamiento los tiene)")
    texto_cajas = lambda ds: "".join(f", {100 * d:.0f} cm a {nombre(i)}" for i, d in enumerate(ds))
    if objetivo is not None:
        dp, dc = a_paredes(*objetivo), a_cajas(*objetivo)
        lineas.append(f"objetivo ({objetivo[0]:.2f}; {objetivo[1]:.2f}): {100 * dp:.0f} cm a las paredes" + texto_cajas(dc))
        if dp < 0.30:
            mal.append(f"objetivo a {100 * dp:.0f} cm de una pared (mínimo 30)")
        for i, d in enumerate(dc):
            if d < 0.30:
                mal.append(f"objetivo a {100 * d:.0f} cm de {nombre(i)} (mínimo 30)")
    else:
        mal.append("no hay objetivo")
    if robot is not None:
        x, y = robot[:2]
        dp, dc = a_paredes(x, y), a_cajas(x, y)
        lineas.append(f"robot ({x:.2f}; {y:.2f}; {grados(robot[2]):+.0f}°): {100 * dp:.0f} cm a las paredes"
                      + texto_cajas(dc))
        if dp < 0.17:
            mal.append(f"robot a {100 * dp:.0f} cm de una pared (mínimo 17)")
        for i, d in enumerate(dc):
            if d < 0.17:
                mal.append(f"robot a {100 * d:.0f} cm de {nombre(i)} (mínimo 17)")
        if objetivo is not None:
            d = float(np.hypot(objetivo[0] - x, objetivo[1] - y))
            lineas.append(f"del robot al objetivo: {100 * d:.0f} cm")
            k = np.linspace(0, 1, max(2, int(d / 0.005)))
            for i, caja in enumerate(cajas):
                dl = min(a_caja(caja, x + t * (objetivo[0] - x), y + t * (objetivo[1] - y)) for t in k)
                lineas.append(f"{nombre(i)} está a {100 * dl:.0f} cm de la recta entre el robot y el objetivo"
                              + (" (en el camino)" if dl <= 0.15 else " (fuera del camino: más de 15 cm)"))
            if d < 0.40:
                mal.append(f"robot a {100 * d:.0f} cm del objetivo (mínimo 40)")
    else:
        mal.append("no veo el robot")
    return lineas, mal


def texto_mascara(bits):
    return "/".join(n for k, n in enumerate(ACCIONES) if bits >> k & 1) or "-"


def buscar_paquete(paq_id):
    for ruta in sorted(PAQUETES.glob("*.pol")):
        try:
            p = Paquete(ruta)
        except ValueError:
            continue
        if p.id == paq_id:
            return ruta, p
    return None, None


class Servidor:
    def __init__(self, a):
        self.a = a
        self.ip = resolver_robot(a.robot)
        self.http = Http(self.ip)
        self.modo = MODOS[a.modo]
        self.reg = Registrador(a.carpeta)
        self.objetivo = tuple(a.objetivo) if a.objetivo else None
        self.ep_actual = None
        self.fin = threading.Event()
        self.t_ultimo_paso = 0.0
        self.eventos = []  # (perf_counter, {paso, accion, d} o {paso, x, y}) del episodio, para el GIF
        self.vigilar_bloqueos = True  # bloqueos no: los pasos bloqueados se anotan pero no paran al robot
        self.continua = None  # en un tramo de continuar: {episodio, carpeta, paso_offset} del tramo anterior
        self.obstaculo = None  # lista de cajas medidas (medir_obstaculo), o None
        self.caja_fija = None  # o una caja medida aparte (comando ob fija), sin marcador
        self.alto_caja_blanca = None  # o cajas de tapa blanca que se miden solas (comando ob blanca)
        self.n_cajas_blancas = 1
        self.cajas_marcador = {}  # id -> (largo, ancho, alto): cajas que se ubican por su marcador (comando ob marcador)
        self.politica = None
        self.paq_robot = self.ruta_paq = None
        # vigilancia de atascos durante el episodio (vigilar)
        self.params_ep = None
        self.ult_tel = None
        self.seguidos = 0
        self.atascado = None
        self.loc = None
        self.cam = None
        self.enl = None

    # --- arranque ---
    def preparar(self):
        e = self.http.estado()
        print(f"Robot {e['nombre']} en {self.ip}: firmware {e['version']}, {e['estado']}, pack {e['v_pack']:.2f} V, "
              f"RSSI {e['rssi']} dBm")
        pq = e["paquete"]
        if pq["hay"]:
            self.ruta_paq, self.paq_robot = buscar_paquete(pq["id"])
            ap = pq["autoprueba"]
            print(f"Paquete del robot: {pq['id']} ({pq['nivel']}), autoprueba: {ap['detalle']}")
            if self.paq_robot is None:
                print(f"  ATENCIÓN: no encuentro el paquete {pq['id']} en {PAQUETES}: sin él no se puede recalcular.")
            if not ap["ok"]:
                print("  ATENCIÓN: la autoprueba no pasó: el robot no va a iniciar episodios.")
        else:
            print("El robot no tiene paquete de política: solo primitivas sueltas. Subilo con "
                  "`python pc/robot.py politica subir pc/paquetes/<archivo>.pol`.")
        self.elegir_politica()
        if self.a.sin_camara:
            from localizador import LocalizadorFijo
            if not (self.a.pose_fija and self.objetivo):
                raise SystemExit("--sin-camara necesita --pose-fija x,y,grados y --objetivo x,y")
            x, y, g = self.a.pose_fija
            self.loc = LocalizadorFijo((x, y, np.radians(g)), self.objetivo)
            print(f"Sin cámara: la pose es siempre ({x}; {y}; {g}°) y el objetivo {self.objetivo}.")
        else:
            from localizador import Camara, Geometria, Localizador, imprimir_informe
            geo = Geometria(self.a.arena)
            print(f"Abriendo la cámara «{self.a.camara}»...")
            self.cam = Camara(self.a.camara)
            self.loc = Localizador(self.cam, geo, self.objetivo)
            imprimir_informe(self.loc.calibrar())
            self.medir_objetivo()

    def elegir_politica(self):
        self.politica = None
        if self.modo != Modo.REMOTO:
            return
        fuente = self.a.politica or (str(self.ruta_paq) if self.ruta_paq else None)
        if not fuente:
            print("  ATENCIÓN: modo REMOTO sin política (no hay paquete en el robot ni --politica).")
            return
        self.politica = politicas.cargar(fuente)
        if self.paq_robot is not None and self.politica.params_hash not in (None, self.paq_robot.params_hash):
            raise SystemExit(f"la política {self.politica.nombre} se entrenó con otros parámetros del contrato que el "
                             f"paquete del robot ({self.paq_robot.id}): params_hash distinto.")
        print(f"Política en la PC: {self.politica.nombre}")

    def medir_objetivo(self):
        o = self.loc.medir_objetivo()
        if o is None:
            print("Objetivo: no veo el ID 5. Ponelo en la arena y escribí `o`, o fijalo con `o x,y`.")
        else:
            self.objetivo = tuple(float(v) for v in o)
            print(f"Objetivo: ({self.objetivo[0]:.3f}; {self.objetivo[1]:.3f}) m")

    def conectar(self):
        self.enl = Enlace(self.ip)
        self.enl.al_pedido_pose = self.al_pedido_pose
        self.enl.al_pedido_decision = self.al_pedido_decision
        self.enl.al_telemetria = self.al_telemetria
        self.enl.al_cabecera = self.reg.poner_cabecera
        self.enl.al_fin = self.al_fin
        self.enl.al_estado = self.al_estado
        self.enl.conectar()
        print("Conectado: latido cada 250 ms. Escribí `ayuda` para ver los comandos.")

    # --- llamadas del enlace ---
    def al_pedido_pose(self, ep, paso, intento):
        r = self.loc.pedir_pose()
        campos = {"cuadro": r["cuadro"], "detectado": r["detectado"]}
        if r["detectado"]:
            campos.update(x=r["x"], y=r["y"], psi=r["psi"])
        if paso == 0 and ep == self.ep_actual and self.objetivo is not None:
            campos.update(hay_objetivo=1, obj_x=self.objetivo[0], obj_y=self.objetivo[1])
        self.reg.pose(dict(r, episodio=ep, paso=paso, intento=intento))
        if r["detectado"] and ep == self.ep_actual:
            self.eventos.append((time.perf_counter(), {"paso": paso, "x": float(r["x"]), "y": float(r["y"])}))
        if not r["detectado"] and ep == self.ep_actual:
            print(f"  [pose] paso {paso}, pedido {intento}: el robot no se ve en el cuadro {r['cuadro']}")
        # A 60 cuadros/s es normal descartar uno: el que se estaba capturando cuando llegó el pedido.
        if r.get("descartados", 0) > 2 or (r.get("cola_ms") or 0) > COLA_MAX_MS:
            cola = f"{r['cola_ms']:.0f} ms" if r.get("cola_ms") is not None else "-"
            print(f"  [cámara] paso {paso}, pedido {intento}: cola de {cola}; descarté {r.get('descartados', 0)} "
                  "cuadros capturados antes del pedido")
        return campos

    def al_pedido_decision(self, ep, paso, obs, mascara):
        if self.politica is None:
            return None
        # Cuánto tarda la red en la PC: el robot mide la ida y vuelta entera (t_inferencia_us), y así se separa la
        # cuenta del viaje por WiFi al comparar REMOTO con A_BORDO.
        t0 = time.perf_counter()
        logits = self.politica.logits(np.asarray(obs, np.float32), mascara)
        self.reg.decision({"episodio": ep, "paso": paso, "t_red_pc_us": (time.perf_counter() - t0) * 1e6})
        return logits

    def al_telemetria(self, c):
        if self.reg.telemetria(c):
            self.t_ultimo_paso = time.time()
            self.eventos.append((time.perf_counter(), {"paso": c["paso"], "accion": c["accion"],
                                                       "d": float(c["obj_d"])}))
            print(self.linea_paso(c, self.continua["paso_offset"] if self.continua else 0))
            if c["episodio"] == self.ep_actual:
                self.vigilar(c)
        elif c["episodio"] == 0:
            pose = f"({c['pose_rx'][0]:.3f}; {c['pose_rx'][1]:.3f}; {grados(c['pose_rx'][2]):+.1f}°)" if c["pose_intentos"] else "-"
            prev = ACCIONES[c["accion_previa"]] if c["accion_previa"] < 5 else "medir"
            print(f"  {prev}: {c['dur_ms']} ms, PWM {c['pwm_izq']}/{c['pwm_der']}, sonar "
                  f"{c['sonar_m']:.3f} m ({SONAR_ESTADOS[min(c['sonar_estado'], 3)]}), pose {pose}, "
                  f"paragolpes {c['paragolpes']:04b}")

    def vigilar(self, c):
        """Cuenta los pasos seguidos con paragolpes o con la acción previa bloqueada (arbitro.bloqueo). Si pasan de
        contacto_max (la regla del entrenamiento de H1), para al robot: atascado. El robot solo cuenta el paragolpes,
        y de costado contra una caja puede no tocarlo nunca (8/12/2026: 28 giros pedidos sin girar)."""
        prev, self.ult_tel = self.ult_tel, c
        if self.atascado is not None or self.params_ep is None or not self.cam or c["accion"] >= 5:
            return
        b = bloqueo(prev, c, self.params_ep.ds)
        if b:
            print(f"  [árbitro] {texto_bloqueo(b)}" + ("" if self.vigilar_bloqueos else " (no cuenta: bloqueos no)"))
        self.seguidos = self.seguidos + 1 if (c["paragolpes"] or (b and self.vigilar_bloqueos)) else 0
        if self.seguidos > self.params_ep.contacto_max:
            self.atascado = c["paso"]
            print(f"  [árbitro] {self.seguidos} pasos seguidos con contacto o bloqueado: paro al robot (atascado)")
            self.enl.parar()

    @staticmethod
    def linea_paso(c, offset=0):
        prev = ACCIONES[c["accion_previa"]] if c["accion_previa"] < 5 else "--"
        acc = ACCIONES[c["accion"]] if c["accion"] < 5 else "fin"
        pose = (f"({c['pose_rx'][0]:.2f}; {c['pose_rx'][1]:.2f}; {grados(c['pose_rx'][2]):+4.0f}°)"
                if c["pose_intentos"] else "     sin pose      ")
        pg = " PARAGOLPES" if c["paragolpes"] else ""
        corte = f" corte {Motivo(c['corte']).name}" if c["corte"] else ""
        return (f"  {c['paso'] + offset:3d} {prev}→{acc:3s} sonar {c['sonar_m']:.2f} {pose} d {c['obj_d']:.2f} "
                f"θ {grados(c['obj_theta']):+4.0f}° [{texto_mascara(c['mascara'])}] "
                f"{c['t_medir_ms']} ms + {c['t_inferencia_us'] / 1000:.1f} ms{pg}{corte}")

    def al_fin(self, c):
        self.reg.poner_fin(c)
        if c["episodio"] == self.ep_actual:
            self.fin.set()

    def al_estado(self, c, anterior):
        if anterior is None or c["estado"] == anterior["estado"]:
            return
        e = EstadoRobot(c["estado"])
        if e == EstadoRobot.PAUSA:
            print(f"  ROBOT EN PAUSA: {Motivo(c['motivo']).name}. `r` reanuda, `p` termina el episodio.")
        elif e == EstadoRobot.FALLA:
            print(f"  ROBOT EN FALLA: {Motivo(c['motivo']).name}. Revisar y reiniciar.")
        elif anterior["estado"] == EstadoRobot.PAUSA:
            print(f"  robot: {e.name}")

    # --- comandos ---
    def responder(self, r):
        cod, txt = r
        print(f"  {'robot' if cod == 0 else 'RECHAZADO'}: {txt}")
        return cod == 0

    def iniciar(self, pasos_max=None):
        if self.paq_robot is None:
            return print("  No se puede: falta el paquete del robot en pc/paquetes (o el robot no tiene paquete).")
        if self.modo == Modo.REMOTO and self.politica is None:
            return print("  No se puede: modo REMOTO sin política.")
        if self.objetivo is None:
            return print("  No se puede: no hay objetivo (`o` o `o x,y`).")
        if not self.a.sin_camara and not self.a.objetivo:
            self.medir_objetivo()
        if self.a.obstaculo and self.cam:
            if self.medir_obstaculo() is None:
                return print("  No se puede: no veo la caja.")
        if self.cam:
            cola = self.cam.cola_ms()
            if cola is None or cola > COLA_MAX_MS:
                print("  La cámara tiene " + (f"una cola de {cola:.0f} ms" if cola is not None else
                                              "cuadros sin marca de tiempo") + ": la reinicio...")
                self.cam.reiniciar()
        ep = int(time.time()) & 0x7FFFFFFF
        meta = {"modo": self.modo.name, "paquete_robot": self.paq_robot.id, "params_hash": self.paq_robot.params_hash,
                "politica_pc": self.politica.nombre if self.politica else None, "robot_ip": self.ip,
                "anuncio": self.enl.anuncio, "disposicion": self.a.disposicion, "ensayo": self.a.ensayo,
                "localizador": getattr(self.loc, "informe", None) or getattr(self.loc.geo, "informe", None),
                "contacto_termina": self.a.contacto_termina, "d_exito": self.a.d_exito,
                "obstaculo": self.obstaculo[0] if self.a.obstaculo and self.obstaculo else None,
                "obstaculos": self.obstaculo if self.a.obstaculo else None,
                "vigilar_bloqueos": self.vigilar_bloqueos, "continua": self.continua}
        carpeta = self.reg.empezar(ep, self.objetivo, meta)
        self.eventos = []
        self.params_ep = C.Params(self.paq_robot.params_texto)
        self.ult_tel, self.seguidos, self.atascado = None, 0, None
        if self.cam:
            self.cam.grabar()
        self.ep_actual = ep
        self.fin.clear()
        print(f"Episodio {ep} ({self.modo.name}), objetivo ({self.objetivo[0]:.2f}; {self.objetivo[1]:.2f}). "
              f"Registro en {carpeta.relative_to(AQUI.parent)}")
        if not self.responder(self.enl.comando(Cmd.INICIAR, modo=int(self.modo), episodio=ep,
                                               contacto_termina=self.a.contacto_termina,
                                               pasos_max=self.a.pasos_max if pasos_max is None else pasos_max)):
            self.reg.cerrar({"arbitro": {"resultado": "no_iniciado"}})
            self.ep_actual = None
            return
        self.t_ultimo_paso = time.time()
        while not self.fin.wait(0.2):
            linea = self.tomar_linea()
            if linea is not None:
                self.ejecutar(linea, en_episodio=True)
        self.cerrar_episodio()

    def cerrar_episodio(self):
        time.sleep(0.4)  # la telemetría del último paso puede llegar después del FIN_EP
        try:
            n = self.reg.completar(self.http)
        except Exception as ex:
            n = f"no se pudo leer /log: {ex}"
        pf = self.loc.pedir_pose()
        pose_final = (pf["x"], pf["y"], pf["psi"]) if pf["detectado"] else None
        rec = self.reg.recalcular(self.paq_robot, self.politica)
        p = C.Params(self.paq_robot.params_texto)
        pasos = self.reg.en_orden()
        arb = arbitrar(pasos, self.reg.fin, pose_final, self.objetivo, p.ds, self.a.d_exito,
                       contacto_termina=self.a.contacto_termina, atascado=self.atascado, camara=bool(self.cam))
        # Después del último paso el robot no se mueve: su pose y la final tienen que coincidir. Si no, la cámara le
        # pasó poses atrasadas (8/12, A3: 16 cm) y el episodio no se puede contar.
        ult = next((x for x in reversed(pasos) if x.get("pose_intentos")), None)
        salto = (float(np.hypot(ult["pose_rx"][0] - pose_final[0], ult["pose_rx"][1] - pose_final[1]))
                 if ult is not None and pose_final is not None else None)
        carpeta = self.reg.carpeta
        ep = self.ep_actual
        self.reg.cerrar({"arbitro": arb, "recalculo": rec, "pose_final_camara": pose_final,
                         "salto_pose_final_m": salto, "pasos_completados_con_log": n})
        if self.cam and carpeta is not None:
            titulo = f"ep {ep}" + (f"  disp. {self.a.disposicion}" if self.a.disposicion else "") + (
                f"  objetivo ({self.objetivo[0]:.2f}; {self.objetivo[1]:.2f})" if self.objetivo else "")
            cajas = list(self.obstaculo) if self.a.obstaculo and self.obstaculo else []
            if self.continua:
                titulo += f"  (sigue el ep {self.continua['episodio']} desde el paso {self.continua['paso_offset']})"
            threading.Thread(target=self.armar_gif, daemon=True, name="gif",
                             args=(carpeta, self.cam.dejar_de_grabar(), list(self.eventos), self.objetivo, titulo,
                                   cajas, self.continua is not None)).start()
        self.ep_actual = None
        d = f"{arb['d_camara'] * 100:.1f} cm" if arb["d_camara"] is not None else "-"
        print(f"== {arb['resultado'].upper()}: {arb['detalle']} | el robot terminó por {arb['motivo_robot']} en "
              f"{arb['pasos']} pasos | distancia final con la cámara {d}")
        if self.continua:
            off = self.continua["paso_offset"]
            print(f"   tramo que sigue el episodio {self.continua['episodio']}: pasos {off} a {off + arb['pasos']} del "
                  "episodio (los números de abajo son los del tramo)")
        print("   contactos: " + (f"en los pasos {arb['pasos_con_contacto']}" if arb["pasos_con_contacto"] else
                                   "ninguno") + (" (éxito limpio)" if arb["resultado"] == "exito" and arb["limpio"] else ""))
        dif = rec["dif"]
        print(f"   recálculo en la PC: {'OK' if rec['ok'] else 'con diferencias o incompleto'} ({rec['pasos']} pasos; obs "
              f"{dif['obs']:.1e}, pose {dif['pose_est']:.1e}, logits {dif['logits']:.1e})"
              + (f"; completados con /log: {n}" if n else ""))
        for err in rec["errores"][:5]:
            print(f"   - {err}")
        if salto is not None:
            print(f"   pose del último paso contra la final: {salto * 100:.1f} cm" + (
                "  ATENCIÓN: con el robot quieto deberían coincidir; ¿poses atrasadas? Revisar antes de contarlo."
                if salto > SALTO_MAX_M else ""))

    def armar_gif(self, carpeta, cuadros, eventos, objetivo, titulo, cajas=(), completo=False):
        """En segundo plano: guarda el video del episodio y arma episodio.gif en su carpeta (ignorada por git). En un
        tramo de continuar arma además episodio_completo.gif, con todos los tramos uno detrás del otro."""
        try:
            import video
            obj = list(objetivo) if objetivo else None
            cajas = list(cajas)
            video.guardar_crudo(carpeta, cuadros, eventos, obj, self.a.d_exito, titulo, self.loc.geo, cajas)
            ruta = video.armar_gif(cuadros, carpeta / "episodio.gif", self.loc.geo, obj, self.a.d_exito, eventos, titulo,
                                   cajas=cajas)
            if ruta is None:
                return print("   GIF: no hubo cuadros de video")
            print(f"   GIF: {ruta.relative_to(AQUI.parent)} ({len(cuadros)} cuadros, {ruta.stat().st_size / 1e6:.1f} MB)")
            if completo:
                ruta, n = video.armar_gif_completo(carpeta, self.loc.geo)
                print(f"   GIF de todos los tramos: {ruta.relative_to(AQUI.parent)} ({n} cuadros, "
                      f"{ruta.stat().st_size / 1e6:.1f} MB)")
        except Exception as ex:
            print(f"   GIF: no se pudo armar ({ex})")

    def medir_obstaculo(self):
        """Mide las cajas y deja la lista en self.obstaculo. Devuelve la lista, o None si falta alguna."""
        if (self.alto_caja_blanca is not None or self.cajas_marcador) and self.cam:
            # una caja fija (ob fija) se suma a las que se miden: sirve cuando la cámara no ve bien una de ellas
            v = [self.caja_fija] if self.caja_fija is not None else []
            if self.alto_caja_blanca is not None:
                b = self.loc.medir_cajas_blancas(self.alto_caja_blanca, self.n_cajas_blancas)
                if len(b) < self.n_cajas_blancas:
                    print(f"  veo {len(b)} de {self.n_cajas_blancas} cajas blancas")
                    self.obstaculo = None
                    return None
                v = b + v
            for i, (largo, ancho, alto) in sorted(self.cajas_marcador.items()):
                c = self.loc.medir_obstaculo(largo, ancho, alto, i)
                if c is None:
                    print(f"  no veo el ID {i} de la caja")
                    self.obstaculo = None
                    return None
                v.append(c)
            self.obstaculo = v
            return self.obstaculo
        if self.caja_fija is not None:
            self.obstaculo = [self.caja_fija]
            return self.obstaculo
        if not self.a.obstaculo or not self.cam:
            return None
        largo, ancho, alto = self.a.obstaculo
        c = self.loc.medir_obstaculo(largo, ancho, alto, self.a.id_obstaculo)
        self.obstaculo = [c] if c else None
        return self.obstaculo

    def revisar(self):
        if not self.cam:
            return print("  sin cámara")
        if not self.a.objetivo and not getattr(self.loc, "objetivo_fijo", False):
            self.medir_objetivo()
        caja = None
        if self.a.obstaculo:
            caja = self.medir_obstaculo()
            if caja is None:
                return print("  -> FUERA: no veo la caja")
        r = self.loc.pedir_pose()
        robot = (r["x"], r["y"], r["psi"]) if r["detectado"] else None
        g = self.loc.geo.arena
        lineas, mal = revisar_disposicion(g["ancho_m"], g["alto_m"], robot, self.objetivo, caja)
        for l in lineas:
            print("  " + l)
        print("  -> " + ("FUERA: " + "; ".join(mal) if mal else "OK"))

    def continuar(self, arg):
        """Sigue un episodio que se cortó (10/12/2026: la PC paró por atascado a un robot que no lo estaba). El robot
        arranca un episodio nuevo desde donde quedó, con los pasos que le faltaban hasta pasos_max; el registro anota de
        qué episodio sigue y desde qué paso. El firmware no puede retomar un episodio: el tramo nuevo empieza con la
        memoria del contrato vacía (las 12 distancias y la pose estimada salen de la primera medición)."""
        if not arg.strip().isdigit():
            return print("  continuar EPISODIO (el número del episodio que se cortó)")
        previas = sorted(Path(self.reg.base).glob(f"*/*_ep{arg.strip()}"))
        if not previas or not (previas[-1] / "resultado.json").exists():
            return print(f"  no encuentro el registro del episodio {arg.strip()} en {self.reg.base}")
        prev = previas[-1]
        meta = json.loads((prev / "meta.json").read_text(encoding="utf-8"))
        arb = json.loads((prev / "resultado.json").read_text(encoding="utf-8")).get("arbitro", {})
        if arb.get("pasos") is None:
            return print(f"  el episodio {arg.strip()} no tiene pasos en el árbitro")
        offset = (meta.get("continua") or {}).get("paso_offset", 0) + int(arb["pasos"])
        total = C.Params(self.paq_robot.params_texto).pasos_max
        if offset >= total:
            return print(f"  el episodio ya usó {offset} de {total} pasos")
        if meta.get("modo") != self.modo.name:
            print(f"  ATENCIÓN: el episodio {arg.strip()} fue en {meta.get('modo')} y ahora el modo es {self.modo.name}")
        self.continua = {"episodio": meta["episodio"], "carpeta": prev.relative_to(self.reg.base).as_posix(),
                         "paso_offset": offset}
        print(f"  sigue el episodio {meta['episodio']} desde el paso {offset}: quedan {total - offset} pasos")
        try:
            self.iniciar(pasos_max=total - offset)
        finally:
            self.continua = None

    def primitiva(self, accion, grados_=0.0):
        self.responder(self.enl.comando(Cmd.PRIMITIVA, espera=5.0, modo=int(Modo.MANUAL), accion=accion,
                                        giro_deg=grados_))

    def ejecutar(self, linea, en_episodio=False):
        partes = linea.strip().split()
        cmd = partes[0].lower() if partes else ""
        arg = " ".join(partes[1:])
        if cmd in ("", "i"):
            if en_episodio:
                return print("  ya hay un episodio en marcha")
            return self.iniciar()
        if cmd == "p":
            self.enl.parar()
            return print("  parada enviada")
        if cmd == "r":
            return self.responder(self.enl.comando(Cmd.REANUDAR))
        if cmd == "q":
            raise KeyboardInterrupt
        if cmd in ("ayuda", "?", "h"):
            return print(AYUDA)
        if cmd == "e":
            e = self.http.estado()
            return print(f"  {e['estado']} ({e['modo']}, {e['motivo']}), episodio {e['episodio']} paso {e['paso']}, "
                         f"pack {e['v_pack']:.2f} V, RSSI {e['rssi']} dBm, latido hace {e['ms_desde_latido']} ms, "
                         f"paquete {e['paquete'].get('id', '-')}")
        if cmd == "hilos":
            import traceback
            nombres = {t.ident: t.name for t in threading.enumerate()}
            for ident, marco in sys._current_frames().items():
                pila = traceback.extract_stack(marco)[-4:]
                print(f"  -- {nombres.get(ident, ident)}: " + " <- ".join(f"{f.name}:{f.lineno}" for f in reversed(pila)))
            return print(f"  datagramas recibidos: {self.enl.recibidos}")
        if cmd == "latido":
            self.enl.latido_activo = arg.lower() not in ("no", "off", "0")
            return print(f"  latido {'activo' if self.enl.latido_activo else 'CORTADO'}")
        if en_episodio:
            return print("  durante el episodio: solo p, r, e, latido, hilos")
        if cmd == "o":
            if arg:
                x, y = (float(v) for v in arg.replace(";", ",").split(","))
                self.objetivo = (x, y)
                if hasattr(self.loc, "objetivo_fijo"):
                    self.loc.objetivo, self.loc.objetivo_fijo = self.objetivo, True
                return print(f"  objetivo fijado en ({x:.3f}; {y:.3f})")
            if hasattr(self.loc, "objetivo_fijo"):
                self.loc.objetivo_fijo = False
            return self.medir_objetivo()
        if cmd == "c":
            from localizador import imprimir_informe
            return imprimir_informe(self.loc.calibrar()) if self.cam else print("  sin cámara")
        if cmd == "ob":
            if arg == "no":
                self.a.obstaculo, self.obstaculo, self.caja_fija, self.alto_caja_blanca = None, None, None, None
                self.cajas_marcador = {}
                return print("  sin caja")
            if arg.startswith("marcador"):
                v = arg[8:].split()
                if len(v) != 2:
                    return print("  ob marcador ID largo,ancho,alto (metros)")
                medidas = [float(t) for t in v[1].replace(";", ",").split(",")]
                if len(medidas) != 3:
                    return print("  ob marcador ID largo,ancho,alto (metros)")
                self.cajas_marcador[int(v[0])] = tuple(medidas)
                if not self.a.obstaculo:
                    self.a.obstaculo = [None, None, medidas[2]]
            elif arg.startswith("blanca"):
                v = arg[6:].split()
                self.alto_caja_blanca = float(v[0]) if v else 0.09
                self.n_cajas_blancas = int(v[1]) if len(v) > 1 else 1
                self.caja_fija = None
                self.a.obstaculo = [None, None, self.alto_caja_blanca]
            elif arg.startswith("fija"):
                self.alto_caja_blanca = None
                from localizador import caja
                v = [float(t) for t in arg[4:].replace(";", ",").split(",")]
                if len(v) != 6:
                    return print("  ob fija x,y,grados,largo,ancho,alto (metros; grados: dirección del largo)")
                self.caja_fija = caja(v[:2], np.radians(v[2]), *v[3:])
                self.a.obstaculo = v[3:]
            elif arg:
                v = [float(t) for t in arg.replace(";", ",").split(",")]
                if len(v) != 3:
                    return print("  ob largo,ancho,alto (metros)")
                self.a.obstaculo = v
            cajas = self.medir_obstaculo()
            if cajas is None:
                return print("  sin --obstaculo" if not self.a.obstaculo else "  no veo la caja")
            for caja in cajas:
                print(f"  caja: centro ({caja['centro'][0]:.3f}; {caja['centro'][1]:.3f}), giro "
                      f"{grados(caja['giro_rad']):+.1f}°, {100 * caja['largo']:.1f} × {100 * caja['ancho']:.1f} cm")
            return
        if cmd == "revisar":
            return self.revisar()
        if cmd == "foto":
            # Un cuadro en gris, 1920 × 1080, en pc/ensayos/fotos/ (ignorada por git): para diagnosticar sin parar
            # el servidor. No se sube a ningún lado.
            if not self.cam:
                return print("  sin cámara")
            import cv2
            with self.loc._lock:
                c = [c for _, _, c in self.loc._cuadros(1)]
            if not c:
                return print("  no llegó ningún cuadro")
            d = AQUI / "ensayos" / "fotos"
            d.mkdir(parents=True, exist_ok=True)
            ruta = d / time.strftime("%Y%m%d_%H%M%S.png")
            cv2.imwrite(str(ruta), c[0])
            return print(f"  foto: {ruta}")
        if cmd == "pose":
            r = self.loc.pedir_pose()
            cola = f", cola {r['cola_ms']:.0f} ms" if r.get("cola_ms") is not None else ""
            return print(f"  ({r['x']:.3f}; {r['y']:.3f}; {grados(r['psi']):+.1f}°) en {r['t_ms']:.0f} ms{cola}"
                         if r["detectado"] else f"  el robot no se ve ({r['t_ms']:.0f} ms{cola})")
        if cmd == "m":
            return self.responder(self.enl.comando(Cmd.MEDIR, espera=5.0))
        if cmd in ("av", "al", "re", "gi", "gd"):
            return self.primitiva(ACCIONES.index(cmd.upper()), float(arg) if arg else 0.0)
        if cmd == "continuar":
            return self.continuar(arg)
        if cmd == "bloqueos":
            self.vigilar_bloqueos = arg.lower() not in ("no", "off", "0")
            return print("  los pasos bloqueados " + ("cuentan para parar al robot por atascado" if self.vigilar_bloqueos
                                                     else "se anotan pero no paran al robot (el paragolpes sí cuenta)"))
        if cmd == "modo":
            if arg not in MODOS:
                return print(f"  modos: {', '.join(MODOS)}")
            self.modo = MODOS[arg]
            self.elegir_politica()
            return print(f"  modo {self.modo.name}")
        print(f"  no conozco «{cmd}» (ayuda)")

    def tomar_linea(self):
        try:
            return self.lineas.get_nowait()
        except queue.Empty:
            return None

    def correr(self):
        self.lineas = queue.Queue()

        def leer():
            for linea in sys.stdin:
                self.lineas.put(linea)
            self.lineas.put("q")

        threading.Thread(target=leer, daemon=True).start()
        try:
            while True:
                try:
                    linea = self.lineas.get(timeout=0.2)
                except queue.Empty:
                    continue
                self.ejecutar(linea)
        except KeyboardInterrupt:
            print("\nParando al robot y saliendo...")
        finally:
            if self.enl:
                self.enl.parar()
            try:
                self.http.parar()
            except Exception:
                pass
            if self.ep_actual is not None and self.reg.carpeta is not None:
                self.reg.cerrar({"arbitro": {"resultado": "anulado", "detalle": "servidor cerrado durante el episodio"}})
            if self.enl:
                self.enl.cerrar()
            if self.cam:
                self.cam.cerrar()


def lista_floats(n):
    def f(s):
        v = [float(x) for x in s.replace(";", ",").split(",")]
        if len(v) != n:
            raise argparse.ArgumentTypeError(f"hacen falta {n} números separados por coma")
        return v
    return f


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--robot", help="IP o nombre (por defecto ROBOT_IP o robot-rl2.local)")
    ap.add_argument("--modo", choices=list(MODOS), default="remoto")
    ap.add_argument("--politica", help="para REMOTO: un .pol o 'fija' (por defecto, el paquete activo del robot)")
    ap.add_argument("--contacto-termina", type=int, choices=(0, 1, 2), default=1,
                    help="1: el primer contacto del paragolpes termina el episodio (choque); 0: no; 2: lo del robot")
    ap.add_argument("--pasos-max", type=int, default=0, help="0: los del paquete (150)")
    ap.add_argument("--d-exito", type=float, default=D_EXITO)
    ap.add_argument("--objetivo", type=lista_floats(2), help="x,y en metros (si no, el ID 5 con la cámara)")
    ap.add_argument("--obstaculo", type=lista_floats(3),
                    help="largo,ancho,alto de una caja con un marcador arriba (metros); se mide al iniciar cada episodio")
    ap.add_argument("--id-obstaculo", type=int, default=6)
    ap.add_argument("--sin-camara", action="store_true")
    ap.add_argument("--pose-fija", type=lista_floats(3), help="con --sin-camara: x,y,grados")
    ap.add_argument("--camara", default="Logitech StreamCam")
    ap.add_argument("--arena", default=str(AQUI / "calibracion" / "arena_setup_A.json"))
    ap.add_argument("--disposicion", help="A, B o C (se anota en el registro)")
    ap.add_argument("--ensayo", help="número de par inicio-objetivo (se anota)")
    ap.add_argument("--carpeta", default=str(CARPETA))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    s = Servidor(a)
    s.preparar()
    s.conectar()
    s.correr()


if __name__ == "__main__":
    main()
