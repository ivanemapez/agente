"""
PollinationsImageProvider — implementación concreta de ImageProvider usando
Pollinations AI (https://gen.pollinations.ai), modelo Flux.

Justificación técnica de la elección para el Sprint 5.0 (comparada contra
FLUX/Stable Diffusion/ComfyUI local, y contra HuggingFace Inference):
- Cero cómputo local: no requiere GPU propia ni instalación de pesos de
  varios GB — algo que FLUX/SD/ComfyUI local sí exigen, y que los vuelve
  inviables para un MVP que se corre en una máquina de desarrollo normal.
- Integración mínima: una sola llamada HTTP GET, sin SDK pesado.
- Sin cold-starts impredecibles: a diferencia del free tier de HuggingFace
  Inference (que puede tardar 20-60s si el modelo no está "caliente"),
  Pollinations mantiene su propia infraestructura GPU dedicada del lado
  del servidor.
- Acceso real a Flux, no a un modelo de menor calidad.

Nota honesta sobre autenticación: Pollinations migró en 2026 a un endpoint
unificado (gen.pollinations.ai) que requiere una API key gratuita (sin
tarjeta) obtenida en enter.pollinations.ai — ya no es "cero registro" como
en versiones anteriores. Esto NO es una desventaja frente al resto del
stack: es el mismo nivel de fricción que ya aceptamos con Gemini.

No escribe nada en disco: devuelve los bytes de la imagen tal cual los
recibe, más metadata (incluido el formato REAL medido del Content-Type de
la respuesta, no asumido).
"""

import os
import time
import urllib.parse

import requests

from providers.image_provider import ImageProvider

BASE_URL = "https://gen.pollinations.ai/image/"
DEFAULT_MODEL = "flux"
TIMEOUT_SEGUNDOS = 60


class PollinationsImageProvider(ImageProvider):
    def __init__(self, modelo: str | None = None, api_key: str | None = None):
        self.modelo = modelo or os.getenv("IMAGE_MODEL", DEFAULT_MODEL)
        self.api_key = api_key or os.getenv("POLLINATIONS_API_KEY")

        print("API KEY:", self.api_key)
        print("MODELO:", self.modelo)

    def generar_imagen(self, prompt: str, ancho: int, alto: int) -> tuple[bytes, dict]:
        url = BASE_URL + urllib.parse.quote(prompt)
        params = {"model": self.modelo, "width": ancho, "height": alto}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

        print("URL:", url)
        print("PARAMS:", params)
        print("HEADERS:", headers)

        inicio = time.monotonic()
        respuesta = requests.get(
            url,
            params=params,
            headers=headers,
            timeout=TIMEOUT_SEGUNDOS,
        )

        print("STATUS:", respuesta.status_code)
        print("BODY:", respuesta.text)

        respuesta.raise_for_status()
        tiempo_generacion = round(time.monotonic() - inicio, 2)

        # Medimos el formato real de la respuesta en vez de asumirlo — el
        # Content-Type es la fuente de verdad, no una convencion fija.
        content_type = respuesta.headers.get("Content-Type", "image/jpeg")
        formato = "png" if "png" in content_type else "jpeg"

        metadata = {
            "formato": formato,
            "proveedor": "pollinations",
            "modelo": self.modelo,
            "tiempo_generacion": tiempo_generacion,
            # Pollinations no reescribe el prompt, asi que el "final" es el
            # mismo que se envio. Un proveedor futuro que si lo enriquezca
            # (ej. OpenAI Images) puede devolver aca el prompt real usado.
            "prompt_final": prompt,
        }
        return respuesta.content, metadata
