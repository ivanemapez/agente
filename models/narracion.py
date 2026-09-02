"""
Modelo Narracion — salida estructurada del agente Narrador.

A partir del Sprint 4.5, la Narracion representa un audio INDEPENDIENTE
por cada escena del Guion (ya no un unico audio.mp3 para todo el video).
El generador de video que viene despues necesita sincronizar cada plano
del Storyboard con la duracion REAL de su propia narracion, no con una
duracion agregada de todo el video — por eso el cambio de forma.

version_contrato pasa de "1.0" a "2.0": no es un agregado incremental de
campos, es un contrato distinto (de un audio unico a una lista de audios
por escena). Cualquier consumidor futuro que lea narracion.json puede usar
este campo para saber con que forma esta tratando.

Solo incluye campos con uso real en el pipeline (ninguno decorativo):
- Por escena: el archivo de audio especifico, su duracion REAL medida (no
  estimada), y el texto narrado (para poder auditar que se narro lo que el
  guion decia, sin tener que volver a abrir guion.json).
- A nivel Narracion: producto_id, idioma y voz (trazabilidad), y la
  duracion total (suma de las duraciones reales de cada escena).
"""

from pydantic import BaseModel, Field


class NarracionEscena(BaseModel):
    numero: int = Field(ge=1)

    archivo_audio: str
    """Nombre de archivo convencional del audio de ESTA escena (ej.
    "escena_01.mp3"). No es una ruta absoluta ni esta atada a output/ — el
    Narrador no conoce esa convencion, la decide quien orquesta el
    pipeline (main.py)."""

    duracion_real_segundos: float = Field(gt=0)
    """Duracion REAL medida leyendo el MP3 generado para esta escena
    especifica — nunca estimada. Distinta de la duracion_segundos que el
    Guion declaraba como objetivo para esa escena."""

    texto: str
    """El texto narrado de esta escena, copiado EXACTAMENTE del Guion
    (guion_narracion) — nunca reescrito ni resumido."""


class Narracion(BaseModel):
    producto_id: str
    idioma: str
    voz: str

    duracion_total_segundos: float = Field(gt=0)
    """Suma de las duraciones reales (medidas) de cada escena."""

    escenas: list[NarracionEscena] = Field(min_length=1)

    version_contrato: str = "2.0"
