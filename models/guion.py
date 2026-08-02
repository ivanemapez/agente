"""
Modelo Guion — salida estructurada del agente Guionista.

No es un bloque de texto: es un video corto descompuesto en escenas, con
suficiente información en cada una para que los agentes futuros del
pipeline (Storyboard, Narrador, Generador de Video) puedan trabajar sin
tener que volver a interpretar texto libre.
"""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator

from models.idea_contenido import Enfoque

# Tolerancia entre la duracion total declarada y la suma de las escenas.
# Los LLM no siempre suman perfecto; un margen chico evita rechazar guiones
# validos por redondeo, sin dejar pasar inconsistencias reales.
TOLERANCIA_DURACION_SEGUNDOS = 2.0


class TipoEscena(str, Enum):
    """Rol narrativo de la escena dentro del video. Un futuro agente de
    Storyboard va a usar esto para decidir el tipo de plano/composicion."""

    HOOK = "hook"
    DESARROLLO = "desarrollo"
    CIERRE = "cierre"


class Escena(BaseModel):
    numero: int = Field(ge=1)
    tipo: TipoEscena
    duracion_segundos: float = Field(gt=0)

    guion_narracion: str
    """Lo que dice la voz en off en esta escena — insumo directo para el
    futuro agente Narrador."""

    descripcion_visual: str
    """Qué se debe mostrar en pantalla durante esta escena (ej. "primer
    plano del producto sobre la mesada, packaging visible") — insumo
    directo para el futuro agente Storyboard."""

    texto_en_pantalla: Optional[str] = None
    """Texto/subtitulo destacado que aparece como overlay (distinto de la
    narracion completa: suele ser mas corto, tipo titular)."""

    notas_produccion: Optional[str] = None
    """Contexto libre para agentes o edición humana futura (ej. "usar
    música con energía creciente", "zoom lento hacia el precio")."""


class Guion(BaseModel):
    producto_id: str
    enfoque: Enfoque
    """Se repite acá (ya estaba en IdeaContenido) para que el Guion sea
    auto-contenido: cualquier agente futuro puede leer solo el Guion sin
    tener que ir a buscar la IdeaContenido que lo origino."""

    titulo_video: str
    escenas: list[Escena] = Field(min_length=1)
    duracion_total_segundos: float = Field(gt=0)
    cta_final: str
    hashtags: list[str] = Field(default_factory=list)

    version_contrato: str = "1.0"

    @model_validator(mode="after")
    def _validar_coherencia_duracion(self) -> "Guion":
        """Fail fast: si la suma de las escenas no coincide (con margen)
        con la duracion total declarada, el guion es inconsistente y no
        deberia pasar al resto del pipeline."""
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
    def _validar_numeros_de_escena(self) -> "Guion":
        """Fail fast: los numeros de escena deben ser secuenciales desde 1,
        sin huecos ni duplicados, para que el resto del pipeline pueda
        confiar en el orden sin tener que re-ordenar ni deduplicar."""
        numeros = [e.numero for e in self.escenas]
        esperado = list(range(1, len(self.escenas) + 1))
        if numeros != esperado:
            raise ValueError(
                f"Los numeros de escena deben ser secuenciales desde 1 sin "
                f"huecos ni duplicados. Recibido: {numeros}"
            )
        return self
