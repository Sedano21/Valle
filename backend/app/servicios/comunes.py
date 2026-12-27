import hashlib
import mimetypes
import secrets
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..config import ajustes
from ..modelos import Archivo, Auditoria, Configuracion, Correlativo, Mensaje, Notificacion, Usuario

CONFIG_BASE: dict[str, Any] = {
    "empresa": {
        "razon_social": "Agroindustrias Valle Grande S.A.C.",
        "ruc": "20000000001",
        "direccion": "Dirección fiscal por configurar",
        "ubigeo": "150101",
        "telefono": "",
        "licencia_sanitaria": "",
    },
    "series": {"FACTURA": "F001", "BOLETA": "B001", "NC_FACTURA": "FC01", "NC_BOLETA": "BC01", "ND_FACTURA": "FD01", "ND_BOLETA": "BD01", "GUIA": "T001"},
    "igv_pct": 18,
    "limites_muestreo": {"humedad": 14, "danado": 2, "impurezas": 0.5, "infestado": 0},
    "ventilacion_horas": 6,
    "horario_planta": {"inicio": "07:00", "fin": "17:30", "fin_sabado": "13:00"},
    "capacidad_horas": {"SELECCION": 64, "HARINAS": 24, "HOJUELAS": 8, "ENVASADO": 16},
    "costeo": {"kwh": 0.95, "balon_gas": 48, "hora_hombre": 6.5, "costo_fijo_kg": 0.6},
    "finanzas": {"gastos_fijos_mes": 0, "meta_ventas_mes": 0},
    "dias_sin_rotacion": 30,
    "dias_alerta_mp": 7,
}


def config(db: Session, clave: str) -> Any:
    guardado = db.get(Configuracion, clave)
    base = CONFIG_BASE[clave]
    if not guardado:
        return base
    return {**base, **guardado.valor} if isinstance(base, dict) else guardado.valor


def guardar_config(db: Session, clave: str, valor: Any) -> None:
    if clave not in CONFIG_BASE:
        raise HTTPException(404, "Ajuste desconocido")
    if isinstance(valor, dict) != isinstance(CONFIG_BASE[clave], dict):
        raise HTTPException(422, "Formato de ajuste no válido")
    if isinstance(valor, dict) and set(valor) - set(CONFIG_BASE[clave]):
        raise HTTPException(422, "El ajuste tiene campos desconocidos")
    db.merge(Configuracion(clave=clave, valor=valor))


def siguiente(db: Session, clave: str) -> int:
    """Correlativo sin saltos: la fila queda bloqueada hasta que termina la transacción."""
    q = insert(Correlativo).values(clave=clave, ultimo=1)
    q = q.on_conflict_do_update(index_elements=["clave"], set_={"ultimo": Correlativo.ultimo + 1}).returning(Correlativo.ultimo)
    return db.scalar(q)


def codigo(db: Session, prefijo: str, ancho: int = 4) -> str:
    return f"{prefijo}-{siguiente(db, prefijo):0{ancho}d}"


def buscar(db: Session, modelo, id_: int, nombre: str = "El registro"):
    obj = db.get(modelo, id_)
    if not obj:
        raise HTTPException(404, f"{nombre} no existe")
    return obj


def bloquear(db: Session, modelo, id_: int, nombre: str = "El registro"):
    """Lee la fila con bloqueo para que dos personas no la cambien a la vez."""
    obj = db.scalar(select(modelo).where(modelo.id == id_).with_for_update().execution_options(populate_existing=True))
    if not obj:
        raise HTTPException(404, f"{nombre} no existe")
    return obj


def regla(cumple: Any, mensaje: str) -> None:
    if not cumple:
        raise HTTPException(409, mensaje)


def auditar(db: Session, usuario_id: int | None, accion: str, entidad: str, referencia: str | None = None, **detalle) -> None:
    db.add(Auditoria(usuario_id=usuario_id, accion=accion, entidad=entidad, referencia=referencia, detalle=detalle or None))


def avisar(db: Session, roles: str | list[str], titulo: str, detalle: str, ruta: str, nivel: str = "info", excepto: int | None = None) -> None:
    """Aviso en pantalla a cada usuario del rol y, si eligió correo o WhatsApp, también a la bandeja de salida."""
    roles = [roles] if isinstance(roles, str) else roles
    for u in db.scalars(select(Usuario).where(Usuario.rol.in_(roles), Usuario.activo)):
        if u.id == excepto:
            continue
        db.add(Notificacion(usuario_id=u.id, titulo=titulo, detalle=detalle, ruta=ruta, nivel=nivel))
        destino = {"CORREO": u.correo, "WHATSAPP": u.telefono}.get(u.canal_avisos)
        if destino:
            db.add(Mensaje(canal=u.canal_avisos, destino=destino, asunto=titulo, cuerpo=f"{titulo}\n{detalle}"))


# ---------- archivos ----------
TIPOS_ARCHIVO = {
    ".pdf": (b"%PDF",),
    ".png": (b"\x89PNG",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".xml": (b"<", b"\xef\xbb\xbf<"),
    ".xlsx": (b"PK\x03\x04",),
    ".csv": (),
    ".txt": (),
}


def leer_subida(archivo: UploadFile, extensiones: set[str] | None = None) -> bytes:
    limite = ajustes().max_archivo_mb * 1024 * 1024
    datos = archivo.file.read(limite + 1)
    if len(datos) > limite:
        raise HTTPException(413, f"El archivo supera {ajustes().max_archivo_mb} MB")
    ext = Path(archivo.filename or "").suffix.lower()
    if ext not in TIPOS_ARCHIVO or (extensiones and ext not in extensiones):
        raise HTTPException(415, "Tipo de archivo no admitido")
    firmas = TIPOS_ARCHIVO[ext]
    if not datos or (firmas and not datos.startswith(firmas)):
        raise HTTPException(415, "El contenido no corresponde al tipo de archivo")
    return datos


def guardar_archivo(db: Session, datos: bytes, nombre: str, entidad: str, entidad_id: int, tipo: str, usuario_id: int | None) -> Archivo:
    """Cada archivo recibe un nombre propio en disco, así una subida nunca sobrescribe otra."""
    nombre = Path(nombre).name[:200]
    ruta = f"{secrets.token_hex(16)}{Path(nombre).suffix.lower()}"
    carpeta = ajustes().archivos_dir
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / ruta).write_bytes(datos)
    a = Archivo(
        entidad=entidad,
        entidad_id=entidad_id,
        tipo=tipo,
        nombre=nombre,
        ruta=ruta,
        usuario_id=usuario_id,
        mime=mimetypes.guess_type(nombre)[0] or "application/octet-stream",
        sha256=hashlib.sha256(datos).hexdigest(),
    )
    db.add(a)
    db.flush()
    return a


def ruta_archivo(a: Archivo) -> Path:
    return ajustes().archivos_dir / a.ruta


def archivos_de(db: Session, entidad: str, entidad_id: int, tipo: str | None = None) -> list[Archivo]:
    q = select(Archivo).where(Archivo.entidad == entidad, Archivo.entidad_id == entidad_id).order_by(Archivo.id.desc())
    if tipo:
        q = q.where(Archivo.tipo == tipo)
    return list(db.scalars(q))


def entregar_archivo(a: Archivo) -> FileResponse:
    return FileResponse(ruta_archivo(a), media_type=a.mime, filename=a.nombre)


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def descarga(datos: bytes, nombre: str, mime: str = "application/pdf") -> Response:
    modo = "inline" if mime == "application/pdf" else "attachment"
    return Response(datos, media_type=mime, headers={"Content-Disposition": f'{modo}; filename="{nombre}"'})
