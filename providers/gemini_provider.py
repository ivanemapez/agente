"""
GeminiProvider — implementación concreta de LLMProvider usando Google Gemini.
"""

import os

from google import genai

from providers.llm_provider import LLMProvider


DEFAULT_MODEL = "gemini-2.5-flash"


class GeminiProvider(LLMProvider):
    def __init__(
        self,
        model: str | None = None,
        client: genai.Client | None = None,
    ):
        self.model = model or os.getenv("GEMINI_MODEL", DEFAULT_MODEL)

        self.client = client or genai.Client(
            api_key=os.getenv("GEMINI_API_KEY")
        )

    def generar(
        self,
        system_prompt: str,
        mensaje_usuario: str,
    ) -> str:

        respuesta = self.client.models.generate_content(
            model=self.model,
            contents=mensaje_usuario,
            config={
                "system_instruction": system_prompt,
                "temperature": 0.7,
            },
        )

        return respuesta.text