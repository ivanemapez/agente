"""
Utilidades compartidas del proyecto.

Este paquete contiene funciones auxiliares reutilizables que no pertenecen
a ningún agente en particular (por ejemplo, persistencia de archivos,
serialización, manejo de fechas, etc.).
"""

from .json_utils import guardar_json

__all__ = [
    "guardar_json",
]