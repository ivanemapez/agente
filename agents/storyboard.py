"""
Storyboard — tercer agente del pipeline.

Convierte un Guion ya validado en instrucciones visuales detalladas por
escena (prompt_imagen, tipo de plano, movimiento de cámara, iluminación,
etc.), listas para un futuro generador de imágenes/video. No genera
imágenes, no genera video, no decide narración ni enfoque editorial — eso
ya está decidido por DirectorCreativo y Guionista.

Misma filosofía que los agentes anteriores:
- Solo conoce LLMProvider, nunca un proveedor concreto. Si no se inyecta
  uno, lo resuelve vía ProviderFactory.
- El LLM responde SIEMPRE JSON, nunca texto libre ni markdown.
- La respuesta se valida contra Storyboard antes de devolverse.
- Los campos que ya están decididos por el Guion (numero, tipo, duración,
  texto_en_pantalla, titulo_video, duracion_total) NUNCA se le piden al LLM
  para que los "copie" — se toman directamente del Guion. Así garantizamos
  en código (no solo en el prompt) que el Storyboard nunca invente ni
  modifique escenas, narración o duraciones: solo decide cómo se ven.
"""

import json
import logging

from pydantic import ValidationError

from models.producto import Producto
from models.idea_contenido import IdeaContenido
from models.guion import Guion
from models.storyboard import Storyboard
from providers.llm_provider import LLMProvider
from providers.provider_factory import ProviderFactory

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """Sos el responsable de Storyboard de un canal de YouTube \
Shorts que recomienda productos con enlace de afiliado. Recibís un Guion ya \
escrito y aprobado — tu trabajo es decidir CÓMO se ve cada escena, nunca \
qué se dice ni cuánto dura.

Reglas estrictas:
1. No inventes escenas nuevas. No elimines escenas. Respondé exactamente
   una entrada de storyboard por cada escena del guion, en el mismo orden,
   usando el mismo "numero" que tiene esa escena en el guion.
2. No modifiques la narración ni la duración de las escenas — eso ya está
   decidido, vos solo agregás la capa visual.
3. "prompt_imagen" tiene que ser un prompt detallado y específico en INGLÉS
   (es el estándar de los generadores de imagen), describiendo sujeto,
   ambiente, iluminación, estilo fotográfico y composición. Nunca genérico.
   Ejemplo del nivel de detalle esperado: "Modern kitchen, young man cooking
   with a black Philco 4L air fryer, warm lighting, realistic photography,
   shallow depth of field, cinematic composition".
4. "descripcion_visual" es la versión en español, breve, para lectura humana.
5. Elegí tipo_plano, movimiento_camara, iluminacion, transicion y
   color_dominante coherentes con el tono emocional de esa escena (un hook
   suele necesitar más impacto visual que una escena de desarrollo calma).
6. "notas_animacion" es opcional: completala solo si hay algo específico que
   un editor debería saber (ej. "el texto entra con fade desde abajo").

Catálogo cerrado de tipo_plano (usá SOLO estos valores): primer_plano, \
plano_medio, plano_general, plano_americano, detalle, producto.
Catálogo cerrado de movimiento_camara: estatico, paneo, zoom_in, zoom_out, \
travelling, mano_alzada.
Catálogo cerrado de iluminacion: natural, calida, fria, dramatica, estudio, \
contraluz.
Catálogo cerrado de transicion: corte, fundido, barrido, zoom.

Respondé ÚNICAMENTE con un objeto JSON válido, sin texto adicional, sin \
markdown, con esta forma exacta:
{
  "escenas": [
    {
      "numero": <int, igual al numero de esa escena en el guion>,
      "prompt_imagen": "...",
      "descripcion_visual": "...",
      "tipo_plano": "...",
      "movimiento_camara": "...",
      "iluminacion": "...",
      "transicion": "...",
      "color_dominante": "...",
      "notas_animacion": "..." o null
    }
  ]
}"""


class StoryboardError(Exception):
    """Error propio del agente: separa fallas de la IA (o de red) de fallas
    de validación del Storyboard."""


def _construir_prompt_usuario(producto: Producto, idea: IdeaContenido, guion: Guion) -> str:
    """Serializa Producto + IdeaContenido + Guion: el Storyboard necesita el
    contexto completo para elegir una puesta en escena coherente, aunque
    solo va a devolver la capa visual."""
    datos_producto = producto.model_dump(exclude_none=True, mode="json")
    datos_idea = idea.model_dump(exclude_none=True, mode="json")
    datos_guion = guion.model_dump(exclude_none=True, mode="json")
    return (
        "Generá el storyboard visual para este guion, respetando "
        "exactamente sus escenas (no inventes ni elimines ninguna).\n\n"
        f"PRODUCTO:\n{json.dumps(datos_producto, ensure_ascii=False, indent=2)}\n\n"
        f"IDEA_CONTENIDO:\n{json.dumps(datos_idea, ensure_ascii=False, indent=2)}\n\n"
        f"GUION:\n{json.dumps(datos_guion, ensure_ascii=False, indent=2)}"
    )


def _parsear_respuesta(texto: str) -> dict:
    """Extrae el JSON de la respuesta del modelo. Tolera que el modelo
    envuelva la respuesta en ```json ... ``` a pesar de la instrucción."""
    texto = texto.strip()
    if texto.startswith("```"):
        texto = texto.strip("`")
        if texto.startswith("json"):
            texto = texto[4:]
    try:
        return json.loads(texto)
    except json.JSONDecodeError as exc:
        raise StoryboardError(
            f"El modelo no devolvió JSON válido. Respuesta cruda:\n{texto}"
        ) from exc


def generar_storyboard(
    producto: Producto,
    idea: IdeaContenido,
    guion: Guion,
    provider: LLMProvider | None = None,
) -> Storyboard:
    """Punto de entrada del agente. Recibe el Producto, la IdeaContenido y
    el Guion ya validados, devuelve un Storyboard validado. Lanza
    StoryboardError si algo falla: llamada al proveedor de LLM, respuesta
    con una cantidad de escenas distinta a la del guion, o validación —
    nunca deja pasar un storyboard sin validar al resto del pipeline.

    Igual que en los agentes anteriores: si no se inyecta un provider, se
    resuelve vía ProviderFactory según LLM_PROVIDER. Este agente no conoce
    ninguna implementación concreta de LLMProvider."""

    provider = provider or ProviderFactory.create()

    logger.info("StoryBoard: generando storyboard...")

    try:
        texto_respuesta = provider.generar(
            system_prompt=SYSTEM_PROMPT,
            mensaje_usuario=_construir_prompt_usuario(producto, idea, guion),
        )
    except Exception as exc:  # cualquier error de red/API se traduce a un error propio
        logger.error("Fallo la llamada al proveedor de LLM: %s", exc)
        raise StoryboardError(f"Fallo la llamada al proveedor de LLM: {exc}") from exc

    datos_crudos = _parsear_respuesta(texto_respuesta)
    escenas_llm = datos_crudos.get("escenas")

    if not isinstance(escenas_llm, list):
        raise StoryboardError(
            "La respuesta del modelo no incluyó una lista 'escenas' válida."
        )

    if len(escenas_llm) != len(guion.escenas):
        raise StoryboardError(
            f"El storyboard devolvió {len(escenas_llm)} escenas pero el "
            f"guion tiene {len(guion.escenas)}. El Storyboard no puede "
            "inventar ni eliminar escenas."
        )

    # Emparejamos cada escena visual con su escena del guion por "numero"
    # (no por posicion en la lista), por si el LLM las devuelve desordenadas.
    escenas_llm_por_numero = {e.get("numero"): e for e in escenas_llm}

    escenas_combinadas = []
    for escena_guion in guion.escenas:
        escena_visual = escenas_llm_por_numero.get(escena_guion.numero)
        if escena_visual is None:
            raise StoryboardError(
                f"El storyboard no incluyó una entrada para la escena "
                f"numero={escena_guion.numero} del guion."
            )

        # Los campos ya decididos por el Guion NUNCA se toman de la
        # respuesta del LLM — se copian directamente. El LLM solo aporta
        # la capa visual (prompt_imagen, tipo_plano, etc.).
        escena_combinada = dict(escena_visual)
        escena_combinada["numero"] = escena_guion.numero
        escena_combinada["tipo"] = escena_guion.tipo.value
        escena_combinada["duracion_segundos"] = escena_guion.duracion_segundos
        escena_combinada["texto_en_pantalla"] = escena_guion.texto_en_pantalla
        escenas_combinadas.append(escena_combinada)

    datos_storyboard = {
        "producto_id": producto.id,
        "titulo_video": guion.titulo_video,
        "duracion_total_segundos": guion.duracion_total_segundos,
        "escenas": escenas_combinadas,
    }

    try:
        storyboard = Storyboard.model_validate(datos_storyboard)
    except ValidationError as exc:
        logger.error("La salida del modelo no paso la validacion de Storyboard: %s", exc)
        raise StoryboardError(
            f"Validacion fallida para producto '{producto.id}':\n{exc}"
        ) from exc

    logger.info(
        "StoryBoard: storyboard generado con %d escenas",
        len(storyboard.escenas),
    )
    return storyboard
