"""
GeminiProvider — implementación concreta de LLMProvider usando Google Gemini.
"""

import os
import time

from google import genai

from providers.llm_provider import LLMProvider


DEFAULT_MODEL = "gemini-3.5-flash-lite"


class GeminiProvider(LLMProvider):
    def __init__(
        self,
        model: str | None = None,
        client: genai.Client | None = None,
    ):
        api_key = os.getenv("GEMINI_API_KEY")

        if not api_key:
            raise ValueError(
                "No se encontró GEMINI_API_KEY en el archivo .env."
            )

        self.model = model or os.getenv(
            "GEMINI_MODEL",
            DEFAULT_MODEL,
        )

        self.client = client or genai.Client(api_key=api_key)

    def generar(
        self,
        system_prompt: str,
        mensaje_usuario: str,
    ) -> str:

        ultimo_error = None

        for intento in range(3):
            try:
                respuesta = self.client.models.generate_content(
                    model=self.model,
                    contents=mensaje_usuario,
                    config={
                        "system_instruction": system_prompt,
                        "temperature": 0.7,
                    },
                )

                if not respuesta.text:
                    raise RuntimeError(
                        "Gemini devolvió una respuesta vacía."
                    )

                return respuesta.text
                #texto = respuesta.text

                #print("\n========== RESPUESTA GEMINI ==========")
                #print(repr(texto))
                #print("======================================\n")

                #return texto

            except Exception as exc:
                ultimo_error = exc

                # Reintentar únicamente cuando Google devuelve
                # "503 UNAVAILABLE"
                if "503" in str(exc) and intento < 2:
                    espera = (intento + 1) * 5
                    time.sleep(espera)
                    continue

                raise

        raise ultimo_error
