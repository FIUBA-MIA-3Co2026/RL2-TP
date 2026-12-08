"""Políticas para la PC (plan, 13.5 y 12.3). Reciben la observación de 36 valores y la máscara que armó el robot
y devuelven 5 logits. La acción la elige siempre el robot con la misma regla (`contrato.elegir`).

Una política entrenada con un contrato tiene que usarse con un robot que arme la observación con los mismos
parámetros: `params_hash` (el SHA-256 de la sección PARA del paquete) tiene que coincidir con el del robot.
"""
from pathlib import Path

import numpy as np

from paquete import Paquete


class Politica:
    nombre = "?"
    params_hash = None  # None: no depende del contrato

    def logits(self, obs, mascara):
        raise NotImplementedError


class PoliticaMLP(Politica):
    """La red de un paquete .pol, con la misma cuenta en float32 que el motor mlp del firmware."""

    def __init__(self, ruta):
        self.paq = Paquete(ruta)
        self.nombre = f"mlp {self.paq.id} ({Path(ruta).name})"
        self.params_hash = self.paq.params_hash
        self.id = self.paq.id

    def logits(self, obs, mascara):
        return self.paq.logits(obs)


class PoliticaFija(Politica):
    """La misma que `PoliticaFija` del firmware: prefiere la acción de menor índice que la máscara permita."""

    nombre = "fija"

    def logits(self, obs, mascara):
        return -np.arange(5, dtype=np.float32)


def cargar(nombre):
    """'fija' o la ruta de un .pol."""
    if nombre == "fija":
        return PoliticaFija()
    return PoliticaMLP(nombre)
