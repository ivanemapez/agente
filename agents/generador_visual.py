"""
GeneradorVisual — quinto agente del pipeline.

Transforma cada escena del Storyboard en una imagen, y devuelve un Visual
(metadata) junto con los bytes de cada imagen generada. NO genera video, NO
usa MoviePy/FFmpeg, NO une imágenes, NO agrega música, NO sincroniza audio
— eso es responsabilidad de un agente futuro. Su única responsabilidad es
producir el material visual, escena por escena.

No lee archivos, no escribe en disco, no depende de output/ — recibe
modelos Pydantic (Storyboard, Narracion) y devuelve datos en memoria. La
persistencia queda a cargo de main.py, exactamente igual que con el
Narrador.

Filosofía idéntica a los sprints anteriores:
- El agente nunca conoce el proveedor de imágenes concreto, solo
  ImageProvider, resuelto vía ImageProviderFactory si no se inyecta uno.
- NUNCA modifica el Storyboard: usa el prompt_imagen de cada escena
  EXACTAMENTE como está — no reescribe ni reinterpreta.
- Atomicidad estricta: si CUALQUIER escena falla (el proveedor explota,
  devuelve imagen vacía, o la respuesta no valida), se lanza
  GeneradorVisualError de inmediato y no se devuelve nada — idéntico
  comportamiento al Narrador.
"""

import logging

from pydantic import ValidationError

from models.storyboard import Storyboard
from models.narracion import Narracion
from models.visual import Visual
from providers.image_provider import ImageProvider
from providers.image_provider_factory import ImageProviderFactory

logger = logging.getLogger(__name__)

# Convencion de nombre de archivo por escena. Vive aca (no en main.py)
# porque es el GeneradorVisual quien decide como se llaman sus propios
# artefactos — main.py solo decide EN QUE CARPETA persistirlos.
NOMBRE_ARCHIVO_ESCENA = "escena_{:02d}.{ext}"

# Formato vertical para YouTube Shorts, consistente con el resto del
# proyecto (definido desde el diseño original del video_builder).
ANCHO_IMAGEN = 1080
ALTO_IMAGEN = 1920


class GeneradorVisualError(Exception):
    """Error propio del agente. Se lanza ante la PRIMERA escena que falle
    (generación, imagen vacía, o validación) y corta de inmediato — nunca
    se devuelve un resultado parcial."""


def generar_visual(
    storyboard: Storyboard,
    narracion: Narracion,
    provider: ImageProvider | None = None,
) -> tuple[Visual, dict[str, bytes]]:
    """Punto de entrada del agente. Recibe el Storyboard y la Narracion ya
    validados, devuelve (Visual validado, {nombre_archivo: imagen_bytes})
    con una imagen independiente por cada escena del storyboard.

    Si no se inyecta un provider, se resuelve vía ImageProviderFactory
    según IMAGE_PROVIDER. Este agente no conoce ninguna implementación
    concreta de ImageProvider."""

    provider = provider or ImageProviderFactory.create()

    logger.info("GeneradorVisual: generando imagenes por escena...")

    escenas_visual: list[dict] = []
    imagenes: dict[str, bytes] = {}

    for escena in storyboard.escenas:
        try:
            imagen_bytes, metadata = provider.generar_imagen(
                prompt=escena.prompt_imagen,
                ancho=ANCHO_IMAGEN,
                alto=ALTO_IMAGEN,
            )
        except Exception as exc:  # cualquier falla del proveedor se traduce a un error propio
            logger.error("Fallo la generacion de imagen de la escena %d: %s", escena.numero, exc)
            raise GeneradorVisualError(
                f"Fallo la generacion de imagen en la escena {escena.numero} "
                f"del producto '{storyboard.producto_id}': {exc}"
            ) from exc

        if not imagen_bytes:
            raise GeneradorVisualError(
                f"El proveedor de imagenes devolvio contenido vacio para "
                f"la escena {escena.numero} del producto '{storyboard.producto_id}'."
            )

        formato = metadata.get("formato")
        if not formato:
            raise GeneradorVisualError(
                f"No se pudo determinar el formato de la imagen de la "
                f"escena {escena.numero} del producto '{storyboard.producto_id}'."
            )

        extension = "jpg" if formato == "jpeg" else formato
        nombre_archivo = NOMBRE_ARCHIVO_ESCENA.format(escena.numero, ext=extension)

        imagenes[nombre_archivo] = imagen_bytes
        escenas_visual.append(
            {
                "numero": escena.numero,
                "archivo_imagen": nombre_archivo,
                "prompt_utilizado": metadata.get("prompt_final", escena.prompt_imagen),
                "ancho": ANCHO_IMAGEN,
                "alto": ALTO_IMAGEN,
                "formato": formato,
                "proveedor": metadata.get("proveedor", "desconocido"),
                "modelo": metadata.get("modelo", "desconocido"),
                "tiempo_generacion": metadata.get("tiempo_generacion", 0),
            }
        )

    datos_visual = {
        "producto_id": storyboard.producto_id,
        "imagenes_por_escena": escenas_visual,
        "duracion_total_segundos": narracion.duracion_total_segundos,
    }

    try:
        visual = Visual.model_validate(datos_visual)
    except ValidationError as exc:
        logger.error("La metadata de las imagenes no paso la validacion de Visual: %s", exc)
        raise GeneradorVisualError(
            f"Validacion fallida para producto '{storyboard.producto_id}':\n{exc}"
        ) from exc

    logger.info(
        "GeneradorVisual: %d imagenes generadas",
        len(visual.imagenes_por_escena),
    )
    return visual, imagenes
