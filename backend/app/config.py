from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Ajustes(BaseSettings):
    """Ajustes del servidor. Se leen de variables de entorno con prefijo VG_ o de un archivo .env."""

    model_config = SettingsConfigDict(env_prefix="VG_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://valle:valle@localhost:5432/valle"
    archivos_dir: Path = Path("./datos/archivos")
    frontend_dir: Path = Path("../frontend/dist")
    cookie_segura: bool = True
    version: str = ""  # la versión rápida la usa para que el navegador se recargue al actualizar
    sesion_horas: int = 12
    max_archivo_mb: int = 15

    # Facturación electrónica: "simulado" no envía nada a SUNAT.
    sunat_proveedor: str = "simulado"
    nubefact_url: str = ""
    nubefact_token: str = ""

    # Correo y WhatsApp son opcionales: sin credenciales, los mensajes quedan en la bandeja de salida.
    smtp_host: str = ""
    smtp_puerto: int = 587
    smtp_usuario: str = ""
    smtp_clave: str = ""
    smtp_remitente: str = ""
    whatsapp_url: str = ""
    whatsapp_token: str = ""


@lru_cache
def ajustes() -> Ajustes:
    return Ajustes()
