"""
Modelo Visual — salida estructurada del agente GeneradorVisual.

Representa las imágenes generadas a partir del Storyboard: no son los
bytes de imagen en sí (eso se persiste aparte, ver utils/image_utils.py),
sino la metadata validada que el resto del pipeline (y un futuro generador
de video) necesita para trabajar con esas imágenes sin re-inspeccionarlas.

Cada VisualEscena conserva el `prompt_utilizado` REAL (no el prompt
original del Storyboard) — si el día de mañana un proveedor enriquece el
prompt internamente (ej. OpenAI Images reescribiéndolo), este campo va a
reflejar lo que efectivamente se usó. Esto permite: regenerar una imagen
puntual, comparar el mismo prompt entre proveedores, y reutilizar prompts
que funcionaron bien.
"""

from pydantic import BaseModel, Field, model_validator


class VisualEscena(BaseModel):
    numero: int = Field(ge=1)

    archivo_imagen: str
    """Nombre de archivo convencional de la imagen (ej. "escena_01.png" o
    "escena_01.jpg", según el formato real devuelto por el proveedor). No
    es una ruta absoluta ni está atada a output/ — el agente no conoce esa
    convención, la decide quien orquesta el pipeline (main.py)."""

    prompt_utilizado: str
    """El prompt REALMENTE enviado/usado por el proveedor para generar
    esta imagen — puede diferir del prompt_imagen original del Storyboard
    si el proveedor lo enriquece internamente."""

    ancho: int = Field(gt=0)
    alto: int = Field(gt=0)
    formato: str
    proveedor: str
    modelo: str
    tiempo_generacion: float = Field(ge=0)


class Visual(BaseModel):
    producto_id: str
    imagenes_por_escena: list[VisualEscena] = Field(min_length=1)
    duracion_total_segundos: float = Field(gt=0)
    """Duración total REAL del video (heredada de Narracion, no del
    Storyboard) — es el dato de referencia definitivo para el futuro
    generador de video."""

    version_contrato: str = "1.0"

    @model_validator(mode="after")
    def _validar_numeros_de_escena(self) -> "Visual":
        """Fail fast: numeros de escena secuenciales desde 1, sin huecos ni
        duplicados — misma validacion que Guion/Storyboard/Narracion."""
        numeros = [e.numero for e in self.imagenes_por_escena]
        esperado = list(range(1, len(self.imagenes_por_escena) + 1))
        if numeros != esperado:
            raise ValueError(
                f"Los numeros de escena deben ser secuenciales desde 1 sin "
                f"huecos ni duplicados. Recibido: {numeros}"
            )
        return self
