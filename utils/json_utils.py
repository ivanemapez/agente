from pathlib import Path
import json

OUTPUT_DIR = Path("output")


def guardar_json(producto_id: str, nombre_archivo: str, modelo):

    carpeta = OUTPUT_DIR / producto_id
    carpeta.mkdir(parents=True, exist_ok=True)

    ruta = carpeta / nombre_archivo

    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(
            modelo.model_dump(mode="json"),
            f,
            indent=4,
            ensure_ascii=False,
        )

    return ruta