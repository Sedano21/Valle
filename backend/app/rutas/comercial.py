"""Pedidos, ventas directas, notas de pedido y cotizador."""

from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select

from ..db import Db, dinero, fila, hoy, num
from ..modelos import (
    Cliente,
    Comprobante,
    Cotizacion,
    CuentaPagar,
    Despacho,
    DespachoPedido,
    Kardex,
    OrdenProduccion,
    Pedido,
    PedidoItem,
    Producto,
    Proveedor,
)
from ..seguridad import Actor, Sesionado, con
from ..servicios import facturacion
from ..servicios.almacen import almacen, comprometido, mover, repartir_peps, stock
from ..servicios.comunes import auditar, avisar, bloquear, buscar, codigo, config, descarga, regla
from ..servicios.costeo import costo
from ..servicios.pdf import documento, fecha, soles

r = APIRouter(tags=["comercial"])
PREFIJO = {"PLANTA": "PED", "VENTA_DIRECTA": "VD", "NOTA_PEDIDO": "NP"}


class ItemPedido(BaseModel):
    producto_id: int
    cantidad: Decimal = Field(gt=0)
    marca: str | None = Field(None, max_length=40)
    precio: Decimal | None = Field(None, ge=0)
    costo_proveedor: Decimal | None = Field(None, ge=0)


class PedidoNuevo(BaseModel):
    modalidad: Literal["PLANTA", "VENTA_DIRECTA", "NOTA_PEDIDO"] = "PLANTA"
    cliente_id: int
    canal: Literal["LIMA", "CORREO", "WHATSAPP", "LLAMADA", "DIRECTO"] = "DIRECTO"
    fecha_entrega: date
    oc_cliente: str | None = Field(None, max_length=60)
    prioridad: Literal[1, 2] = 2
    proveedor_id: int | None = None
    notas: str | None = None
    items: list[ItemPedido] = Field(min_length=1)


def precio_pactado(db, producto: Producto, cliente: Cliente) -> Decimal | None:
    """Última cotización vigente del cliente; si no hay, la general; si no hay, el precio de lista."""
    c = db.scalar(
        select(Cotizacion)
        .where(Cotizacion.producto_id == producto.id, Cotizacion.vence >= hoy(), or_(Cotizacion.cliente_id == cliente.id, Cotizacion.cliente_id.is_(None)))
        .order_by(Cotizacion.cliente_id.is_(None), Cotizacion.id.desc())
        .limit(1)
    )
    if c:
        return c.precio_credito if cliente.plazo_dias else c.precio_contado
    return producto.precio_lista


def ver_pedido(db, p: Pedido, yo: Actor) -> dict:
    con_costo = yo.puede("facturacion.emitir")
    items = [
        fila(i, *([] if con_costo else ["costo_proveedor"]), producto=i.producto.nombre, unidad=i.producto.unidad, kg=i.cantidad * i.producto.kg_por_unidad)
        for i in p.items
    ]
    return fila(
        p,
        cliente=p.cliente.nombre,
        usuario=p.usuario.nombre,
        items=items,
        kg=sum(i["kg"] or 0 for i in items),
        total=sum((i.cantidad * (i.precio or 0) for i in p.items), Decimal(0)),
    )


def _visibles(yo: Actor):
    q = select(Pedido).join(Cliente)
    return q.where(Cliente.zona == "LIMA") if yo.roles == {"VENTAS_LIMA"} else q


@r.get("/pedidos")
def pedidos(db: Db, modalidad: str | None = None, abiertos: bool = False, yo: Actor = con("pedidos.ver")):
    q = _visibles(yo).order_by(Pedido.id.desc()).limit(300)
    if modalidad:
        q = q.where(Pedido.modalidad == modalidad)
    if abiertos:
        q = q.where(Pedido.estado.not_in(["COBRADO", "ANULADO", "FACTURADO"]))
    return [ver_pedido(db, p, yo) for p in db.scalars(q)]


@r.get("/pedidos/{id_}")
def pedido(id_: int, db: Db, yo: Actor = con("pedidos.ver")):
    p = db.scalar(_visibles(yo).where(Pedido.id == id_))
    if not p:
        raise HTTPException(404, "El pedido no existe")
    datos = ver_pedido(db, p, yo)
    for i in datos["items"]:
        i["disponible"] = float(stock(db, i["producto_id"]) - comprometido(db, i["producto_id"]))
    datos["ordenes"] = [fila(o) for o in db.scalars(select(OrdenProduccion).where(OrdenProduccion.pedido_id == id_))]
    datos["despachos"] = [
        {"id": d.id, "codigo": d.codigo, "estado": d.estado} for d in db.scalars(select(Despacho).join(DespachoPedido).where(DespachoPedido.pedido_id == id_))
    ]
    return datos


@r.get("/disponibilidad")
def disponibilidad(producto_id: int, yo: Sesionado, db: Db, cliente_id: int | None = None):
    """Stock en vivo para el formulario de pedido: lo que hay menos lo ya comprometido."""
    yo.exigir("pedidos.ver")
    p = buscar(db, Producto, producto_id, "El producto")
    total, usado = stock(db, p.id), comprometido(db, p.id)
    pactado = precio_pactado(db, p, buscar(db, Cliente, cliente_id, "El cliente")) if cliente_id else p.precio_lista
    return {
        "stock": float(total),
        "comprometido": float(usado),
        "disponible": float(total - usado),
        "unidad": p.unidad,
        "kg_por_unidad": float(p.kg_por_unidad),
        "precio": float(pactado) if pactado is not None else None,
        "afecto_igv": p.afecto_igv,
    }


@r.post("/pedidos")
def crear_pedido(d: PedidoNuevo, yo: Sesionado, db: Db):
    yo.exigir("pedidos.crear" if d.modalidad == "PLANTA" else "pedidos.directa")
    cliente = buscar(db, Cliente, d.cliente_id, "El cliente")
    regla(cliente.activo, "El cliente está inactivo")
    if yo.roles == {"VENTAS_LIMA"}:
        regla(cliente.zona == "LIMA", "Tu perfil solo registra pedidos de Lima")
        d.canal = "LIMA"
    regla(d.fecha_entrega >= hoy() or d.modalidad != "PLANTA", "La fecha de entrega ya pasó")
    directa = d.modalidad == "VENTA_DIRECTA"
    if directa:
        regla(d.proveedor_id, "Indica el proveedor que entrega la mercadería")
        regla(all(i.costo_proveedor for i in d.items), "Indica el costo del proveedor para registrar la cuenta por pagar")
    p = Pedido(
        codigo=codigo(db, PREFIJO[d.modalidad]),
        cliente_id=cliente.id,
        usuario_id=yo.id,
        modalidad=d.modalidad,
        canal=d.canal,
        fecha_entrega=d.fecha_entrega,
        oc_cliente=d.oc_cliente,
        prioridad=d.prioridad,
        notas=d.notas,
        proveedor_id=d.proveedor_id if directa else None,
        estado="POR_CONFIRMAR" if d.modalidad == "PLANTA" else "ENTREGADO",
    )
    faltantes = []
    for i in d.items:
        prod = buscar(db, Producto, i.producto_id, "El producto")
        precio = i.precio if i.precio is not None else precio_pactado(db, prod, cliente)
        regla(precio is not None or d.modalidad == "PLANTA", f"Indica el precio de {prod.nombre}")
        if d.modalidad == "PLANTA":
            regla(prod.categoria == "PT", f"{prod.nombre} no es un producto terminado")
            falta = i.cantidad - (stock(db, prod.id) - comprometido(db, prod.id))
            if falta > 0:
                faltantes.append(f"{prod.nombre}: faltan {num(min(falta, i.cantidad))} {prod.unidad.lower()}")
        p.items.append(
            PedidoItem(
                producto_id=prod.id,
                producto=prod,
                cantidad=i.cantidad,
                precio=precio,
                marca=i.marca or prod.marca,
                costo_proveedor=i.costo_proveedor if directa else None,
            )
        )
    p.cliente, p.usuario = cliente, yo.usuario
    db.add(p)
    db.flush()
    if d.modalidad == "PLANTA":
        avisar(
            db,
            ["PRODUCCION", "ADMINISTRACION", "GERENCIA"],
            f"Nuevo pedido {p.codigo}",
            f"{cliente.nombre} · entrega {p.fecha_entrega:%d/%m}" + (" · " + "; ".join(faltantes) if faltantes else ""),
            "pedidos",
            "aviso" if faltantes else "info",
            excepto=yo.id,
        )
    elif directa:
        _cuenta_directa(db, p)
        avisar(
            db,
            "ADMINISTRACION",
            f"Venta directa {p.codigo}: cobrar y pagar",
            f"{cliente.nombre}. No ingresó a planta: falta facturar y programar el pago al proveedor.",
            "pedidos",
            "aviso",
            excepto=yo.id,
        )
    else:
        _nota_pedido(db, p, yo)
        avisar(db, "ADMINISTRACION", f"Nota de pedido {p.codigo}", f"{cliente.nombre} · sin comprobante SUNAT, por cobrar.", "cobranzas", excepto=yo.id)
    auditar(db, yo.id, "Creó el pedido", "pedido", p.codigo, cliente=cliente.nombre)
    return {**ver_pedido(db, p, yo), "faltantes": faltantes}


def _cuenta_directa(db, p: Pedido) -> None:
    prov = buscar(db, Proveedor, p.proveedor_id, "El proveedor")
    monto = dinero(sum(i.cantidad * i.costo_proveedor for i in p.items))
    db.add(
        CuentaPagar(
            proveedor_id=prov.id,
            documento=f"Venta directa {p.codigo}",
            fecha=hoy(),
            vence=hoy() + timedelta(days=prov.plazo_dias),
            monto=monto,
            saldo=monto,
            pedido_id=p.id,
        )
    )


def _nota_pedido(db, p: Pedido, yo: Actor) -> None:
    """Documento interno: descuenta stock por PEPS y queda por cobrar, sin pasar por SUNAT."""
    pt = almacen(db, "PLANTA_PT").id
    for i in p.items:
        partes = repartir_peps(db, i.producto_id, i.cantidad, [pt])
        regla(sum((c for _, c in partes), Decimal(0)) == i.cantidad, f"No hay stock suficiente de {i.producto.nombre} en planta")
        for e, cant in partes:
            mover(db, e.lote, e.almacen_id, "SALIDA", -cant, p.codigo, yo.id)
    items = [facturacion.linea(db, i.producto, i.producto.nombre, i.cantidad, i.precio, False, i.producto.unidad) for i in p.items]
    facturacion.crear(db, "NOTA_PEDIDO", p.cliente, items, pedido_id=p.id, al_credito=p.cliente.plazo_dias > 0, vence=facturacion.vencimiento(p.cliente, hoy()))


class Confirmacion(BaseModel):
    fecha: date


@r.post("/pedidos/{id_}/confirmar")
def confirmar_pedido(id_: int, d: Confirmacion, db: Db, yo: Actor = con("pedidos.confirmar")):
    p = bloquear(db, Pedido, id_, "El pedido")
    regla(p.estado in ("POR_CONFIRMAR", "PROGRAMADO"), "El pedido ya está en proceso")
    regla(d.fecha >= hoy(), "La fecha ya pasó")
    p.fecha_confirmada = d.fecha
    # Si todo está en stock no hace falta producir: queda listo para despachar.
    hay = all(stock(db, i.producto_id) - comprometido(db, i.producto_id) >= 0 for i in p.items)
    p.estado = "LISTO" if hay else "PROGRAMADO"
    tarde = d.fecha > p.fecha_entrega
    avisar(
        db,
        ["GERENCIA", "ADMINISTRACION"] + (["VENTAS_LIMA"] if p.canal == "LIMA" else []),
        f"{p.codigo} confirmado para el {d.fecha:%d/%m}",
        f"{p.cliente.nombre}" + (f" · pidió el {p.fecha_entrega:%d/%m}, avisar al cliente" if tarde else ""),
        "pedidos",
        "aviso" if tarde else "ok",
        excepto=yo.id,
    )
    auditar(db, yo.id, "Confirmó la fecha de", "pedido", p.codigo, fecha=str(d.fecha))
    return ver_pedido(db, p, yo)


class PedidoCambio(BaseModel):
    prioridad: Literal[1, 2] | None = None
    oc_cliente: str | None = Field(None, max_length=60)
    notas: str | None = None


@r.patch("/pedidos/{id_}")
def editar_pedido(id_: int, d: PedidoCambio, db: Db, yo: Sesionado):
    regla(yo.puede("pedidos.crear") or yo.puede("facturacion.emitir"), "Tu perfil no puede editar pedidos")
    p = db.scalar(_visibles(yo).where(Pedido.id == id_).with_for_update(of=Pedido))
    regla(p and p.estado != "ANULADO", "El pedido no existe o está anulado")
    cambios = d.model_dump(exclude_unset=True)
    if "prioridad" in cambios:
        yo.exigir("pedidos.anular")  # solo gerencia prioriza
        p.prioridad = cambios["prioridad"] or 2
    for k in ("oc_cliente", "notas"):
        if k in cambios:
            setattr(p, k, cambios[k])
    auditar(db, yo.id, "Editó el pedido", "pedido", p.codigo, **cambios)
    return ver_pedido(db, p, yo)


class Motivo(BaseModel):
    motivo: str = Field(min_length=4, max_length=200)


@r.post("/pedidos/{id_}/anular")
def anular_pedido(id_: int, d: Motivo, db: Db, yo: Actor = con("pedidos.anular")):
    p = bloquear(db, Pedido, id_, "El pedido")
    regla(p.estado != "ANULADO", "El pedido ya está anulado")
    if p.modalidad == "PLANTA":
        regla(p.estado in ("POR_CONFIRMAR", "PROGRAMADO", "LISTO"), "El pedido ya está en producción o despachado")
        regla(not db.scalar(select(DespachoPedido.pedido_id).where(DespachoPedido.pedido_id == id_)), "El pedido ya tiene un despacho")
    else:
        for c in db.scalars(select(Comprobante).where(Comprobante.pedido_id == id_, Comprobante.estado.not_in(facturacion.ANULADOS))):
            regla(c.tipo == "NOTA_PEDIDO", f"Primero anula el comprobante {c.codigo}")
            regla(c.saldo == c.total, "La nota de pedido ya tiene cobros aplicados")
            c.estado, c.saldo = "ANULADA", Decimal(0)
        for cp in db.scalars(select(CuentaPagar).where(CuentaPagar.pedido_id == id_)):
            regla(cp.saldo == cp.monto, "El proveedor ya recibió un pago por esta venta")
            cp.saldo = Decimal(0)
        if p.modalidad == "NOTA_PEDIDO":
            _reversar(db, p.codigo, yo)
    p.estado, p.notas = "ANULADO", f"{p.notas or ''}\nAnulado: {d.motivo}".strip()
    for op in db.scalars(select(OrdenProduccion).where(OrdenProduccion.pedido_id == id_, OrdenProduccion.estado == "PROGRAMADA")):
        op.pedido_id = None
    avisar(db, ["PRODUCCION", "ADMINISTRACION"], f"{p.codigo} anulado", d.motivo, "pedidos", "aviso", excepto=yo.id)
    auditar(db, yo.id, "Anuló el pedido", "pedido", p.codigo, motivo=d.motivo)
    return ver_pedido(db, p, yo)


def _reversar(db, referencia: str, yo: Actor) -> None:
    for k in list(db.scalars(select(Kardex).where(Kardex.referencia == referencia, Kardex.tipo == "SALIDA"))):
        mover(db, k.lote, k.almacen_id, "REVERSA", -k.cantidad, f"Anula {referencia}", yo.id)


# ---------- cotizador ----------
class CotizacionDatos(BaseModel):
    producto_id: int
    cliente_id: int | None = None
    origen: Literal["NACIONAL", "IMPORTADO"] = "NACIONAL"
    costo_kg: Decimal | None = Field(None, gt=0)  # si no se envía, se usa el costeo de planta
    costo_fijo_kg: Decimal = Field(ge=0)
    margen_pct: Decimal = Field(ge=0, lt=1000)
    recargo_credito_pct: Decimal = Field(Decimal(0), ge=0, le=100)
    flete_kg: Decimal = Field(Decimal(0), ge=0)
    vigencia_dias: int = Field(1, ge=1, le=90)


def _calcular(db, d: CotizacionDatos) -> dict:
    p = buscar(db, Producto, d.producto_id, "El producto")
    base = costo(db, p)
    costo_kg = d.costo_kg or Decimal(str(base["costo_kg"]))
    regla(costo_kg > 0, "Falta el costo del producto: complétalo en Costeo o escríbelo a mano")
    contado_kg = (costo_kg + d.costo_fijo_kg) * (1 + d.margen_pct / 100) + d.flete_kg
    contado = dinero(contado_kg * p.kg_por_unidad)
    credito = dinero(contado * (1 + d.recargo_credito_pct / 100))
    igv = 1 + Decimal(str(config(db, "igv_pct"))) / 100 if p.afecto_igv else Decimal(1)
    cliente = buscar(db, Cliente, d.cliente_id, "El cliente") if d.cliente_id else None
    plazo = cliente.plazo_dias if cliente and cliente.plazo_dias else 30
    vence = hoy() + timedelta(days=d.vigencia_dias - 1)
    empresa = config(db, "empresa")["razon_social"]
    mensaje = "\n".join(
        [
            f"*{empresa}*",
            f"Precio de hoy {hoy():%d/%m/%Y}" + (" · importado" if d.origen == "IMPORTADO" else ""),
            p.nombre,
            f"Contado: S/ {dinero(contado * igv)} por {p.unidad.lower()}",
            f"Crédito {plazo} días: S/ {dinero(credito * igv)} por {p.unidad.lower()}",
            "Incluye IGV" if p.afecto_igv else "Producto exonerado de IGV",
            f"Válido hasta el {vence:%d/%m/%Y}",
        ]
    )
    return {
        "costo": base,
        "costo_kg": costo_kg,
        "precio_contado": contado,
        "precio_credito": credito,
        "contado_con_igv": dinero(contado * igv),
        "credito_con_igv": dinero(credito * igv),
        "unidad": p.unidad,
        "vence": vence,
        "mensaje": mensaje,
    }


def _json(d: dict) -> dict:
    return {k: float(v) if isinstance(v, Decimal) else v.isoformat() if isinstance(v, date) else v for k, v in d.items()}


@r.post("/cotizaciones/calcular")
def calcular_cotizacion(d: CotizacionDatos, db: Db, yo: Actor = con("cotizador.crear")):
    return _json(_calcular(db, d))


@r.post("/cotizaciones")
def crear_cotizacion(d: CotizacionDatos, db: Db, yo: Actor = con("cotizador.crear")):
    c = _calcular(db, d)
    q = Cotizacion(
        codigo=codigo(db, "COT"),
        fecha=hoy(),
        vence=c["vence"],
        usuario_id=yo.id,
        costo_kg=c["costo_kg"],
        precio_contado=c["precio_contado"],
        precio_credito=c["precio_credito"],
        **d.model_dump(exclude={"costo_kg", "vigencia_dias"}),
    )
    db.add(q)
    db.flush()
    auditar(db, yo.id, "Aprobó la cotización", "cotizacion", q.codigo, contado=str(q.precio_contado), credito=str(q.precio_credito))
    avisar(
        db,
        ["ADMINISTRACION", "VENTAS_LIMA"],
        f"Precio de hoy: {q.codigo}",
        f"Contado S/ {q.precio_contado} · crédito S/ {q.precio_credito}",
        "cotizador",
        excepto=yo.id,
    )
    return {**fila(q), "mensaje": c["mensaje"]}


@r.get("/cotizaciones")
def cotizaciones(db: Db, yo: Actor = con("cotizador.ver")):
    q = select(Cotizacion).outerjoin(Cliente).order_by(Cotizacion.id.desc()).limit(100)
    if yo.roles == {"VENTAS_LIMA"}:
        q = q.where(or_(Cotizacion.cliente_id.is_(None), Cliente.zona == "LIMA"))
    ocultos = [] if yo.puede("cotizador.crear") else ["costo_kg", "costo_fijo_kg", "margen_pct"]
    return [
        fila(c, *ocultos, producto=c.producto.nombre, unidad=c.producto.unidad, cliente=c.cliente.nombre if c.cliente else None, vigente=c.vence >= hoy())
        for c in db.scalars(q)
    ]


@r.get("/cotizaciones/{id_}/pdf")
def cotizacion_pdf(id_: int, db: Db, yo: Actor = con("cotizador.ver")):
    c = buscar(db, Cotizacion, id_, "La cotización")
    if yo.roles == {"VENTAS_LIMA"} and c.cliente and c.cliente.zona != "LIMA":
        raise HTTPException(404, "La cotización no existe")
    igv = 1 + Decimal(str(config(db, "igv_pct"))) / 100 if c.producto.afecto_igv else Decimal(1)
    pdf = documento(
        config(db, "empresa"),
        "Cotización",
        c.codigo,
        [
            ("Cliente", c.cliente.nombre if c.cliente else "Público en general"),
            ("Emisión", fecha(c.fecha)),
            ("Documento", c.cliente.documento if c.cliente else "—"),
            ("Válida hasta", fecha(c.vence)),
        ],
        [
            (
                ["Producto", "Unidad", "Contado", "Crédito"],
                [[c.producto.nombre, c.producto.unidad.title(), soles(dinero(c.precio_contado * igv)), soles(dinero(c.precio_credito * igv))]],
            )
        ],
        notas=["Precios con IGV incluido." if c.producto.afecto_igv else "Producto exonerado de IGV."],
    )
    return descarga(pdf, f"{c.codigo}.pdf")
