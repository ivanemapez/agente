"""
HuggingFaceImageProvider — implementación concreta de ImageProvider usando
la Inference API de HuggingFace (paquete oficial `huggingface_hub`,
clase `InferenceClient`, método `text_to_image`).

Requiere un token gratuito (HF_TOKEN) de una cuenta de HuggingFace sin
tarjeta. El tier gratuito no publica límites fijos ("rate-limited", varían
según el modelo y la carga), pero es estable para el volumen de un MVP.

`text_to_image` devuelve un objeto PIL.Image en memoria — nunca escribe en
disco, coherente con el resto de los providers del proyecto.
"""

import io
import os
import time

from huggingface_hub import InferenceClient

from providers.image_provider import ImageProvider

DEFAULT_MODEL = "black-forest-labs/FLUX.1-schnell"


class HuggingFaceImageProvider(ImageProvider):
    def __init__(self, modelo: str | None = None, token: str | None = None):
        self.modelo = modelo or os.getenv("HUGGINGFACE_IMAGE_MODEL", DEFAULT_MODEL)
        self.client = InferenceClient(token=token or os.getenv("HF_TOKEN"))

    def generar_imagen(self, prompt: str, ancho: int, alto: int) -> tuple[bytes, dict]:
        inicio = time.monotonic()
        imagen = self.client.text_to_image(
            prompt,
            model=self.modelo,
            width=ancho,
            height=alto,
        )
        tiempo_generacion = round(time.monotonic() - inicio, 2)

        formato_pil = (imagen.format or "PNG").upper()
        formato = "png" if formato_pil == "PNG" else "jpeg"

        buffer = io.BytesIO()
        imagen.save(buffer, format=formato_pil)

        metadata = {
            "formato": formato,
            "proveedor": "huggingface",
            "modelo": self.modelo,
            "tiempo_generacion": tiempo_generacion,
            # FLUX.1-schnell no reescribe el prompt recibido.
            "prompt_final": prompt,
        }
        return buffer.getvalue(), metadata
