"""
Modelo Storyboard — salida estructurada del agente Storyboard.

Convierte cada escena del Guion en instrucciones visuales detalladas,
listas para que un futuro generador de imágenes/video las consuma sin
ambigüedad. No genera imágenes ni video: solo el "plano" completo de cómo
debe verse cada escena.
"""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from models.guion import TipoEscena

# Misma tolerancia y misma logica de validacion que el modelo Guion, para
# que el Storyboard sea igual de estricto con la coherencia de duracion.
TOLERANCIA_DURACION_SEGUNDOS = 2.0
MIN_ESCENAS = 3
MAX_ESCENAS = 6


class TipoPlano(str, Enum):
    """Tipo de plano cinematográfico de la escena."""

    PRIMER_PLANO = "primer_plano"
    PLANO_MEDIO = "plano_medio"
    PLANO_GENERAL = "plano_general"
    PLANO_AMERICANO = "plano_americano"
    DETALLE = "detalle"
    PRODUCTO = "producto"


class MovimientoCamara(str, Enum):
    ESTATICO = "estatico"
    PANEO = "paneo"
    ZOOM_IN = "zoom_in"
    ZOOM_OUT = "zoom_out"
    TRAVELLING = "travelling"
    MANO_ALZADA = "mano_alzada"


class TipoIluminacion(str, Enum):
    NATURAL = "natural"
    CALIDA = "calida"
    FRIA = "fria"
    DRAMATICA = "dramatica"
    ESTUDIO = "estudio"
    CONTRALUZ = "contraluz"


class Transicion(str, Enum):
    CORTE = "corte"
    FUNDIDO = "fundido"
    BARRIDO = "barrido"
    ZOOM = "zoom"


class StoryboardEscena(BaseModel):
    numero: int = Field(ge=1)
    tipo: TipoEscena
    """Mismo rol narrativo que en el Guion (hook/desarrollo/cierre). No se
    reinventa acá: se copia directamente de la escena del Guion."""

    duracion_segundos: float = Field(gt=0)
    """Copiada directamente del Guion — el Storyboard nunca decide cuánto
    dura una escena, solo cómo se ve."""

    prompt_imagen: str
    """Prompt detallado en inglés (estándar en generadores de imagen) para
    un futuro modelo de generación de imágenes. Específico: sujeto,
    ambiente, iluminación, estilo, composición — nunca genérico."""

    descripcion_visual: str
    """Descripción de la escena en español, para lectura humana rápida."""

    tipo_plano: TipoPlano
    movimiento_camara: MovimientoCamara
    iluminacion: TipoIluminacion
    transicion: Transicion
    color_dominante: str

    texto_en_pantalla: Optional[str] = None
    """Copiado directamente del Guion — el Storyboard no modifica narración
    ni textos ya decididos."""

    notas_animacion: Optional[str] = None
    """Contexto libre para un futuro editor/agente (ej. "texto entra con
    fade desde abajo")."""


class Storyboard(BaseModel):
    producto_id: str
    titulo_video: str
    duracion_total_segundos: float = Field(gt=0)
    escenas: list[StoryboardEscena] = Field(min_length=MIN_ESCENAS, max_length=MAX_ESCENAS)

    version_contrato: str = "1.0"

    @model_validator(mode="after")
    def _validar_coherencia_duracion(self) -> "Storyboard":
        """Fail fast: misma validacion que Guion. Como las duraciones de
        cada escena se copian directamente del Guion (ya validado), esto
        funciona como red de seguridad, no como algo que dependa de que el
        LLM sepa sumar."""
        suma_escenas = sum(e.duracion_segundos for e in self.escenas)
        if abs(suma_escenas - self.duracion_total_segundos) > TOLERANCIA_DURACION_SEGUNDOS:
            raise ValueError(
                "duracion_total_segundos "
                f"({self.duracion_total_segundos}) no coincide con la suma "
                f"de las escenas ({suma_escenas}), diferencia mayor a "
                f"{TOLERANCIA_DURACION_SEGUNDOS}s"
            )
        return self

    @model_validator(mode="after")
    def _validar_numeros_de_escena(self) -> "Storyboard":
        """Fail fast: numeros de escena secuenciales desde 1, sin huecos ni
        duplicados — igual que en Guion."""
        numeros = [e.numero for e in self.escenas]
        esperado = list(range(1, len(self.escenas) + 1))
        if numeros != esperado:
            raise ValueError(
                f"Los numeros de escena deben ser secuenciales desde 1 sin "
                f"huecos ni duplicados. Recibido: {numeros}"
            )
        return self
