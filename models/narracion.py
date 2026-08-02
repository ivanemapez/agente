"""
Modelo Narracion — salida estructurada del agente Narrador.

Representa el audio generado a partir del Guion: no es el audio en sí
(eso son bytes binarios que se persisten aparte, ver utils/audio_utils.py),
sino la metadata validada que el resto del pipeline necesita para trabajar
con esa narración sin tener que inspeccionar el archivo.

Solo incluye campos con uso real en el pipeline (ninguno decorativo):
- archivo_audio: para que un futuro agente de Video sepa qué archivo buscar.
- duracion_total_segundos: dato crítico para el Sprint 4.5 (sincronizar
  video con el audio REAL, no con la duración que el Guion declaraba como
  objetivo — son cosas distintas, un motor TTS no dura exactamente lo que
  el guion estimó).
- formato / sample_rate: necesarios para que el generador de video sepa
  cómo procesar el archivo sin tener que inspeccionarlo primero.
- voz / idioma: trazabilidad — útil si el mismo producto se vuelve a
  narrar con otra voz y hay que comparar versiones.
"""

from pydantic import BaseModel, Field


class Narracion(BaseModel):
    producto_id: str

    archivo_audio: str
    """Nombre de archivo convencional del audio (ej. "audio.mp3"). No es
    una ruta absoluta ni está atada a output/ — el Narrador no conoce esa
    convención, la decide quien orquesta el pipeline (main.py)."""

    duracion_total_segundos: float = Field(gt=0)
    """Duración REAL medida del audio generado (no estimada)."""

    formato: str
    voz: str
    idioma: str
    sample_rate: int

    version_contrato: str = "1.0"
