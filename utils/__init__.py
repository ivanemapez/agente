"""
Utilidades compartidas del proyecto.

Este paquete contiene funciones auxiliares reutilizables que no pertenecen
a ningún agente en particular (por ejemplo, persistencia de archivos,
serialización, manejo de fechas, etc.).
"""

from .json_utils import guardar_json
from .audio_utils import guardar_audio
from .image_utils import guardar_imagen

__all__ = [
    "guardar_json",
    "guardar_audio",
    "guardar_imagen",
]
