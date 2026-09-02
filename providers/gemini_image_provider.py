"""
GeminiImageProvider — implementación concreta de ImageProvider usando el
modelo de generación de imágenes de Gemini (gemini-2.5-flash-image, alias
"Nano Banana"), vía el mismo SDK `google-genai` que ya usa GeminiProvider
(el LLMProvider) para texto.

ADVERTENCIA HONESTA sobre el tier gratuito (verificada activamente antes
de escribir este archivo, no asumida): las fuentes sobre si la generación
de imágenes de Gemini sigue siendo gratuita en 2026 son contradictorias.
Algunas documentan hasta 500 imágenes/día sin costo; un reporte técnico de
marzo de 2026 documenta el caso opuesto — que el tier gratuito dejó de
soportar generación de imágenes y ahora requiere billing habilitado. Por
eso este proveedor NO se pone primero en la prioridad por defecto del
.env.example. Probalo vos con tu propia cuenta antes de confiar en él.

Reutiliza GEMINI_API_KEY (la misma que ya usa el LLMProvider) — no hace
falta una key nueva si ya tenés Gemini configurado para el resto del
pipeline.

Gemini no expone un parámetro directo de ancho/alto en píxeles como
Pollinations o Cloudflare: se controla por relación de aspecto dentro del
prompt. Por eso este provider ENRIQUECE el prompt agregando la relación de
aspecto correspondiente a `ancho`/`alto`, y ese es justo el caso de uso
para el que se diseñó `prompt_final` en el Sprint 5.0 — el prompt_final
devuelto es el prompt YA enriquecido, no el original.
"""

import math
import os
import time

from google import genai

from providers.image_provider import ImageProvider

DEFAULT_MODEL = "gemini-2.5-flash-image"


class GeminiImageProvider(ImageProvider):
    def __init__(self, modelo: str | None = None, client: genai.Client | None = None):
        self.modelo = modelo or os.getenv("GEMINI_IMAGE_MODEL", DEFAULT_MODEL)
        self.client = client or genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

    def generar_imagen(self, prompt: str, ancho: int, alto: int) -> tuple[bytes, dict]:
        prompt_enriquecido = f"{prompt}, aspect ratio {self._relacion_aspecto(ancho, alto)}"

        inicio = time.monotonic()
        respuesta = self.client.models.generate_content(
            model=self.modelo,
            contents=[prompt_enriquecido],
        )
        tiempo_generacion = round(time.monotonic() - inicio, 2)

        for part in respuesta.candidates[0].content.parts:
            inline_data = getattr(part, "inline_data", None)
            if inline_data is not None:
                mime = inline_data.mime_type or "image/png"
                formato = "png" if "png" in mime else "jpeg"
                metadata = {
                    "formato": formato,
                    "proveedor": "gemini",
                    "modelo": self.modelo,
                    "tiempo_generacion": tiempo_generacion,
                    "prompt_final": prompt_enriquecido,
                }
                return inline_data.data, metadata

        raise RuntimeError(
            f"Gemini no devolvio datos de imagen para el modelo '{self.modelo}' "
            "(la respuesta no incluyo ninguna parte con inline_data)."
        )

    @staticmethod
    def _relacion_aspecto(ancho: int, alto: int) -> str:
        divisor = math.gcd(ancho, alto)
        return f"{ancho // divisor}:{alto // divisor}"
