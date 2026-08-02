"""
Guionista — segundo agente del pipeline.

Su trabajo es transformar una decisión editorial (IdeaContenido) en un
Guion concreto y estructurado por escenas, listo para que futuros agentes
(Storyboard, Narrador, Generador de Video) lo consuman sin ambigüedad.

Misma filosofía que DirectorCreativo:
- El agente nunca conoce el proveedor de LLM concreto, solo LLMProvider.
  Si no se le inyecta uno, lo resuelve via ProviderFactory (que a su vez
  lee LLM_PROVIDER del entorno) — el Guionista no sabe que existen Gemini
  o Anthropic.
- El LLM responde SIEMPRE en JSON, nunca texto libre ni markdown.
- La respuesta se valida de inmediato contra el modelo Guion. Si no valida
  (incluida la coherencia de duracion/numeracion de escenas que exige el
  propio modelo), se corta con GuionistaError — nunca sigue de largo con
  datos sin validar.
"""

import json
import logging

from pydantic import ValidationError

from models.producto import Producto
from models.idea_contenido import IdeaContenido
from models.guion import Guion, TipoEscena
from providers.llm_provider import LLMProvider
from providers.provider_factory import ProviderFactory

logger = logging.getLogger(__name__)

CATALOGO_TIPOS_ESCENA = ", ".join(t.value for t in TipoEscena)

SYSTEM_PROMPT = f"""Sos el Guionista de un canal de YouTube Shorts que \
recomienda productos con enlace de afiliado. Recibís una decisión editorial \
ya tomada (IdeaContenido) y tu trabajo es escribir el guion concreto del \
video, escena por escena — no elegís el enfoque, eso ya está decidido.

Reglas de escritura:
1. Respetá estrictamente el enfoque editorial recibido (enfoque_elegido,
   objetivo_video, emocion_principal, publico_objetivo, beneficio_principal,
   problema_que_resuelve). El guion tiene que sonar coherente con esa
   decisión, no genérico.
2. La primera escena debe ser de tipo "hook" y debe implementar el
   tipo_hook_recomendado (ej. si es "pregunta_directa", la narracion de esa
   escena tiene que abrir con una pregunta directa real, no describirla).
3. La última escena debe ser de tipo "cierre" e incorporar el
   cta_recomendado de forma natural, no como un aviso pegado al final.
4. Entre 3 y 6 escenas en total. Duración total entre 20 y 40 segundos,
   apta para YouTube Shorts.
5. duracion_total_segundos debe ser la suma real de las duraciones de las
   escenas (con máximo 1-2 segundos de margen por redondeo).
6. Los campos "numero" de cada escena deben ser 1, 2, 3... en orden, sin
   saltos ni repeticiones.
7. "descripcion_visual" debe describir qué se ve en pantalla (para un
   futuro storyboard), no repetir la narración.
8. "guion_narracion" es lo que se dice en voz en off — natural, hablado,
   nunca un listado de características ni texto de ficha técnica.
9. No inventes datos del producto que no te dieron (precio, características,
   etc.) — usá solo lo que está en el Producto recibido.
10. "hashtags" debe ser una lista de entre 3 y 6 strings.
    Cada hashtag debe comenzar obligatoriamente con "#" y no
    contener espacios.

    Ejemplo:
    [
      "#freidoradeaire",
      "#philco",
      "#cocinafacil",
      "#recetasfaciles"
    ]

Catálogo cerrado de tipos de escena (usá SOLO estos valores): \
{CATALOGO_TIPOS_ESCENA}

Respondé ÚNICAMENTE con un objeto JSON válido, sin texto adicional, sin \
markdown, con exactamente estas claves:
producto_id, enfoque, titulo_video, duracion_total_segundos, cta_final, \
hashtags (lista de strings), escenas (lista de objetos con: numero, tipo, \
duracion_segundos, guion_narracion, descripcion_visual, texto_en_pantalla, \
notas_produccion)."""


class GuionistaError(Exception):
    """Error propio del agente: separa fallas de la IA (o de red) de fallas
    de validación del Guion, para que el pipeline pueda reaccionar distinto
    a cada una si hace falta."""


def _construir_prompt_usuario(producto: Producto, idea: IdeaContenido) -> str:
    """Serializa el Producto y la IdeaContenido juntos: el Guionista
    necesita ambos, el producto para los datos concretos y la idea para el
    enfoque editorial que tiene que respetar."""
    datos_producto = producto.model_dump(exclude_none=True, mode="json")
    datos_idea = idea.model_dump(exclude_none=True, mode="json")
    return (
        "Escribí el guion para este producto, respetando estrictamente la "
        "idea de contenido ya decidida.\n\n"
        f"PRODUCTO:\n{json.dumps(datos_producto, ensure_ascii=False, indent=2)}\n\n"
        f"IDEA_CONTENIDO:\n{json.dumps(datos_idea, ensure_ascii=False, indent=2)}"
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
        raise GuionistaError(
            f"El modelo no devolvió JSON válido. Respuesta cruda:\n{texto}"
        ) from exc


def generar_guion(
    producto: Producto,
    idea: IdeaContenido,
    provider: LLMProvider | None = None,
) -> Guion:
    """Punto de entrada del agente. Recibe el Producto y la IdeaContenido ya
    decidida por el Director Creativo, devuelve un Guion validado. Lanza
    GuionistaError si algo falla (llamada al proveedor de LLM o validación)
    — nunca deja pasar un guion sin validar al resto del pipeline.

    Igual que en DirectorCreativo: si no se inyecta un provider, se resuelve
    via ProviderFactory según LLM_PROVIDER. Este agente no conoce ninguna
    implementación concreta de LLMProvider."""

    provider = provider or ProviderFactory.create()

    logger.info(
        "Guionista: escribiendo guion para producto '%s' (enfoque=%s)",
        producto.nombre,
        idea.enfoque_elegido.value,
    )

    try:
        texto_respuesta = provider.generar(
            system_prompt=SYSTEM_PROMPT,
            mensaje_usuario=_construir_prompt_usuario(producto, idea),
        )
    except Exception as exc:  # cualquier error de red/API se traduce a un error propio
        logger.error("Fallo la llamada al proveedor de LLM: %s", exc)
        raise GuionistaError(f"Fallo la llamada al proveedor de LLM: {exc}") from exc

    datos_crudos = _parsear_respuesta(texto_respuesta)

    # Igual que en DirectorCreativo: no confiamos en que el modelo copie
    # bien estos campos, los pisamos con los valores reales que ya tenemos.
    datos_crudos["producto_id"] = producto.id
    datos_crudos["enfoque"] = idea.enfoque_elegido.value

    try:
        guion = Guion.model_validate(datos_crudos)
    except ValidationError as exc:
        logger.error("La salida del modelo no paso la validacion de Guion: %s", exc)
        raise GuionistaError(
            f"Validacion fallida para producto '{producto.id}':\n{exc}"
        ) from exc

    logger.info(
        "Guionista: guion generado con %d escenas (%.1fs totales)",
        len(guion.escenas),
        guion.duracion_total_segundos,
    )
    return guion
