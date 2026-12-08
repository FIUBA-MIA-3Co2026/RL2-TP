"""Paridad en la PC (plan, 12.2): cada paquete de pc/paquetes reproduce sus vectores dorados con el contrato en
numpy (pc/contrato.py) y la red del paquete. Es la misma cuenta que hace el firmware en la autoprueba.

    python pc/tests/test_contrato.py          (también corre con pytest)
"""
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))
from exportar_paquete import reproducir  # noqa: E402
from paquete import Paquete  # noqa: E402

PAQUETES = sorted((AQUI.parent / "paquetes").glob("*.pol"))


def test_hay_paquetes():
    assert PAQUETES, "no hay paquetes en pc/paquetes (correr pc/exportar_paquete.py)"


def test_dorados():
    for ruta in PAQUETES:
        paq = Paquete(ruta)
        eps = paq.dorados()
        dif = reproducir(paq, eps)
        print(f"    {ruta.name}: {sum(len(e['pasos']) for e in eps)} pasos, logits {dif['logits']:.1e}, "
              f"obs {dif['obs']:.1e}, pose {dif['pose_est']:.1e}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for nombre, f in list(globals().items()):
        if nombre.startswith("test_"):
            f()
            print(f"ok  {nombre}")
