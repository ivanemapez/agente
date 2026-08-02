"""
ProviderFactory — punto único de decisión sobre qué LLMProvider usar.

Responsabilidad única: leer la variable de entorno LLM_PROVIDER y devolver
una instancia concreta de LLMProvider. Es la ÚNICA pieza del proyecto que
conoce qué proveedores existen; los agentes solo conocen la interfaz
LLMProvider.

La factory utiliza imports diferidos (lazy imports): el módulo del proveedor
solo se importa cuando realmente se necesita. De esta forma, el proyecto no
requiere tener instalados los SDK de todos los proveedores al mismo tiempo.
"""

import os

from providers.llm_provider import LLMProvider


class ProviderFactoryError(Exception):
    """Se lanza cuando LLM_PROVIDER no está configurado o no es reconocido."""


class ProviderFactory:
    """Construye el LLMProvider correcto según la configuración."""

    @staticmethod
    def create(nombre_proveedor: str | None = None) -> LLMProvider:
        """Devuelve una instancia nueva de LLMProvider.

        Si no se pasa `nombre_proveedor`, se utiliza la variable de entorno
        LLM_PROVIDER.
        """

        nombre = (nombre_proveedor or os.getenv("LLM_PROVIDER", "")).strip().lower()

        if not nombre:
            raise ProviderFactoryError(
                "No se configuró LLM_PROVIDER. "
                "Valores válidos: anthropic, gemini."
            )

        if nombre == "gemini":
            from providers.gemini_provider import GeminiProvider

            return GeminiProvider()

        if nombre == "anthropic":
            from providers.anthropic_provider import AnthropicProvider

            return AnthropicProvider()

        raise ProviderFactoryError(
            f"Proveedor de LLM desconocido: '{nombre}'. "
            "Proveedores disponibles: anthropic, gemini."
        )