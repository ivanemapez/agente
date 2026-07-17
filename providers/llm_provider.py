"""
Interfaz LLMProvider.

Cualquier proveedor de modelo de lenguaje (Anthropic, Gemini, el que sea)
debe implementar este contrato. Los agentes (como el Director Creativo)
solo conocen esta interfaz — nunca importan un SDK de proveedor
directamente. Cambiar de proveedor es cambiar una linea de configuracion,
no tocar el nucleo del pipeline.
"""

from abc import ABC, abstractmethod


class LLMProvider(ABC):
    @abstractmethod
    def generar(self, system_prompt: str, mensaje_usuario: str) -> str:
        """Envia un system prompt + mensaje de usuario al modelo y devuelve
        la respuesta como texto crudo. Quien llama es responsable de
        parsear/validar ese texto (ej. como JSON) — el provider solo habla
        con la API del modelo."""
        raise NotImplementedError
