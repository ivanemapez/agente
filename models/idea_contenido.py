"""
Modelo IdeaContenido — la salida estructurada del agente "Director Creativo".

No es texto libre: es la idea creativa validada que van a consumir todos los
agentes posteriores del pipeline (guionista, storyboard, etc.). Si esto no
valida contra Pydantic, el pipeline se detiene acá mismo (fail fast).
"""

from enum import Enum

from pydantic import BaseModel, Field


class Enfoque(str, Enum):
    """Catálogo cerrado de enfoques posibles. El agente elige entre estos,
    no inventa uno nuevo cada vez — así el guionista siempre sabe con qué
    vocabulario trabajar."""

    TOP_N = "top_n"
    REVIEW_DIRECTA = "review_directa"
    COMPARACION = "comparacion"
    SOLUCION_A_PROBLEMA = "solucion_a_problema"
    OFERTA_DESTACADA = "oferta_destacada"
    PRODUCTO_INFRAVALORADO = "producto_infravalorado"
    REGALO = "regalo"
    ERROR_COMUN = "error_comun"


class TipoHook(str, Enum):
    PREGUNTA_DIRECTA = "pregunta_directa"
    DATO_SORPRENDENTE = "dato_sorprendente"
    AFIRMACION_POLEMICA = "afirmacion_polemica"
    PROBLEMA_RELATABLE = "problema_relatable"
    COMPARACION_PRECIO = "comparacion_precio"


class IdeaContenido(BaseModel):
    producto_id: str
    enfoque_elegido: Enfoque
    objetivo_video: str
    emocion_principal: str
    publico_objetivo: str
    beneficio_principal: str
    problema_que_resuelve: str | None = None
    tipo_hook_recomendado: TipoHook
    cta_recomendado: str
    confianza: float = Field(ge=0.0, le=1.0)
    justificacion: str
    enfoques_descartados: list[str] = Field(default_factory=list)
