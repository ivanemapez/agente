"""
Modelo Producto — el "input universal" del proyecto.

Cualquier fuente (carga manual hoy, API de Mercado Libre / Amazon / AliExpress
mañana) debe poder producir un objeto Producto. El resto del pipeline nunca
sabe ni le importa de dónde vino: solo trabaja con este contrato.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class Producto(BaseModel):
    # --- Campos obligatorios: sin esto no hay contenido posible ---
    id: str
    fuente: str  # "manual" | "mercadolibre" | "amazon" | "aliexpress"
    nombre: str
    precio: float
    moneda: str
    imagenes: list[str]
    link_afiliado: str

    estado: str = "nuevo"  # "nuevo" | "usado" | "reacondicionado"
    idioma: str = "es-AR"
    activo: bool = True
    fecha_carga: datetime = Field(default_factory=datetime.now)

    # --- Campos opcionales: enriquecen el contenido cuando están disponibles ---
    marca: Optional[str] = None
    precio_original: Optional[float] = None
    categoria: Optional[str] = None
    caracteristicas_clave: list[str] = Field(default_factory=list)
    valoracion: Optional[float] = None
    cantidad_vendida: Optional[int] = None
    notas_creativas: Optional[str] = None
    url_producto: Optional[str] = None

    # --- Versionado del contrato, para poder evolucionar el esquema sin romper datos viejos ---
    version_contrato: str = "1.0"
