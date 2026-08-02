"""
Interfaz TTSProvider.

Mismo principio que LLMProvider, pero para texto-a-voz: cualquier motor de
síntesis de voz (Edge TTS hoy, otro mañana) debe implementar este
contrato. El agente Narrador solo conoce esta interfaz — nunca un motor
concreto. Cambiar de motor TTS es cambiar una línea de configuración, no
tocar el Narrador.

Deliberadamente no escribe nada en disco: devuelve los bytes del audio en
memoria. La persistencia (dónde y cómo guardar el archivo) es
responsabilidad de quien orquesta el pipeline, no del provider — así el
Narrador (y este contrato) nunca dependen de la convención de carpetas
output/.
"""

from abc import ABC, abstractmethod


class TTSProvider(ABC):
    @abstractmethod
    def sintetizar(self, texto: str, voz: str | None, idioma: str) -> tuple[bytes, dict]:
        """Convierte `texto` en audio hablado con la voz/idioma indicados.

        Devuelve una tupla (audio_bytes, metadata), donde metadata es un
        dict con al menos: duracion_segundos, formato, voz, sample_rate.
        Quien llama es responsable de persistir audio_bytes y de construir
        el modelo Narracion a partir de metadata."""
        raise NotImplementedError
