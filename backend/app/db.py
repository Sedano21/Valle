from collections.abc import Iterator
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import ajustes

LIMA = ZoneInfo("America/Lima")

engine = create_engine(ajustes().database_url, pool_pre_ping=True)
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
