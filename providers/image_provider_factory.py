"""
ImageProviderFactory — análoga a ProviderFactory y TTSProviderFactory, para
proveedores de generación de imágenes (ImageProvider).

Se mantiene como factory separada e independiente de las otras dos (ningún
archivo existente se modifica) porque elegir un LLM, un motor TTS, y un
proveedor de imágenes son tres decisiones de configuración con ciclos de
vida propios.

Misma filosofía: factory simple (sin Singleton, sin Service Locator, sin
frameworks de DI), falla rápido si IMAGE_PROVIDER no está configurado o no
es reconocido, nunca cae a un proveedor por defecto en silencio.

Agregar un proveedor nuevo en el futuro (ej. OpenAIImageProvider o
GoogleImagenProvider, cuando el proyecto empiece a generar ingresos) implica
exactamente dos pasos: crear su clase en providers/, y agregar una entrada
acá. El agente GeneradorVisual no cambia ni una línea.

Desde el Sprint 5.1, "auto" es una entrada mas de este mismo registro:
apunta a SmartImageProvider, que internamente prueba varios proveedores en
orden de prioridad (IMAGE_PROVIDER_PRIORITY) hasta que uno responda. No
necesita ningun caso especial en create() — se construye exactamente igual
que cualquier otro proveedor (SmartImageProvider() sin argumentos, leyendo
su propia configuracion del entorno).
"""

import os

from providers.image_provider import ImageProvider
from providers.pollinations_image_provider import PollinationsImageProvider
#from providers.fal_image_provider import FalImageProvider
from providers.gemini_image_provider import GeminiImageProvider
from providers.huggingface_image_provider import HuggingFaceImageProvider
from providers.cloudflare_image_provider import CloudflareImageProvider
from providers.smart_image_provider import SmartImageProvider


class ImageProviderFactoryError(Exception):
    """Se lanza cuando IMAGE_PROVIDER no está configurado o no es reconocido."""


_IMAGE_PROVIDERS: dict[str, type[ImageProvider]] = {
    "pollinations": PollinationsImageProvider,
    #"fal": FalImageProvider,
    "gemini": GeminiImageProvider,
    "huggingface": HuggingFaceImageProvider,
    "cloudflare": CloudflareImageProvider,
    "auto": SmartImageProvider,
}


class ImageProviderFactory:
    @staticmethod
    def create(nombre_proveedor: str | None = None) -> ImageProvider:
        nombre = (nombre_proveedor or os.getenv("IMAGE_PROVIDER", "")).strip().lower()

        if not nombre:
            raise ImageProviderFactoryError(
                "No se configuro IMAGE_PROVIDER. Definilo en el .env con "
                f"uno de estos valores: {', '.join(_IMAGE_PROVIDERS)}"
            )

        clase_provider = _IMAGE_PROVIDERS.get(nombre)
        if clase_provider is None:
            raise ImageProviderFactoryError(
                f"Proveedor de imagenes desconocido: '{nombre}'. "
                f"Proveedores disponibles: {', '.join(sorted(_IMAGE_PROVIDERS))}"
            )

        return clase_provider()
