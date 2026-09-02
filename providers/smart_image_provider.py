"""
SmartImageProvider — implementación de ImageProvider con failover
automático entre varios proveedores concretos, en el orden que indique
IMAGE_PROVIDER_PRIORITY.

Desde el Sprint 5.2, además es ADAPTATIVO dentro de una misma ejecución:
recuerda cuál fue el último proveedor que respondió con éxito, y lo prueba
primero en la siguiente escena. Esto evita desperdiciar una llamada (y
potencialmente sumar al rate limit) contra un proveedor que ya sabemos que
está caído/agotado para el resto del video.

Es, en sí mismo, un ImageProvider más — GeneradorVisual lo recibe (a través
de ImageProviderFactory, cuando IMAGE_PROVIDER=auto) exactamente igual que
recibiría un PollinationsImageProvider o un GeminiImageProvider directo.
El agente nunca sabe que hay múltiples proveedores probándose por detrás,
ni que hay un "preferido" cambiando entre escenas — para él, siempre es
"un ImageProvider que devuelve (bytes, metadata)".

Toda la decisión de "probar el siguiente si el actual falla" (y de "por
cuál empezar") vive acá, en la capa de Providers — nunca en el agente.

Import diferido de ImageProviderFactory: este módulo NO puede importar
ImageProviderFactory a nivel de archivo, porque ImageProviderFactory
importa este módulo para poder registrar "auto" → SmartImageProvider en su
propio diccionario. Importarlo recién dentro del método evita el ciclo sin
necesidad de reestructurar nada más.
"""

import logging
import os

from providers.image_provider import ImageProvider, ImageProviderError

logger = logging.getLogger(__name__)


class SmartImageProvider(ImageProvider):
    def __init__(self, prioridad: list[str] | None = None):
        nombres = prioridad or self._leer_prioridad_desde_env()
        if not nombres:
            raise ImageProviderError(
                "No se configuro IMAGE_PROVIDER_PRIORITY. Definila en el "
                ".env con una lista separada por comas, ej: "
                "cloudflare,huggingface,gemini"
            )
        self.prioridad = nombres

        # Cache en memoria, solo dura esta ejecucion del proceso — nunca se
        # persiste en disco (ni JSON, ni SQLite, ni ningun otro medio). Cada
        # corrida nueva de main.py arranca de nuevo con self.prioridad tal
        # cual la definio IMAGE_PROVIDER_PRIORITY, sin favoritismos previos.
        self.ultimo_proveedor_exitoso: str | None = None

    @staticmethod
    def _leer_prioridad_desde_env() -> list[str]:
        valor = os.getenv("IMAGE_PROVIDER_PRIORITY", "")
        return [nombre.strip().lower() for nombre in valor.split(",") if nombre.strip()]

    def _calcular_orden_intento(self) -> list[str]:
        """Si ya hubo un exito previo en esta ejecucion, lo mueve al frente
        y conserva el resto de la prioridad original en su mismo orden
        relativo — nunca duplica proveedores. Si todavia no hubo ningun
        exito, usa la prioridad original tal cual."""
        ultimo = self.ultimo_proveedor_exitoso
        if ultimo is not None and ultimo in self.prioridad:
            resto = [nombre for nombre in self.prioridad if nombre != ultimo]
            return [ultimo] + resto
        return list(self.prioridad)

    def generar_imagen(self, prompt: str, ancho: int, alto: int) -> tuple[bytes, dict]:
        from providers.image_provider_factory import ImageProviderFactory

        orden = self._calcular_orden_intento()

        if self.ultimo_proveedor_exitoso and orden[0] == self.ultimo_proveedor_exitoso:
            logger.info("SmartImageProvider: intentando primero con %s", orden[0])

        errores: list[str] = []

        for nombre in orden:
            try:
                provider = ImageProviderFactory.create(nombre)
                resultado = provider.generar_imagen(prompt, ancho, alto)
            except Exception as exc:  # HTTP, timeout, quota, rate limit, lo que sea
                logger.warning("SmartImageProvider: %s fallo (%s)", nombre, exc)
                errores.append(f"{nombre}: {exc}")
                continue

            if nombre != self.ultimo_proveedor_exitoso:
                logger.info("SmartImageProvider: nuevo proveedor preferido: %s", nombre)
            self.ultimo_proveedor_exitoso = nombre
            return resultado

        raise ImageProviderError(
            "Todos los proveedores de la prioridad fallaron para esta "
            f"escena: {' | '.join(errores)}"
        )
