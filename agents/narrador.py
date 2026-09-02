"""
Narrador — cuarto agente del pipeline.

A partir del Sprint 4.5, sintetiza un audio INDEPENDIENTE por cada escena
del Guion (ya no un unico audio.mp3 para todo el video). Esto es lo que
necesita el futuro generador de video para sincronizar cada plano del
Storyboard con la duracion REAL de su propia narracion.

Sigue sin leer archivos, sin escribir en disco y sin depender de output/:
recibe modelos Pydantic (Producto, Guion) y devuelve datos en memoria — la
persistencia de cada escena_NN.mp3 y de narracion.json queda a cargo de
main.py, igual que en el Sprint 4.0.

Filosofia identica a los sprints anteriores:
- El agente nunca conoce el motor TTS concreto, solo TTSProvider, resuelto
  via TTSProviderFactory si no se inyecta uno.
- NUNCA modifica el Guion: cada escena se sintetiza con su
  guion_narracion EXACTO, sin reescribir, resumir ni cambiar orden.
- Atomicidad estricta: si CUALQUIER escena falla (el motor TTS explota,
  devuelve audio vacio, o la duracion no se puede medir), se lanza
  NarradorError de inmediato y la funcion nunca retorna. Como main.py solo
  persiste despues de recibir el resultado completo, esto garantiza que
  nunca se graba un resultado parcial (ni narracion.json ni ningun
  escena_NN.mp3) — no hace falta limpieza manual de archivos a medio
  escribir, porque nunca llegan a escribirse.
"""

import logging

from pydantic import ValidationError

from models.producto import Producto
from models.guion import Guion
from models.narracion import Narracion, NarracionEscena
from providers.tts_provider import TTSProvider
from providers.tts_provider_factory import TTSProviderFactory

logger = logging.getLogger(__name__)

# Convencion de nombre de archivo por escena. Vive aca (no en main.py)
# porque es el Narrador quien decide como se llaman sus propios artefactos
# — main.py solo decide EN QUE CARPETA persistirlos.
NOMBRE_ARCHIVO_ESCENA = "escena_{:02d}.mp3"

# Voz por defecto segun el idioma del Producto. Si el idioma no esta en
# este mapa, el provider aplica su propia voz por defecto.
VOCES_POR_IDIOMA = {
    "es-AR": "es-AR-ElenaNeural",
    "es-MX": "es-MX-DaliaNeural",
    "es-ES": "es-ES-ElviraNeural",
}


class NarradorError(Exception):
    """Error propio del agente. Se lanza ante la PRIMERA escena que falle
    (sintesis, audio vacio, o duracion no medible) y corta de inmediato —
    nunca se devuelve un resultado parcial."""


def generar_narracion(
    producto: Producto,
    guion: Guion,
    provider: TTSProvider | None = None,
) -> tuple[Narracion, dict[str, bytes]]:
    """Punto de entrada del agente. Recibe el Producto y el Guion ya
    validados, devuelve (Narracion validada, {nombre_archivo: audio_bytes})
    con un audio independiente por cada escena del guion.

    Si no se inyecta un provider, se resuelve vía TTSProviderFactory según
    TTS_PROVIDER. Este agente no conoce ninguna implementación concreta de
    TTSProvider."""

    provider = provider or TTSProviderFactory.create()
    voz_default = VOCES_POR_IDIOMA.get(producto.idioma)

    logger.info("Narrador: generando narracion por escenas...")

    escenas_narracion: list[dict] = []
    audios: dict[str, bytes] = {}
    voz_utilizada: str | None = None

    for escena in guion.escenas:
        nombre_archivo = NOMBRE_ARCHIVO_ESCENA.format(escena.numero)

        try:
            audio_bytes, metadata_audio = provider.sintetizar(
                texto=escena.guion_narracion,
                voz=voz_default,
                idioma=producto.idioma,
            )
        except Exception as exc:  # cualquier falla del motor TTS se traduce a un error propio
            logger.error("Fallo la sintesis de la escena %d: %s", escena.numero, exc)
            raise NarradorError(
                f"Fallo la sintesis de voz en la escena {escena.numero} "
                f"del producto '{producto.id}': {exc}"
            ) from exc

        if not audio_bytes:
            raise NarradorError(
                f"El motor TTS devolvio audio vacio para la escena "
                f"{escena.numero} del producto '{producto.id}'."
            )

        duracion = metadata_audio.get("duracion_segundos")
        if not duracion or duracion <= 0:
            raise NarradorError(
                f"No se pudo medir la duracion real del audio de la "
                f"escena {escena.numero} del producto '{producto.id}'."
            )

        voz_utilizada = metadata_audio.get("voz", voz_utilizada)
        audios[nombre_archivo] = audio_bytes
        escenas_narracion.append(
            {
                "numero": escena.numero,
                "archivo_audio": nombre_archivo,
                "duracion_real_segundos": duracion,
                "texto": escena.guion_narracion,
            }
        )

    datos_narracion = {
        "producto_id": producto.id,
        "idioma": producto.idioma,
        "voz": voz_utilizada,
        "duracion_total_segundos": sum(
            e["duracion_real_segundos"] for e in escenas_narracion
        ),
        "escenas": escenas_narracion,
    }

    try:
        narracion = Narracion.model_validate(datos_narracion)
    except ValidationError as exc:
        logger.error("La metadata de la narracion no paso la validacion de Narracion: %s", exc)
        raise NarradorError(
            f"Validacion fallida para producto '{producto.id}':\n{exc}"
        ) from exc

    logger.info(
        "Narrador: narracion generada con %d escenas (%.1fs totales, voz=%s)",
        len(narracion.escenas),
        narracion.duracion_total_segundos,
        narracion.voz,
    )
    return narracion, audios
