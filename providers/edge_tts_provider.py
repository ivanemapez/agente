"""
EdgeTTSProvider — implementación concreta de TTSProvider usando Microsoft
Edge TTS (paquete `edge-tts`, librería de terceros que usa el mismo
servicio gratuito de síntesis de voz que el lector en voz alta de
Microsoft Edge).

Justificación técnica de la elección para el Sprint 4.0:
- Gratis y sin API key: no compromete el objetivo del MVP de no depender
  de servicios pagos mientras se valida el negocio.
- Voces neuronales, no robóticas — a diferencia de un motor 100% offline
  como pyttsx3 (que delega en el sintetizador del sistema operativo y
  suena claramente artificial), Edge TTS se acerca al objetivo explícito
  del proyecto: sonar como un creador de contenido real, no como una IA
  leyendo texto.
- Soporta el campo `idioma` que Producto ya definía (ej. "es-AR") con
  voces nativas para varias variantes de español — hasta este sprint ese
  campo no se usaba en ningún lado del pipeline.
- Es una librería, no un contrato de API con SLA: el riesgo de que
  Microsoft cambie o bloquee el servicio no oficial que usa queda
  absorbido por la interfaz TTSProvider — reemplazarlo por otro motor
  (gTTS, un servicio pago, etc.) el día de mañana no toca el agente
  Narrador ni el resto del pipeline.

No escribe nada en disco: sintetiza el audio completo en memoria (vía
streaming de edge-tts) y devuelve los bytes crudos + metadata medida
directamente de esos bytes (no estimada).
"""

import asyncio
import io
import os

import edge_tts
from mutagen.mp3 import MP3

from providers.tts_provider import TTSProvider

DEFAULT_VOZ = "es-AR-ElenaNeural"
FORMATO_AUDIO = "mp3"


class EdgeTTSProvider(TTSProvider):
    def __init__(self, voz: str | None = None):
        self.voz = voz or os.getenv("TTS_VOZ", DEFAULT_VOZ)

    def sintetizar(self, texto: str, voz: str | None, idioma: str) -> tuple[bytes, dict]:
        voz_final = voz or self.voz

        audio_bytes = asyncio.run(self._generar_audio(texto, voz_final))

        # Medimos la duracion y el sample rate reales del audio generado,
        # en vez de estimarlos — el Sprint 4.5 va a necesitar el dato real
        # para sincronizar video, no una aproximacion.
        info = MP3(io.BytesIO(audio_bytes))
        metadata = {
            "duracion_segundos": round(info.info.length, 2),
            "formato": FORMATO_AUDIO,
            "voz": voz_final,
            "sample_rate": info.info.sample_rate,
        }
        return audio_bytes, metadata

    @staticmethod
    async def _generar_audio(texto: str, voz: str) -> bytes:
        """Sintetiza el audio completo en memoria, sin tocar el disco."""
        comunicador = edge_tts.Communicate(texto, voz)
        buffer = io.BytesIO()
        async for chunk in comunicador.stream():
            if chunk["type"] == "audio":
                buffer.write(chunk["data"])
        return buffer.getvalue()
