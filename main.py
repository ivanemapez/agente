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
from agents.narrador import (
    NarradorError,
    generar_narracion,
)
from agents.generador_visual import (
    GeneradorVisualError,
    generar_visual,
)
from agents.generador_video import (
    VideoGeneratorError,
    generar_video,
)
from models.producto import Producto
from utils import guardar_json, guardar_audio, guardar_imagen
from utils.metadata import guardar_metadata
from utils.video_utils import carpeta_producto, carpeta_imagenes, carpeta_video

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


def mostrar_narracion(narracion) -> None:
    print("\n" + "=" * 60)
    print("NARRACION")
    print("=" * 60)
    print(f"Voz: {narracion.voz} ({narracion.idioma})")
    print(f"Duración total: {narracion.duracion_total_segundos}s\n")

    for escena in narracion.escenas:
        print(
            f"Escena {escena.numero}: {escena.archivo_audio} "
            f"({escena.duracion_real_segundos}s)"
        )

    print("=" * 60 + "\n")


def mostrar_visual(visual) -> None:
    """Resumen corto: archivo y tiempo de generación por escena, sin
    imprimir los prompts completos (mismo criterio que mostrar_storyboard)."""
    print("\n" + "=" * 60)
    print("VISUAL")
    print("=" * 60)
    print(f"Imágenes: {len(visual.imagenes_por_escena)}\n")

    for escena in visual.imagenes_por_escena:
        print(
            f"Escena {escena.numero}: {escena.archivo_imagen} "
            f"({escena.tiempo_generacion}s, {escena.proveedor}/{escena.modelo})"
        )

    print("=" * 60 + "\n")


def mostrar_video(video) -> None:
    print("\n" + "=" * 60)
    print("VIDEO")
    print("=" * 60)
    print(f"Archivo final: {video.archivo_video_final}")
    print(f"Duración total: {video.duracion_total_segundos}s\n")

    for escena in video.videos_por_escena:
        print(f"Escena {escena.numero}: {escena.archivo_video} ({escena.duracion_segundos}s)")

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

    try:
        narracion, audios_por_escena = generar_narracion(
            producto=producto,
            guion=guion,
        )
    except NarradorError as exc:
        logger.error("El Narrador falló: %s", exc)
        return 1

    try:
        visual, imagenes_por_escena = generar_visual(
            storyboard=storyboard,
            narracion=narracion,
        )
    except GeneradorVisualError as exc:
        logger.error("El GeneradorVisual falló: %s", exc)
        return 1

    mostrar_idea_contenido(idea)
    mostrar_guion(guion)
    mostrar_storyboard(storyboard)
    mostrar_narracion(narracion)
    mostrar_visual(visual)

    # A partir de aca persistimos ANTES de seguir, no al final de todo: el
    # Sprint 6.0 (GeneradorVideo) necesita las imagenes y los audios como
    # archivos reales en disco -- FFmpeg no puede trabajar con bytes en
    # memoria para el metodo de concatenacion sin recompresion que pide la
    # spec. Esto significa que si GeneradorVideo falla mas abajo, estos
    # artefactos (JSON, imagenes, audio) igual van a quedar guardados; la
    # atomicidad que se mantiene intacta es la del PASO de video en si
    # mismo (ver agents/generador_video.py): ningun .mp4 parcial.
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

    guardar_json(
        producto.id,
        "narracion.json",
        narracion,
    )

    for nombre_archivo, audio_bytes in audios_por_escena.items():
        guardar_audio(
            producto.id,
            nombre_archivo,
            audio_bytes,
        )

    guardar_json(
        producto.id,
        "visual.json",
        visual,
    )

    for nombre_archivo, imagen_bytes in imagenes_por_escena.items():
        guardar_imagen(
            producto.id,
            nombre_archivo,
            imagen_bytes,
        )

    try:
        video = generar_video(
            visual=visual,
            narracion=narracion,
            carpeta_imagenes=carpeta_imagenes(producto.id),
            carpeta_audio=carpeta_producto(producto.id),
            carpeta_video=carpeta_video(producto.id),
        )
    except VideoGeneratorError as exc:
        logger.error("El GeneradorVideo falló: %s", exc)
        return 1

    mostrar_video(video)

    guardar_json(
        producto.id,
        "video.json",
        video,
    )

    guardar_metadata(
        producto.id,
        os.getenv("GEMINI_MODEL"),
        "6.0",
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())
