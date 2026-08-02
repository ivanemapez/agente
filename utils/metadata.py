from datetime import datetime
import json
from pathlib import Path

OUTPUT_DIR = Path("output")


def guardar_metadata(
    producto_id: str,
    modelo: str,
    version_pipeline: str,
):

    carpeta = OUTPUT_DIR / producto_id
    carpeta.mkdir(parents=True, exist_ok=True)

    metadata = {
        "producto_id": producto_id,
        "modelo": modelo,
        "fecha": datetime.now().isoformat(),
        "version_pipeline": version_pipeline,
    }

    with open(carpeta / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=4, ensure_ascii=False)