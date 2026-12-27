from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import ahora, hoy
from ..modelos import (
    Almacen,
    Despacho,
    DespachoPedido,
    Existencia,
    Kardex,
    Lote,
    OrdenCompra,
    OrdenCompraItem,
    Pedido,
    PedidoItem,
    Producto,
)
from .comunes import avisar, config, regla, siguiente


def almacen(db: Session, codigo: str) -> Almacen:
    a = db.scalar(select(Almacen).where(Almacen.codigo == codigo))
    regla(a, f"Falta configurar el almacén {codigo}")
    return a


def codigo_lote(db: Session, producto: Producto, fecha: date) -> str:
    """Prefijo del producto + ddmmaa + letra correlativa: MPG171226A, MPG171226B…"""
    base = f"{producto.prefijo_lote}{fecha:%d%m%y}"
    n, letras = siguiente(db, f"lote:{base}"), ""
    while n:
        n, resto = divmod(n - 1, 26)
        letras = chr(65 + resto) + letras
    return base + letras


def mover(db: Session, lote: Lote, almacen_id: int, tipo: str, cantidad: Decimal, referencia: str, usuario_id: int) -> Kardex:
    """Único punto que cambia el stock. Bloquea la existencia, impide saldos negativos y deja la fila en el kárdex."""
    db.flush()
    e = db.scalar(
        select(Existencia).where(Existencia.lote_id == lote.id, Existencia.almacen_id == almacen_id).with_for_update().execution_options(populate_existing=True)
    )
    if not e:
        e = Existencia(lote_id=lote.id, almacen_id=almacen_id, cantidad=Decimal(0))
        db.add(e)
    nuevo = e.cantidad + cantidad
    regla(nuevo >= 0, f"Stock insuficiente en el lote {lote.codigo}: hay {e.cantidad.normalize():f} y se piden {-cantidad:f}")
    e.cantidad = nuevo
    k = Kardex(lote_id=lote.id, almacen_id=almacen_id, tipo=tipo, cantidad=cantidad, saldo=nuevo, referencia=referencia, usuario_id=usuario_id)
    db.add(k)
    db.flush()
    return k


def exigir_disponible(lote: Lote) -> None:
    motivo = {
        "CUARENTENA": "está en cuarentena hasta el muestreo",
        "FUMIGACION": "sigue en fumigación",
        "BLOQUEADO": "está bloqueado",
        "DEVUELTO": "fue devuelto al proveedor",
    }.get(lote.estado)
    regla(not motivo, f"El lote {lote.codigo} {motivo}")


def stock(db: Session, producto_id: int, solo_disponible: bool = True) -> Decimal:
    q = select(func.coalesce(func.sum(Existencia.cantidad), 0)).join(Lote).where(Lote.producto_id == producto_id)
    if solo_disponible:
        q = q.where(Lote.estado == "DISPONIBLE")
    return Decimal(db.scalar(q))


def comprometido(db: Session, producto_id: int) -> Decimal:
    """Cantidad de pedidos abiertos cuyo stock todavía no salió del almacén."""
    ya_salio = select(DespachoPedido.pedido_id).join(Despacho).where(Despacho.stock_descontado)
    q = (
        select(func.coalesce(func.sum(PedidoItem.cantidad), 0))
        .join(Pedido)
        .where(
            PedidoItem.producto_id == producto_id,
            Pedido.modalidad == "PLANTA",
            Pedido.estado.in_(["POR_CONFIRMAR", "PROGRAMADO", "EN_PRODUCCION", "LISTO"]),
            Pedido.id.not_in(ya_salio),
        )
    )
    return Decimal(db.scalar(q))


def por_recibir(db: Session, producto_id: int) -> Decimal:
    q = (
        select(func.coalesce(func.sum(OrdenCompraItem.cantidad - OrdenCompraItem.recibido), 0))
        .join(OrdenCompra)
        .where(OrdenCompraItem.producto_id == producto_id, OrdenCompra.estado.in_(["EMITIDA", "PARCIAL"]))
    )
    return Decimal(db.scalar(q))


def lotes_peps(db: Session, producto_id: int, almacenes: list[int] | None = None) -> list[Existencia]:
    """Existencias disponibles, primero lo que entró primero."""
    q = select(Existencia).join(Lote).where(Lote.producto_id == producto_id, Lote.estado == "DISPONIBLE", Existencia.cantidad > 0).order_by(Lote.fecha, Lote.id)
    if almacenes:
        q = q.where(Existencia.almacen_id.in_(almacenes))
    return list(db.scalars(q))


def repartir_peps(db: Session, producto_id: int, cantidad: Decimal, almacenes: list[int] | None = None) -> list[tuple[Existencia, Decimal]]:
    partes, falta = [], cantidad
    for e in lotes_peps(db, producto_id, almacenes):
        if falta <= 0:
            break
        toma = min(e.cantidad, falta)
        partes.append((e, toma))
        falta -= toma
    return partes


def avisar_externo(db: Session, almacenes: list[Almacen], texto: str, usuario_id: int) -> None:
    if any(a.codigo == "EXTERNO" for a in almacenes):
        avisar(db, "PRODUCCION", "Movimiento en el almacén externo", texto, "inventario", excepto=usuario_id)


def niveles(db: Session) -> list[dict]:
    """MP e insumos: días de cobertura según el consumo de 60 días. Envases: porcentaje del stock objetivo."""
    desde = ahora() - timedelta(days=60)
    stock = dict(
        db.execute(
            select(Lote.producto_id, func.sum(Existencia.cantidad))
            .join(Existencia)
            .where(Lote.estado.in_(["DISPONIBLE", "FUMIGACION", "CUARENTENA"]))
            .group_by(Lote.producto_id)
        ).all()
    )
    consumo = dict(
        db.execute(
            select(Lote.producto_id, -func.sum(Kardex.cantidad))
            .join(Kardex)
            .where(Kardex.tipo == "CONSUMO", Kardex.momento >= desde)
            .group_by(Lote.producto_id)
        ).all()
    )
    dias_alerta, salida = config(db, "dias_alerta_mp"), []
    for p in db.scalars(select(Producto).where(Producto.activo, Producto.categoria.in_(["MP", "ENVASE", "INSUMO"])).order_by(Producto.nombre)):
        hay, diario = Decimal(stock.get(p.id, 0)), Decimal(consumo.get(p.id, 0)) / 60
        dias = float(hay / diario) if diario > 0 else None
        pct = float(hay / p.stock_objetivo * 100) if p.stock_objetivo else None
        if p.categoria == "ENVASE":
            nivel = "critico" if pct is not None and pct <= p.alerta_pct else "aviso" if pct is not None and pct <= p.alerta_pct * 1.4 else "ok"
        else:
            bajo = p.stock_minimo and hay < p.stock_minimo
            nivel = (
                "critico"
                if (dias is not None and dias <= dias_alerta / 2) or (bajo and hay < p.stock_minimo / 2)
                else ("aviso" if (dias is not None and dias <= dias_alerta) or bajo else "ok")
            )
        oc = db.scalar(
            select(OrdenCompra)
            .join(OrdenCompraItem)
            .where(OrdenCompraItem.producto_id == p.id, OrdenCompra.estado.in_(["EMITIDA", "PARCIAL"]))
            .order_by(OrdenCompra.id.desc())
            .limit(1)
        )
        salida.append(
            {
                "producto_id": p.id,
                "producto": p.nombre,
                "categoria": p.categoria,
                "unidad": p.unidad,
                "stock": float(hay),
                "minimo": float(p.stock_minimo),
                "objetivo": float(p.stock_objetivo),
                "pct": pct,
                "dias": dias,
                "nivel": nivel,
                "por_recibir": float(por_recibir(db, p.id)),
                "oc": {
                    "codigo": oc.codigo,
                    "id": oc.id,
                    "seguimiento": oc.seguimiento,
                    "entrega": oc.fecha_entrega.isoformat(),
                    "dias_serigrafia": (hoy() - oc.seguimiento_desde).days if oc.seguimiento_desde else None,
                }
                if oc
                else None,
            }
        )
    return salida
