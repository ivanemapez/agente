"""
Modelo Video — salida estructurada del agente GeneradorVideo.

Representa el ensamblado final: un MP4 por escena (imagen + su audio
completo) y la concatenación de todos en un único video_final.mp4. No es
el contenido binario de los videos (eso vive en disco, generado
directamente por FFmpeg — ver agents/generador_video.py), sino la
metadata validada que un futuro agente (subtítulos, overlays, publicación
a YouTube) va a necesitar.
"""

from typing import Optional

from pydantic import BaseModel, Field, model_validator


class VideoEscena(BaseModel):
    numero: int = Field(ge=1)

    archivo_video: str
    """Nombre de archivo convencional del mp4 de esta escena (ej.
    "escena_01.mp4"). No es una ruta absoluta — la carpeta la decide quien
    orquesta el pipeline (main.py)."""

    duracion_segundos: float = Field(gt=0)
    """Duración REAL medida del mp4 ya generado (vía ffprobe) — nunca la
    del guion, nunca la del storyboard, nunca la de Narracion. Debe
    coincidir con la duración real del archivo de audio de esta escena,
    medida también con ffprobe en el momento de generar el video."""

    movimiento: Optional[str] = None
    """Movimiento cinematográfico aplicado a esta escena (ej. "zoom_in",
    "pan_right") desde el Sprint 6.1. None cuando el movimiento está
    desactivado (VIDEO_MOTION_ENABLED=false) — mismo comportamiento del
    Sprint 6.0, imagen estática. Campo opcional y aditivo: no rompe la
    compatibilidad de video.json generados por versiones anteriores."""


class Video(BaseModel):
    producto_id: str
    videos_por_escena: list[VideoEscena] = Field(min_length=1)

    archivo_video_final: str
    """Nombre de archivo convencional del video concatenado (ej.
    "video_final.mp4")."""

    duracion_total_segundos: float = Field(gt=0)
    """Suma de las duraciones reales (medidas) de cada escena."""

    version_contrato: str = "1.0"

    @model_validator(mode="after")
    def _validar_numeros_de_escena(self) -> "Video":
        """Fail fast: números de escena secuenciales desde 1, sin huecos
        ni duplicados — misma validación que Guion/Storyboard/Narracion."""
        numeros = [e.numero for e in self.videos_por_escena]
        esperado = list(range(1, len(self.videos_por_escena) + 1))
        if numeros != esperado:
            raise ValueError(
                f"Los numeros de escena deben ser secuenciales desde 1 sin "
                f"huecos ni duplicados. Recibido: {numeros}"
            )
        return self
