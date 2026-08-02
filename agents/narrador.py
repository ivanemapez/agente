"""
Narrador — cuarto agente del pipeline.

Convierte el Guion ya validado en audio narrado, y devuelve una Narracion
(metadata) junto con los bytes del audio generado. No lee archivos, no
escribe en disco, no depende de output/ — recibe modelos Pydantic
(Producto, Guion) y devuelve datos en memoria. La persistencia queda a
cargo de quien orquesta el pipeline (main.py), exactamente igual que con
idea.json/guion.json/storyboard.json.

A diferencia de DirectorCreativo/Guionista/Storyboard, este agente no habla
con un LLM: habla con un motor de texto-a-voz (TTS). La arquitectura sigue
el mismo espíritu (interfaz + factory + implementación intercambiable),
pero con una interfaz distinta (TTSProvider en vez de LLMProvider) porque
la responsabilidad es distinta: sintetizar audio, no generar/validar JSON.

Filosofía idéntica al resto:
- El agente nunca conoce el motor TTS concreto, solo TTSProvider. Si no se
  inyecta uno, lo resuelve vía TTSProviderFactory (que lee TTS_PROVIDER).
- NUNCA modifica el Guion: concatena el texto de guion_narracion de cada
  escena EXACTAMENTE como está, en orden — no reescribe, no resume, no
  cambia escenas ni duración narrativa. El Narrador no tiene autoridad
  editorial, solo convierte texto ya aprobado a voz.
- Si algo falla (el motor TTS, o la metadata resultante no valida), se
  lanza NarradorError — nunca continúa silenciosamente.
"""

import logging

from pydantic import ValidationError

from models.producto import Producto
from models.guion import Guion
from models.narracion import Narracion
from providers.tts_provider import TTSProvider
from providers.tts_provider_factory import TTSProviderFactory

logger = logging.getLogger(__name__)

# Nombre de archivo convencional para el audio generado. Vive acá (no en
# main.py) porque es el Narrador quien decide cómo se llama su propio
# artefacto — main.py solo decide EN QUÉ CARPETA persistirlo.
NOMBRE_ARCHIVO_AUDIO = "audio.mp3"

# Voz por defecto según el idioma del Producto. Es la primera vez que el
# pipeline usa el campo `idioma` de Producto para algo concreto. Si el
# idioma no está en este mapa, el provider aplica su propia voz por
# defecto (ver EdgeTTSProvider).
VOCES_POR_IDIOMA = {
    "es-AR": "es-AR-ElenaNeural",
    "es-MX": "es-MX-DaliaNeural",
    "es-ES": "es-ES-ElviraNeural",
}


class NarradorError(Exception):
    """Error propio del agente: separa fallas del motor TTS de fallas de
    validación de la Narracion resultante."""


def _construir_texto_narracion(guion: Guion) -> str:
    """Concatena el texto hablado de cada escena EN ORDEN, exactamente como
    está en el Guion. Nunca reescribe, resume ni modifica el texto."""
    return " ".join(escena.guion_narracion for escena in guion.escenas)


def generar_narracion(
    producto: Producto,
    guion: Guion,
    provider: TTSProvider | None = None,
) -> tuple[Narracion, bytes]:
    """Punto de entrada del agente. Recibe el Producto y el Guion ya
    validados, devuelve una tupla (Narracion validada, audio_bytes). Lanza
    NarradorError si algo falla — nunca deja pasar una narración sin
    validar ni bytes de audio vacíos al resto del pipeline.

    Igual que en los agentes anteriores: si no se inyecta un provider, se
    resuelve vía TTSProviderFactory según TTS_PROVIDER. Este agente no
    conoce ninguna implementación concreta de TTSProvider."""

    provider = provider or TTSProviderFactory.create()

    texto = _construir_texto_narracion(guion)
    voz = VOCES_POR_IDIOMA.get(producto.idioma)

    logger.info("Narrador: generando narracion...")

    try:
        audio_bytes, metadata_audio = provider.sintetizar(
            texto=texto,
            voz=voz,
            idioma=producto.idioma,
        )
    except Exception as exc:  # cualquier falla del motor TTS se traduce a un error propio
        logger.error("Fallo la sintesis de voz: %s", exc)
        raise NarradorError(f"Fallo la sintesis de voz: {exc}") from exc

    if not audio_bytes:
        raise NarradorError(
            f"El motor TTS devolvio audio vacio para el producto '{producto.id}'."
        )

    datos_narracion = {
        "producto_id": producto.id,
        "archivo_audio": NOMBRE_ARCHIVO_AUDIO,
        "duracion_total_segundos": metadata_audio["duracion_segundos"],
        "formato": metadata_audio["formato"],
        "voz": metadata_audio["voz"],
        "idioma": producto.idioma,
        "sample_rate": metadata_audio["sample_rate"],
    }

    try:
        narracion = Narracion.model_validate(datos_narracion)
    except ValidationError as exc:
        logger.error("La metadata del audio no paso la validacion de Narracion: %s", exc)
        raise NarradorError(
            f"Validacion fallida para producto '{producto.id}':\n{exc}"
        ) from exc

    logger.info(
        "Narrador: narracion generada (%.1fs, voz=%s)",
        narracion.duracion_total_segundos,
        narracion.voz,
    )
    return narracion, audio_bytes
