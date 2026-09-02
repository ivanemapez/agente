from pathlib import Path

OUTPUT_DIR = Path("output")


def guardar_imagen(producto_id: str, nombre_archivo: str, contenido: bytes) -> Path:

    carpeta = OUTPUT_DIR / producto_id / "imagenes"
    carpeta.mkdir(parents=True, exist_ok=True)

    ruta = carpeta / nombre_archivo

    with open(ruta, "wb") as f:
        f.write(contenido)

    return ruta
