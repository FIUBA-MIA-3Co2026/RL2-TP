"""Cliente del robot (plan, 13.9): descubrirlo, ver el estado, pararlo, cambiar la configuración, subir
políticas y firmware, leer el registro y mover primitivas sueltas.

    python pc/robot.py descubrir
    python pc/robot.py estado
    python pc/robot.py parar
    python pc/robot.py config                                  muestra la configuración
    python pc/robot.py config primitiva.AV.ms=320 freno.ms=150 la cambia (en REPOSO) y la guarda
    python pc/robot.py politica                                el paquete activo y su autoprueba
    python pc/robot.py politica subir pc/paquetes/X.pol        lo instala si pasa la autoprueba
    python pc/robot.py politica revertir                       vuelve al paquete anterior
    python pc/robot.py ota firmware/robot/.pio/build/ota/firmware.bin [--sin-confirmar]
    python pc/robot.py log [--salida log.jsonl]                los últimos 300 registros de telemetría
    python pc/robot.py primitiva AV | GI --grados 30 | ...     una primitiva, con medición después
    python pc/robot.py manual                                  teclado: w AV, W AL, a GI, d GD, s RE, m medir,
                                                               espacio parar, q salir
    python pc/robot.py reiniciar

La dirección sale de --robot, de ROBOT_IP o de robot-rl2.local. La clave (OTA_PASSWORD) se lee del .env.
"""
import argparse
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import protocolo as P
from enlace import Enlace, Http, escuchar_anuncios, resolver_robot
from protocolo import ACCIONES, SONAR_ESTADOS, Cmd, Modo

RAIZ = Path(__file__).resolve().parents[1]


def mostrar_estado(e):
    pq, ap, ota = e["paquete"], e["paquete"]["autoprueba"], e["ota"]
    pg = e["paragolpes"]
    print(f"{e['nombre']} en {e['ip']} (RSSI {e['rssi']} dBm), firmware {e['version']}")
    print(f"  estado {e['estado']}, modo {e['modo']}, motivo {e['motivo']}, episodio {e['episodio']} paso {e['paso']}")
    print(f"  pack {e['v_pack']:.2f} V, paragolpes izq {int(pg[0])} der {int(pg[1])}, último sonar "
          f"{e['sonar_m'] if e['sonar_m'] is not None else '-'} m")
    print(f"  PC {e['pc']}, último latido hace {e['ms_desde_latido'] if e['ms_desde_latido'] is not None else '-'} ms, "
          f"encendido hace {e['uptime_ms'] / 1000:.0f} s, reinicio: {e['reinicio']['motivo']}"
          + (" CON MOTORES EN MARCHA" if e["reinicio"]["con_motores_en_marcha"] else ""))
    if pq["hay"]:
        iden = pq.get("identidad", {})
        print(f"  paquete {pq['id']} ({pq['nivel']}, {pq['motor']}, params {pq['params_hash'][:8]}): "
              f"{iden.get('corrida', '?')} {iden.get('agente', '?')} s{iden.get('semilla', '?')}")
        print(f"  autoprueba: {'OK' if ap['ok'] else 'FALLA'} - {ap['detalle']}")
    else:
        print("  sin paquete de política")
    print(f"  OTA: {'A PRUEBA (sin confirmar)' if ota['a_prueba'] else 'confirmada'}, partición {ota['particion']}; "
          f"memoria libre {e['memoria']['heap'] // 1024} KB + PSRAM {e['memoria']['psram'] // 1024} KB")


def linea_telemetria(c):
    prev = ACCIONES[c["accion_previa"]] if c["accion_previa"] < 5 else "--"
    acc = ACCIONES[c["accion"]] if c["accion"] < 5 else "--"
    pose = "(%.3f; %.3f; %+.1f°)" % (c["pose_rx"][0], c["pose_rx"][1], c["pose_rx"][2] * 57.29578) if c["pose_intentos"] else "-"
    return (f"ep {c['episodio']} paso {c['paso']} {Modo(c['modo']).name}: {prev}->{acc} {c['dur_ms']} ms PWM "
            f"{c['pwm_izq']}/{c['pwm_der']} sonar {c['sonar_m']:.3f} ({SONAR_ESTADOS[min(c['sonar_estado'], 3)]}) "
            f"pose {pose} paragolpes {c['paragolpes']:04b}")


def con_enlace(ip, accion):
    enl = Enlace(ip)
    enl.al_telemetria = lambda c: print("  " + linea_telemetria(c))
    enl.conectar()
    try:
        return accion(enl)
    finally:
        enl.parar()
        enl.cerrar()


def cmd_manual(enl):
    import msvcrt
    teclas = {"w": 0, "W": 1, "a": 2, "d": 3, "s": 4}
    print("w AV, W AL, a GI, d GD, s RE, m medir, espacio parar, q salir")
    while True:
        k = msvcrt.getwch()
        if k in ("q", "\x1b"):
            return
        if k == " ":
            enl.parar()
            print("  parar")
        elif k == "m":
            print("  ", enl.comando(Cmd.MEDIR, espera=5.0))
        elif k in teclas:
            print(f"  {ACCIONES[teclas[k]]}:", enl.comando(Cmd.PRIMITIVA, espera=5.0, modo=int(Modo.MANUAL),
                                                          accion=teclas[k]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--robot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("descubrir")
    sub.add_parser("estado")
    sub.add_parser("parar")
    sub.add_parser("reiniciar")
    c = sub.add_parser("config")
    c.add_argument("cambios", nargs="*")
    c = sub.add_parser("politica")
    c.add_argument("accion", nargs="?", choices=("subir", "revertir"))
    c.add_argument("archivo", nargs="?")
    c = sub.add_parser("ota")
    c.add_argument("binario")
    c.add_argument("--sin-confirmar", action="store_true")
    c = sub.add_parser("log")
    c.add_argument("--salida")
    c = sub.add_parser("primitiva")
    c.add_argument("accion", type=str.upper, choices=ACCIONES)
    c.add_argument("--grados", type=float, default=0.0)
    c.add_argument("--ms", type=int, default=0)
    c.add_argument("--pwm", type=float, default=0.0)
    c.add_argument("--sysid", action="store_true")
    sub.add_parser("medir")
    sub.add_parser("manual")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if a.cmd == "descubrir":
        try:
            print(f"robot-rl2.local -> {socket.gethostbyname('robot-rl2.local')} (mDNS)")
        except OSError:
            print("robot-rl2.local no resuelve por mDNS")
        print("Escuchando anuncios 4 s (necesita la regla del firewall para UDP 4211 entrante)...")
        for ip, an in escuchar_anuncios().items():
            print(f"  {ip}: {an['nombre']} {an['version_fw']}, {P.EstadoRobot(an['estado']).name}, paquete "
                  f"{an['paquete_id'] or '-'}, {', '.join(P.nombre_flags(an['flags'])) or '-'}")
        return

    ip = resolver_robot(a.robot)
    http = Http(ip)
    if a.cmd == "estado":
        mostrar_estado(http.estado())
    elif a.cmd == "parar":
        print(http.parar())
    elif a.cmd == "reiniciar":
        print(http.reiniciar())
    elif a.cmd == "config":
        if not a.cambios:
            print(http.config(), end="")
        else:
            st, r = http.poner_config("\n".join(a.cambios) + "\n")
            print(st, r)
    elif a.cmd == "politica":
        if a.accion is None:
            print(json.dumps(http.estado()["paquete"], indent=1, ensure_ascii=False))
        elif a.accion == "subir":
            if not a.archivo:
                raise SystemExit("falta el archivo .pol")
            from paquete import Paquete
            paq = Paquete(a.archivo)
            print(f"Subiendo {a.archivo}: paquete {paq.id}, params {paq.params_hash[:8]}...")
            t0 = time.time()
            st, r = http.subir_politica(a.archivo)
            print(f"{st} en {time.time() - t0:.1f} s: {r.get('mensaje', r.get('error'))}")
            if "paquete" in r:
                ap_ = r["paquete"]["autoprueba"]
                print(f"  activo: {r['paquete'].get('id', '-')}; autoprueba {'OK' if ap_['ok'] else 'FALLA'}: "
                      f"{ap_['detalle']}")
        else:
            st, r = http.revertir_politica()
            print(st, r.get("mensaje", r.get("error")))
    elif a.cmd == "ota":
        args = [sys.executable, str(RAIZ / "firmware" / "robot" / "scripts" / "ota_http.py"), a.binario, "--robot", ip]
        if a.sin_confirmar:
            args.append("--sin-confirmar")
        raise SystemExit(subprocess.call(args))
    elif a.cmd == "log":
        regs = http.log()
        if a.salida:
            with open(a.salida, "w", encoding="utf-8") as f:
                for r in regs:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            print(f"{len(regs)} registros en {a.salida}")
        else:
            for r in regs[-30:]:
                print(linea_telemetria(r))
            print(f"({len(regs)} registros; los últimos 30)")
    elif a.cmd == "primitiva":
        modo = Modo.SYSID if a.sysid else Modo.MANUAL
        con_enlace(ip, lambda enl: print(enl.comando(Cmd.PRIMITIVA, espera=5.0, modo=int(modo),
                                                     accion=ACCIONES.index(a.accion), giro_deg=a.grados, ms=a.ms,
                                                     pwm=a.pwm)) or time.sleep(0.3))
    elif a.cmd == "medir":
        con_enlace(ip, lambda enl: print(enl.comando(Cmd.MEDIR, espera=5.0)) or time.sleep(0.3))
    elif a.cmd == "manual":
        con_enlace(ip, cmd_manual)


if __name__ == "__main__":
    main()
