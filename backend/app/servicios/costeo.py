"""Costeo por kilo: materia prima de la última compra, rendimiento real de los balances y kg/h de los registros."""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import hoy
from ..modelos import OrdenProduccion, Producto, RecetaCosto, Rendimiento, SalidaProduccion
from .comunes import config

APROVECHABLE = ("PRODUCTO", "EXTRA", "GRANDE")


def rendimiento_real(db: Session, producto_id: int) -> Decimal | None:
    """Promedio ponderado de kg aprovechables sobre kg ingresados en las OP cerradas de los últimos 180 días."""
    ops = (
        select(OrdenProduccion.id, OrdenProduccion.kg_ingreso)
        .where(
            OrdenProduccion.producto_id == producto_id,
            OrdenProduccion.estado == "TERMINADA",
            OrdenProduccion.kg_ingreso > 0,
            OrdenProduccion.fecha >= hoy() - timedelta(days=180),
        )
        .subquery()
    )
    ingreso = db.scalar(select(func.sum(ops.c.kg_ingreso)))
    if not ingreso:
        return None
    salida = db.scalar(select(func.sum(SalidaProduccion.kg)).where(SalidaProduccion.op_id.in_(select(ops.c.id)), SalidaProduccion.tipo.in_(APROVECHABLE)))
    return Decimal(salida or 0) / ingreso * 100


def kg_hora_real(db: Session, producto_id: int) -> Decimal | None:
    kg, horas = db.execute(
        select(func.sum(Rendimiento.kg), func.sum(Rendimiento.horas)).where(
            Rendimiento.producto_id == producto_id, Rendimiento.fecha >= hoy() - timedelta(days=90)
        )
    ).one()
    return Decimal(kg) / Decimal(horas) if horas else None


def costo(db: Session, producto: Producto) -> dict:
    """Devuelve el desglose por kg y el costo por unidad. `completo` indica si faltan datos para confiar en el número."""
    receta = db.scalar(select(RecetaCosto).where(RecetaCosto.producto_id == producto.id))
    kg = producto.kg_por_unidad or Decimal(1)
    if not receta:
        base = (producto.ultimo_costo or Decimal(0)) / kg
        return {
            "producto_id": producto.id,
            "desglose": {"compra": float(base)},
            "costo_kg": float(base),
            "costo_unidad": float(base * kg),
            "completo": producto.ultimo_costo is not None,
            "faltan": [] if producto.ultimo_costo is not None else ["receta de costeo"],
            "rendimiento_pct": None,
            "rendimiento_real": False,
            "kg_hora": None,
            "kg_hora_real": False,
        }
    c = config(db, "costeo")
    faltan = [m.producto.nombre for m in receta.mezcla if m.producto.ultimo_costo is None]
    if not receta.mezcla:
        faltan.append("materia prima de la receta")
    mp = sum((m.pct / 100 * (m.producto.ultimo_costo or 0) / (m.producto.kg_por_unidad or 1) for m in receta.mezcla), Decimal(0))
    rend, kgh = rendimiento_real(db, producto.id), kg_hora_real(db, producto.id)
    rendimiento, kg_hora = rend or receta.rendimiento_pct, kgh or receta.kg_hora
    envase = Decimal(0)
    if receta.envase:
        if receta.envase.ultimo_costo is None:
            faltan.append(receta.envase.nombre)
        envase = (receta.envase.ultimo_costo or Decimal(0)) / kg
    desglose = {
        "materia_prima": mp / (rendimiento / 100),
        "envase": envase,
        "mano_obra": Decimal(str(c["hora_hombre"])) / kg_hora,
        "energia": Decimal(str(c["kwh"])) * receta.kwh_kg,
        "gas": Decimal(str(c["balon_gas"])) * receta.gas_balon_kg,
        "recuperable": -receta.recuperable_kg,
    }
    total = sum(desglose.values())
    return {
        "producto_id": producto.id,
        "desglose": {k: round(float(v), 4) for k, v in desglose.items()},
        "costo_kg": round(float(total), 4),
        "costo_unidad": round(float(total * kg), 4),
        "completo": not faltan,
        "faltan": faltan,
        "rendimiento_pct": round(float(rendimiento), 1),
        "rendimiento_real": rend is not None,
        "kg_hora": round(float(kg_hora), 1),
        "kg_hora_real": kgh is not None,
    }
