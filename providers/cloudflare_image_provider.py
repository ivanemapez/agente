"""
CloudflareImageProvider — implementación concreta de ImageProvider usando
Cloudflare Workers AI, modelo FLUX.1 [schnell] (`@cf/black-forest-labs/flux-1-schnell`).

Confirmado como el proveedor gratuito más estable de los tres nuevos: tier
gratuito documentado de 10.000 neuronas/día (sin tarjeta), suficiente para
~2000 imágenes/día con flux-1-schnell a resoluciones chicas. API REST
simple vía `requests` — no requiere un SDK propio.

No usa un SDK oficial de Python porque Cloudflare no publica uno para
Workers AI: la propia documentación oficial de Cloudflare expone esto como
un endpoint REST directo, así que "usar únicamente APIs públicas
documentadas" significa exactamente esto: POST autenticado con Bearer
token, sin envolver nada que Cloudflare no haya documentado.
"""

import base64
import os
import time

import requests

from providers.image_provider import ImageProvider

DEFAULT_MODEL = "@cf/black-forest-labs/flux-1-schnell"
TIMEOUT_SEGUNDOS = 60


class CloudflareImageProvider(ImageProvider):
    def __init__(
        self,
        modelo: str | None = None,
        account_id: str | None = None,
        api_token: str | None = None,
    ):
        self.modelo = modelo or os.getenv("CLOUDFLARE_IMAGE_MODEL", DEFAULT_MODEL)
        self.account_id = account_id or os.getenv("CLOUDFLARE_ACCOUNT_ID")
        self.api_token = api_token or os.getenv("CLOUDFLARE_API_TOKEN")

    def generar_imagen(self, prompt: str, ancho: int, alto: int) -> tuple[bytes, dict]:
        if not self.account_id or not self.api_token:
            raise RuntimeError(
                "Faltan CLOUDFLARE_ACCOUNT_ID y/o CLOUDFLARE_API_TOKEN en el entorno."
            )

        url = (
            f"https://api.cloudflare.com/client/v4/accounts/"
            f"{self.account_id}/ai/run/{self.modelo}"
        )
        headers = {"Authorization": f"Bearer {self.api_token}"}
        payload = {"prompt": prompt, "width": ancho, "height": alto}

        inicio = time.monotonic()
        respuesta = requests.post(url, headers=headers, json=payload, timeout=TIMEOUT_SEGUNDOS)
        respuesta.raise_for_status()
        tiempo_generacion = round(time.monotonic() - inicio, 2)

        datos = respuesta.json()
        if not datos.get("success", False):
            raise RuntimeError(f"Cloudflare Workers AI devolvio un error: {datos.get('errors')}")

        imagen_bytes = base64.b64decode(datos["result"]["image"])

        metadata = {
            "formato": "jpeg",  # flux-1-schnell en Workers AI devuelve JPEG en base64
            "proveedor": "cloudflare",
            "modelo": self.modelo,
            "tiempo_generacion": tiempo_generacion,
            "prompt_final": prompt,
        }
        return imagen_bytes, metadata
