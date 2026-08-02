"""
TTSProviderFactory — análoga a ProviderFactory, pero para motores de
texto-a-voz (TTSProvider) en vez de modelos de lenguaje (LLMProvider).

Se mantiene como una factory separada e independiente de ProviderFactory
(ese archivo no se modifica, tal como pide el Sprint 4.0) porque son dos
decisiones de configuración con ciclos de vida distintos: elegir un LLM y
elegir un motor TTS no tienen por qué cambiar juntos ni depender uno del
otro.

Misma filosofía: factory simple (sin Singleton, sin Service Locator, sin
frameworks de DI), falla rápido si TTS_PROVIDER no está configurado o no
es reconocido, nunca cae a un proveedor por defecto en silencio.
"""

import os

from providers.tts_provider import TTSProvider
from providers.edge_tts_provider import EdgeTTSProvider


class TTSProviderFactoryError(Exception):
    """Se lanza cuando TTS_PROVIDER no está configurado o no es reconocido."""


# Registro de motores TTS disponibles. Agregar uno nuevo (ej. gTTS, o un
# servicio pago) = agregar una linea aca + su clase en providers/.
_TTS_PROVIDERS: dict[str, type[TTSProvider]] = {
    "edge_tts": EdgeTTSProvider,
}


class TTSProviderFactory:
    @staticmethod
    def create(nombre_proveedor: str | None = None) -> TTSProvider:
        nombre = (nombre_proveedor or os.getenv("TTS_PROVIDER", "")).strip().lower()

        if not nombre:
            raise TTSProviderFactoryError(
                "No se configuro TTS_PROVIDER. Definilo en el .env con uno "
                f"de estos valores: {', '.join(_TTS_PROVIDERS)}"
            )

        clase_provider = _TTS_PROVIDERS.get(nombre)
        if clase_provider is None:
            raise TTSProviderFactoryError(
                f"Motor TTS desconocido: '{nombre}'. "
                f"Proveedores disponibles: {', '.join(sorted(_TTS_PROVIDERS))}"
            )

        return clase_provider()
