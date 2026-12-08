"""Actualización del firmware por WiFi (plan, sección 13.4). Solo usa la biblioteca estándar.

    python scripts/ota_http.py .pio/build/ota/firmware.bin [--robot robot-rl2.local] [--sin-confirmar]

1. Pide /estado y comprueba que el robot esté en REPOSO.
2. Sube el binario a POST /ota con OTA_PASSWORD (del .env) y su SHA-256. El robot lo calcula mientras escribe.
3. Espera a que el robot reinicie con la versión nueva y la confirme. La confirmación necesita que la PC le hable:
   este script lo hace pidiendo /estado con la clave. Con --sin-confirmar no le habla, y a los 60 s el robot
   tiene que volver solo a la versión anterior (es la prueba de la vuelta atrás de F0).

La dirección sale de --robot, de la variable de entorno ROBOT_IP o, si no hay, de robot-rl2.local.
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]


def clave_ota():
    for linea in (RAIZ / ".env").read_text(encoding="utf-8").splitlines():
        if linea.strip().startswith("OTA_PASSWORD="):
            return linea.split("=", 1)[1].strip().strip("'\"")
    raise SystemExit("ota_http.py: falta OTA_PASSWORD en el .env")


def estado(base, clave=None, espera=3.0):
    req = urllib.request.Request(base + "/estado", headers={"X-Clave": clave} if clave else {})
    with urllib.request.urlopen(req, timeout=espera) as r:
        return json.loads(r.read().decode())


def subir(base, clave, datos, sha):
    limite = uuid.uuid4().hex
    cuerpo = (f"--{limite}\r\nContent-Disposition: form-data; name=\"firmware\"; filename=\"firmware.bin\"\r\n"
              f"Content-Type: application/octet-stream\r\n\r\n").encode() + datos + f"\r\n--{limite}--\r\n".encode()
    req = urllib.request.Request(base + "/ota", data=cuerpo, method="POST", headers={
        "Content-Type": f"multipart/form-data; boundary={limite}", "X-Clave": clave, "X-SHA256": sha,
        "X-Tamano": str(len(datos))})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.status, r.read().decode(errors="replace")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("binario")
    ap.add_argument("--robot", default=os.environ.get("ROBOT_IP", "robot-rl2.local"))
    ap.add_argument("--sin-confirmar", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    base = "http://" + a.robot
    clave = clave_ota()
    datos = Path(a.binario).read_bytes()
    sha = hashlib.sha256(datos).hexdigest()
    try:
        e = estado(base, clave)
    except (urllib.error.URLError, OSError) as ex:
        raise SystemExit(f"ota_http.py: no contesta {base} ({ex}). Probá con --robot <ip> o ROBOT_IP=<ip>.")
    print(f"Robot {a.robot}: firmware {e['version']}, estado {e['estado']}")
    if e["estado"] != "REPOSO":
        raise SystemExit("El robot no está en REPOSO: la actualización se rechaza.")
    if e.get("ota", {}).get("a_prueba"):
        raise SystemExit("El firmware actual todavía no se confirmó; esperá a que se confirme o vuelva atrás.")
    anterior = e["version"]
    print(f"Subiendo {len(datos) / 1024:.0f} KB (sha256 {sha[:16]}...)")
    t0 = time.time()
    try:
        st, txt = subir(base, clave, datos, sha)
    except urllib.error.HTTPError as ex:
        raise SystemExit(f"El robot rechazó la actualización: {ex.code} {ex.read().decode(errors='replace')}")
    print(f"  {st} {txt.strip()} en {time.time() - t0:.1f} s. Esperando el reinicio...")
    time.sleep(4)
    limite = time.time() + (90 if a.sin_confirmar else 60)
    vista_nueva = False
    while time.time() < limite:
        try:
            e = estado(base, None if a.sin_confirmar else clave)
        except (urllib.error.URLError, OSError):
            time.sleep(1)
            continue
        ota = e.get("ota", {})
        if not vista_nueva and ota.get("a_prueba"):
            vista_nueva = True
            print(f"  arrancó a prueba: {e['version']} (autoprueba: {e.get('paquete', {}).get('autoprueba', {}).get('detalle', '-')})")
        if not a.sin_confirmar and ota.get("confirmada") and not ota.get("a_prueba"):
            print(f"Listo: firmware {e['version']} confirmado.")
            return
        if a.sin_confirmar and vista_nueva and not ota.get("a_prueba"):
            ok = e["version"] == anterior
            print(f"{'Volvió' if ok else 'NO volvió'} a la versión anterior: {e['version']}")
            sys.exit(0 if ok else 1)
        time.sleep(1)
    raise SystemExit("ota_http.py: se agotó la espera sin confirmar la versión nueva.")


if __name__ == "__main__":
    main()
