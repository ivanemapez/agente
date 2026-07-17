"""
Punto de entrada del Sprint 1 (Tareas 1 y 2).

Flujo: carga un Producto desde YAML -> lo pasa al Director Creativo ->
muestra la IdeaContenido validada en consola.

Todavia NO genera guion, NO genera video, NO integra con YouTube.
"""

import logging
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import ValidationError

from agents.director_creativo import generar_idea_contenido, DirectorCreativoError
from models.producto import Producto

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("main")

PRODUCTO_YAML_PATH = Path(__file__).parent / "data" / "producto_ejemplo.yaml"


def cargar_producto(path: Path) -> Producto:
    """Carga y valida un Producto desde un archivo YAML. Falla rapido y
    claro si el archivo no existe o no cumple el contrato."""
    if not path.exists():
        raise FileNotFoundError(f"No se encontro el archivo de producto: {path}")

    with open(path, "r", encoding="utf-8") as f:
        datos = yaml.safe_load(f)

    try:
        return Producto.model_validate(datos)
    except ValidationError as exc:
        raise ValidationError(f"El producto en '{path}' no cumple el contrato Producto:\n{exc}")


def mostrar_idea_contenido(idea) -> None:
    """Imprime la IdeaContenido de forma legible en consola."""
    print("\n" + "=" * 60)
    print("IDEA DE CONTENIDO GENERADA")
    print("=" * 60)
    for campo, valor in idea.model_dump().items():
        print(f"{campo:.<28} {valor}")
    print("=" * 60 + "\n")


def main() -> int:
    load_dotenv()

    try:
        producto = cargar_producto(PRODUCTO_YAML_PATH)
    except (FileNotFoundError, ValidationError) as exc:
        logger.error("No se pudo cargar el producto: %s", exc)
        return 1

    logger.info("Producto cargado: %s ($%s %s)", producto.nombre, producto.precio, producto.moneda)

    try:
        idea = generar_idea_contenido(producto)
    except DirectorCreativoError as exc:
        logger.error("El Director Creativo fallo: %s", exc)
        return 1

    mostrar_idea_contenido(idea)
    return 0


if __name__ == "__main__":
    sys.exit(main())
