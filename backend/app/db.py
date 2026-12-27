from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends
from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from .config import ajustes

LIMA = ZoneInfo("America/Lima")

engine = create_engine(ajustes().database_url, pool_pre_ping=True)
LOCAL = engine.dialect.name == "sqlite"  # versión de prueba: un solo archivo, sin servidor de base de datos
insert = sqlite.insert if LOCAL else postgresql.insert

if LOCAL:

    @event.listens_for(engine, "connect")
    def _preparar(conexion, _):
        conexion.isolation_level = None  # las transacciones las abre _abrir; así funcionan los puntos de retorno
        conexion.execute("PRAGMA foreign_keys = ON")
        conexion.execute("PRAGMA busy_timeout = 30000")
        # Funciones que PostgreSQL trae y SQLite no, o que en SQLite ignoran las tildes.
        conexion.create_function("lower", 1, lambda t: t if t is None else str(t).lower(), deterministic=True)
        conexion.create_function("upper", 1, lambda t: t if t is None else str(t).upper(), deterministic=True)
        conexion.create_function("lpad", 3, lambda t, n, c: str(t).rjust(n, c)[:n], deterministic=True)
        conexion.create_function("concat", -1, lambda *t: "".join(str(x) for x in t if x is not None), deterministic=True)

    @event.listens_for(engine, "begin")
    def _abrir(conexion):
        conexion.exec_driver_sql("BEGIN IMMEDIATE")  # una operación a la vez: reemplaza los bloqueos por fila


class Momento(TypeDecorator):
    """Fecha y hora con zona. SQLite no guarda la zona, así que allí se escribe y se lee en UTC."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, valor, dialecto):
        return valor.astimezone(UTC).replace(tzinfo=None) if valor and dialecto.name == "sqlite" else valor

    def process_result_value(self, valor, dialecto):
        return valor.replace(tzinfo=UTC) if valor and dialecto.name == "sqlite" else valor


Sesion = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def ahora() -> datetime:
    return datetime.now(LIMA)


def hoy() -> date:
    return ahora().date()


def dinero(valor) -> Decimal:
    return Decimal(valor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def num(valor) -> str:
    """Cantidad legible, sin ceros sobrantes: 800.000 → 800 y 12.500 → 12.5."""
    return f"{Decimal(str(valor)).normalize():,f}"


def get_db() -> Iterator[Session]:
    with Sesion() as db:
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise


# scope="function": la transacción se confirma antes de enviar la respuesta, así la pantalla nunca lee datos viejos.
Db = Annotated[Session, Depends(get_db, scope="function")]


def valor_json(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.astimezone(LIMA).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


def fila(obj, *omitir: str, **extra) -> dict:
    """Convierte una fila en dict listo para JSON, con campos adicionales calculados."""
    datos = {c.key: valor_json(getattr(obj, c.key)) for c in obj.__mapper__.column_attrs if c.key not in omitir}
    datos.update({k: valor_json(v) for k, v in extra.items()})
    return datos
