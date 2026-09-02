from pathlib import Path

OUTPUT_DIR = Path("output")


def carpeta_producto(producto_id: str) -> Path:
    """Carpeta base output/<producto_id>/, donde ya viven idea.json,
    guion.json, storyboard.json, narracion.json, visual.json y los audios
    (escena_NN.mp3, flat) generados en sprints anteriores."""
    return OUTPUT_DIR / producto_id


def carpeta_imagenes(producto_id: str) -> Path:
    """Carpeta output/<producto_id>/imagenes/, donde ya viven las imagenes
    generadas por GeneradorVisual (Sprint 5.0)."""
    return carpeta_producto(producto_id) / "imagenes"


def carpeta_video(producto_id: str) -> Path:
    """Carpeta output/<producto_id>/video/, creandola si hace falta. Aca
    escribe FFmpeg los .mp4 por escena y el video_final.mp4."""
    carpeta = carpeta_producto(producto_id) / "video"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta
