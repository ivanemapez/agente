import logging
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import ValidationError

from agents.director_creativo import (
    DirectorCreativoError,
    generar_idea_contenido,
)
from agents.guionista import (
    GuionistaError,
    generar_guion,
)
from agents.storyboard import (
    StoryboardError,
    generar_storyboard,
)
from models.producto import Producto
from utils import guardar_json
from utils.metadata import guardar_metadata

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger("main")

PRODUCTO_YAML_PATH = (
    Path(__file__).parent
    / "data"
    / "producto_ejemplo.yaml"
)


def cargar_producto(path: Path) -> Producto:
    if not path.exists():
        raise FileNotFoundError(
            f"No se encontró el archivo de producto: {path}"
        )

    with open(path, "r", encoding="utf-8") as f:
        datos = yaml.safe_load(f)

    return Producto.model_validate(datos)


def mostrar_idea_contenido(idea) -> None:
    print("\n" + "=" * 60)
    print("IDEA DE CONTENIDO")
    print("=" * 60)

    for campo, valor in idea.model_dump().items():
        print(f"{campo:.<28} {valor}")

    print("=" * 60)


def mostrar_guion(guion) -> None:
    print("\n" + "=" * 60)
    print("GUION GENERADO")
    print("=" * 60)

    print(f"Título: {guion.titulo_video}")
    print(f"Duración: {guion.duracion_total_segundos}s")
    print(f"CTA: {guion.cta_final}")
    print()

    for escena in guion.escenas:
        print(f"ESCENA {escena.numero} [{escena.tipo.value}]")
        print(f"Duración: {escena.duracion_segundos}s")
        print(f"Narración: {escena.guion_narracion}")
        print(f"Visual: {escena.descripcion_visual}")

        if escena.texto_en_pantalla:
            print(f"Texto en pantalla: {escena.texto_en_pantalla}")

        if escena.notas_produccion:
            print(f"Notas: {escena.notas_produccion}")

        print("-" * 40)

    print("Hashtags:")
    print(" ".join(guion.hashtags))
    print("=" * 60 + "\n")


def mostrar_storyboard(storyboard) -> None:
    """Resumen corto del storyboard: solo el tipo de plano por escena, sin
    imprimir los prompt_imagen completos (para no ensuciar la consola)."""
    print("\n" + "=" * 60)
    print("STORYBOARD")
    print("=" * 60)
    print(f"Escenas: {len(storyboard.escenas)}\n")

    for escena in storyboard.escenas:
        print(f"Plano {escena.numero}: {escena.tipo_plano.value.replace('_', ' ')}")

    print("=" * 60 + "\n")


def main() -> int:
    load_dotenv()

    try:
        producto = cargar_producto(PRODUCTO_YAML_PATH)
    except (FileNotFoundError, ValidationError) as exc:
        logger.error("No se pudo cargar el producto: %s", exc)
        return 1

    logger.info(
        "Producto cargado: %s ($%s %s)",
        producto.nombre,
        producto.precio,
        producto.moneda,
    )

    try:
        idea = generar_idea_contenido(producto)
    except DirectorCreativoError as exc:
        logger.error("El Director Creativo falló: %s", exc)
        return 1

    try:
        guion = generar_guion(
            producto=producto,
            idea=idea,
        )
    except GuionistaError as exc:
        logger.error("El Guionista falló: %s", exc)
        return 1

    try:
        storyboard = generar_storyboard(
            producto=producto,
            idea=idea,
            guion=guion,
        )
    except StoryboardError as exc:
        logger.error("El Storyboard falló: %s", exc)
        return 1

    mostrar_idea_contenido(idea)
    mostrar_guion(guion)
    mostrar_storyboard(storyboard)

    guardar_json(
        producto.id,
        "idea.json",
        idea,
    )

    guardar_json(
        producto.id,
        "guion.json",
        guion,
    )

    guardar_json(
        producto.id,
        "storyboard.json",
        storyboard,
    )

    guardar_metadata(
        producto.id,
        os.getenv("GEMINI_MODEL"),
        "3.0",
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
