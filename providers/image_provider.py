"""
Interfaz ImageProvider.

Mismo principio que LLMProvider y TTSProvider: cualquier motor de
generación de imágenes (Pollinations hoy, OpenAI Images o Google Imagen
mañana) debe implementar este contrato. El agente GeneradorVisual solo
conoce esta interfaz — nunca un proveedor concreto. Cambiar de proveedor es
cambiar una línea de configuración, no tocar el agente.

Deliberadamente no escribe nada en disco: devuelve los bytes de la imagen
en memoria. La persistencia es responsabilidad de quien orquesta el
pipeline (main.py), igual que con TTSProvider.
"""

from abc import ABC, abstractmethod


class ImageProviderError(Exception):
    """Error genérico de un ImageProvider ante una falla no recuperable
    (ej. SmartImageProvider cuando TODOS los proveedores de su lista de
    prioridad fallaron). GeneradorVisual ya captura cualquier Exception
    genérica que lance un provider y la traduce a GeneradorVisualError, así
    que esta clase no requiere ningún cambio en el agente para funcionar."""


class ImageProvider(ABC):
    @abstractmethod
    def generar_imagen(self, prompt: str, ancho: int, alto: int) -> tuple[bytes, dict]:
        """Genera una imagen a partir de `prompt`, con las dimensiones
        indicadas.

        Devuelve una tupla (imagen_bytes, metadata), donde metadata es un
        dict con al menos: formato, proveedor, modelo, tiempo_generacion,
        y prompt_final (el prompt REALMENTE enviado/usado — puede diferir
        del recibido si el proveedor lo enriquece internamente; si no lo
        modifica, prompt_final es igual al prompt recibido). Quien llama
        es responsable de persistir imagen_bytes y de construir el modelo
        Visual a partir de metadata."""
        raise NotImplementedError
