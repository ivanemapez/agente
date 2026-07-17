"""
AnthropicProvider — implementacion concreta de LLMProvider usando la API
de Anthropic. Es el unico archivo del proyecto que sabe que existe el
paquete `anthropic` y como se llama a esa API.
"""

import os

from anthropic import Anthropic

from providers.llm_provider import LLMProvider

DEFAULT_MODEL = "claude-sonnet-5"


class AnthropicProvider(LLMProvider):
    def __init__(self, model: str | None = None, client: Anthropic | None = None):
        self.model = model or os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL)
        self.client = client or Anthropic()

    def generar(self, system_prompt: str, mensaje_usuario: str) -> str:
        respuesta = self.client.messages.create(
            model=self.model,
            max_tokens=1024,
            system=system_prompt,
            messages=[{"role": "user", "content": mensaje_usuario}],
        )
        return "".join(bloque.text for bloque in respuesta.content if bloque.type == "text")
