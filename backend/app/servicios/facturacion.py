"""Cálculo de comprobantes, vencimientos y saldos."""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import dinero, hoy
from ..modelos import Cliente, Comprobante, ComprobanteItem, DespachoPedido, Pedido, Producto
from .comunes import config, siguiente
from .costeo import costo

ANULADOS = ("RECHAZADA", "ANULADA")


def vencimiento(cliente: Cliente, desde: date) -> date:
    """Plazo del cliente y, si paga en ventanas fijas (p. ej. días 9 y 25), la primera ventana desde esa fecha."""
    limite = desde + timedelta(days=cliente.plazo_dias)
    if not cliente.dias_pago:
        return limite
    dia = limite
    while dia.day not in _ventanas(cliente.dias_pago, dia):
        dia += timedelta(days=1)
    return dia


def _ventanas(dias: list[int], ref: date) -> set[int]:
    """Un día 30 o 31 cae en el último día de los meses más cortos."""
    ultimo = ((ref.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day
    return {min(d, ultimo) for d in dias}


def linea(db: Session, producto: Producto | None, descripcion: str, cantidad: Decimal, precio: Decimal, afecto: bool, unidad: str = "NIU") -> ComprobanteItem:
    subtotal = dinero(cantidad * precio)
    igv = dinero(subtotal * Decimal(str(config(db, "igv_pct"))) / 100) if afecto else Decimal(0)
    c = dinero(Decimal(str(costo(db, producto)["costo_unidad"])) * cantidad) if producto else None
    return ComprobanteItem(
        producto_id=producto.id if producto else None,
        descripcion=descripcion[:200],
        unidad=unidad,
        cantidad=cantidad,
        precio=precio,
        afecto_igv=afecto,
        subtotal=subtotal,
        igv=igv,
        costo=c,
    )


def serie(db: Session, tipo: str, referencia: Comprobante | None = None) -> str:
    if tipo == "NOTA_PEDIDO":
        return "NP01"
    clave = f"{tipo}_{referencia.tipo}" if referencia else tipo
    return config(db, "series")[clave]


def crear(db: Session, tipo: str, cliente: Cliente, items: list[ComprobanteItem], referencia: Comprobante | None = None, **campos) -> Comprobante:
    s = serie(db, tipo, referencia)
    gravado = sum((i.subtotal for i in items if i.afecto_igv), Decimal(0))
    exonerado = sum((i.subtotal for i in items if not i.afecto_igv), Decimal(0))
    igv = sum((i.igv for i in items), Decimal(0))
    total = gravado + exonerado + igv
    c = Comprobante(
        tipo=tipo,
        serie=s,
        numero=siguiente(db, f"doc:{tipo}:{s}"),
        fecha=hoy(),
        cliente_id=cliente.id,
        gravado=gravado,
        exonerado=exonerado,
        igv=igv,
        total=total,
        saldo=Decimal(0) if tipo == "NC" else total,
        items=items,
        referencia_id=referencia.id if referencia else None,
        estado="INTERNO" if tipo == "NOTA_PEDIDO" else "PENDIENTE",
        **campos,
    )
    c.cliente, c.referencia = cliente, referencia
    db.add(c)
    db.flush()
    return c


def nc_vigentes(db: Session, comprobante_id: int) -> Decimal:
    return Decimal(
        db.scalar(
            select(func.coalesce(func.sum(Comprobante.total), 0)).where(
                Comprobante.referencia_id == comprobante_id, Comprobante.tipo == "NC", Comprobante.estado.not_in(ANULADOS)
            )
        )
    )


def actualizar_pedidos(db: Session, c: Comprobante) -> None:
    """Cuando el comprobante queda pagado, sus pedidos pasan a cobrados."""
    ids = [c.pedido_id] if c.pedido_id else []
    if c.despacho_id:
        ids += db.scalars(select(DespachoPedido.pedido_id).where(DespachoPedido.despacho_id == c.despacho_id))
    for p in db.scalars(select(Pedido).where(Pedido.id.in_(ids))) if ids else []:
        if c.saldo == 0 and p.estado in ("FACTURADO", "ENTREGADO"):
            p.estado = "COBRADO"
        elif c.saldo > 0 and p.estado == "COBRADO":
            p.estado = "FACTURADO"
