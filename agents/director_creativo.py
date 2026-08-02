"""
Director Creativo — el primer agente inteligente del sistema.

Su trabajo NO es escribir contenido. Su trabajo es tomar una decisión
editorial: a partir de un Producto, analiza qué enfoque de video tiene más
sentido, y entrega esa decisión como una IdeaContenido validada.

Filosofía (deliberada, para el MVP):
- Sin scoring por fórmula fija, sin árboles de decisión.
- El razonamiento lo hace el modelo, guiado por criterios editoriales
  explicados en el prompt — no por reglas rígidas en código.
- La salida SIEMPRE se valida con Pydantic antes de devolverse. Si no valida,
  fallamos rápido con un error claro en vez de dejar pasar texto libre al
  resto del pipeline.
- El agente no conoce QUÉ proveedor de LLM se usa. Ni siquiera conoce que
  existen Gemini o Anthropic: solo conoce la interfaz LLMProvider, y delega
  en ProviderFactory la decisión de qué implementación concreta construir.
"""

import json
import logging

from pydantic import ValidationError

from models.producto import Producto
from models.idea_contenido import IdeaContenido, Enfoque, TipoHook
from providers.llm_provider import LLMProvider
from providers.provider_factory import ProviderFactory

logger = logging.getLogger(__name__)

CATALOGO_ENFOQUES = ", ".join(e.value for e in Enfoque)
CATALOGO_HOOKS = ", ".join(h.value for h in TipoHook)

SYSTEM_PROMPT = f"""Sos el Director Creativo de un canal de YouTube Shorts que \
recomienda productos con enlace de afiliado. Tu trabajo es tomar una decisión \
editorial sobre CÓMO enfocar el video de un producto dado, no escribir el guion.

Catálogo cerrado de enfoques posibles (elegí SOLO uno de esta lista): \
{CATALOGO_ENFOQUES}

Catálogo cerrado de tipos de hook (elegí SOLO uno de esta lista): \
{CATALOGO_HOOKS}

Razoná como lo haría un editor humano experimentado:
1. Analizá las señales del producto (precio vs precio original, valoración,
   cantidad vendida, características clave, notas creativas, estado, categoría).
2. Considerá qué enfoques tienen sentido y cuáles no, y por qué.
3. Elegí el enfoque más fuerte para ESTE producto puntual — no el más genérico.
4. La confianza debe reflejar qué tan claro fue ganar sobre las alternativas:
   si dos enfoques quedan parejos, la confianza tiene que ser más baja.
5. No fuerces un enfoque optimista si las señales del producto son débiles;
   "error_comun" es un buen comodín cuando no hay señales fuertes en otra dirección.

IMPORTANTE:
El campo "confianza" debe ser SIEMPRE un número decimal entre 0.0 y 1.0.

Ejemplos válidos:
0.55
0.70
0.85
0.95
1.0

Ejemplos inválidos:
5
7
9
70
95
100

Nunca uses porcentajes ni números enteros del 1 al 10.

Respondé ÚNICAMENTE con un objeto JSON válido, sin texto adicional, sin \
markdown, con exactamente estas claves:
producto_id, enfoque_elegido, objetivo_video, emocion_principal, \
publico_objetivo, beneficio_principal, problema_que_resuelve, \
tipo_hook_recomendado, cta_recomendado, confianza, justificacion, \
enfoques_descartados (lista de strings)."""


class DirectorCreativoError(Exception):
    """Error propio del agente: separa fallas de la IA de fallas de validación,
    para que el pipeline pueda decidir cómo reaccionar a cada una."""


def _construir_prompt_usuario(producto: Producto) -> str:
    """Serializa el Producto a un formato legible para el modelo.
    Solo incluye campos con datos reales, para no ensuciar el contexto
    con nulls que no aportan nada a la decisión."""
    datos = producto.model_dump(exclude_none=True, mode="json")
    return (
        "Analizá este producto y devolvé la IdeaContenido en el formato "
        f"indicado:\n\n{json.dumps(datos, ensure_ascii=False, indent=2)}"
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
        raise DirectorCreativoError(
            f"El modelo no devolvió JSON válido. Respuesta cruda:\n{texto}"
        ) from exc


def generar_idea_contenido(producto: Producto, provider: LLMProvider | None = None) -> IdeaContenido:
    """Punto de entrada del agente. Recibe un Producto, devuelve una
    IdeaContenido validada. Lanza DirectorCreativoError si algo falla
    (llamada al proveedor de LLM o validación) — nunca deja pasar datos
    sin validar.

    El agente no conoce qué proveedor de LLM se usa en concreto — solo
    conoce la interfaz LLMProvider. Si no se pasa uno explícitamente, se
    construye a través de ProviderFactory, que decide la implementación
    concreta según la variable de entorno LLM_PROVIDER. Cambiar de proveedor
    (Gemini, Anthropic, o uno nuevo el día de mañana) nunca requiere tocar
    esta función."""

    provider = provider or ProviderFactory.create()

    logger.info("Director Creativo: analizando producto '%s' (id=%s)", producto.nombre, producto.id)

    try:
        texto_respuesta = provider.generar(
            system_prompt=SYSTEM_PROMPT,
            mensaje_usuario=_construir_prompt_usuario(producto),
        )
    except Exception as exc:  # cualquier error de red/API se traduce a un error propio
        logger.error("Fallo la llamada al proveedor de LLM: %s", exc)
        raise DirectorCreativoError(f"Fallo la llamada al proveedor de LLM: {exc}") from exc

    datos_crudos = _parsear_respuesta(texto_respuesta)

    # Aseguramos que el producto_id sea el correcto, sin depender de que el
    # modelo lo copie bien.
    datos_crudos["producto_id"] = producto.id

    # Normalización defensiva de la confianza.
    # Algunos modelos devuelven 9 en vez de 0.9 o 95 en vez de 0.95.
    if "confianza" in datos_crudos:
        try:
            confianza = float(datos_crudos["confianza"])

            if confianza > 1:
                if confianza <= 10:
                    confianza /= 10
                elif confianza <= 100:
                    confianza /= 100

            datos_crudos["confianza"] = confianza

        except (TypeError, ValueError):
            pass

    try:
        idea = IdeaContenido.model_validate(datos_crudos)
    except ValidationError as exc:
        logger.error("La salida del modelo no paso la validacion de IdeaContenido: %s", exc)
        raise DirectorCreativoError(
            f"Validacion fallida para producto '{producto.id}':\n{exc}"
        ) from exc

    logger.info(
        "Director Creativo: enfoque elegido '%s' (confianza=%.2f)",
        idea.enfoque_elegido.value,
        idea.confianza,
    )
    return idea
