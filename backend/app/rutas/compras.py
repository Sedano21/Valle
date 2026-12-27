"""Requerimientos, órdenes de compra, recepción en cuarentena y validación de 3 vías."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..db import LIMA, Db, ahora, dinero, fila, hoy, num
from ..modelos import (
    Almacen,
    CuentaPagar,
    Existencia,
    FacturaCompra,
    Fumigacion,
    Lote,
    OrdenCompra,
    OrdenCompraItem,
    Producto,
    Proveedor,
    Recepcion,
    Requerimiento,
    Usuario,
)
from ..seguridad import Actor, con
from ..servicios.almacen import almacen, avisar_externo, codigo_lote, mover
from ..servicios.comunes import auditar, avisar, bloquear, buscar, codigo, config, descarga, regla
from ..servicios.pdf import documento, fecha, soles

r = APIRouter(tags=["compras"])
TOLERANCIA = Decimal("0.02")  # diferencia de peso aceptada entre OC, ingreso y factura


# ---------- requerimientos ----------
class RequerimientoNuevo(BaseModel):
    producto_id: int
    cantidad: Decimal = Field(gt=0)
    motivo: str | None = None


@r.get("/requerimientos")
def requerimientos(db: Db, yo: Actor = con("compras.ver")):
    q = select(Requerimiento).where(Requerimiento.estado == "PENDIENTE").order_by(Requerimiento.id.desc())
    return [fila(x, producto=x.producto.nombre, unidad=x.producto.unidad, ultimo_costo=x.producto.ultimo_costo) for x in db.scalars(q)]


@r.post("/requerimientos")
def crear_requerimientos(d: list[RequerimientoNuevo], db: Db, yo: Actor = con("compras.requerir")):
    regla(d, "No hay nada que pedir")
    nuevos = []
    for x in d:
        p = buscar(db, Producto, x.producto_id, "El producto")
        q = Requerimiento(codigo=codigo(db, "RQ"), usuario_id=yo.id, **x.model_dump())
        db.add(q)
        nuevos.append(f"{p.nombre}: {num(x.cantidad)} {p.unidad.lower()}")
    avisar(db, "GERENCIA", "Requerimiento de planta", "; ".join(nuevos), "compras", "aviso", excepto=yo.id)
    auditar(db, yo.id, "Envió un requerimiento", "requerimiento", None, items=nuevos)
    return {"creados": len(nuevos)}


@r.post("/requerimientos/{id_}/anular")
def anular_requerimiento(id_: int, db: Db, yo: Actor = con("compras.requerir")):
    x = bloquear(db, Requerimiento, id_, "El requerimiento")
    regla(x.estado == "PENDIENTE", "El requerimiento ya fue atendido")
    x.estado = "ANULADO"
    auditar(db, yo.id, "Anuló el requerimiento", "requerimiento", x.codigo)
    return {"ok": True}


# ---------- órdenes de compra ----------
class ItemOC(BaseModel):
    producto_id: int
    cantidad: Decimal = Field(gt=0)
    precio: Decimal = Field(gt=0)
    afecto_igv: bool | None = None


class OCNueva(BaseModel):
    proveedor_id: int
    fecha_entrega: date
    tipo_flete: Literal["PROPIO", "PROVEEDOR"] = "PROPIO"
    notas: str | None = None
    requerimientos: list[int] = []
    items: list[ItemOC] = Field(min_length=1)


def ver_oc(oc: OrdenCompra) -> dict:
    recibido = any(i.recibido for i in oc.items)
    return fila(
        oc,
        proveedor=oc.proveedor.nombre,
        proveedor_telefono=oc.proveedor.telefono,
        items=[
            fila(
                i,
                producto=i.producto.nombre,
                unidad=i.producto.unidad,
                categoria=i.producto.categoria,
                alza_pct=round(float((i.precio / i.precio_anterior - 1) * 100), 1) if i.precio_anterior else None,
            )
            for i in oc.items
        ],
        facturas=[fila(f) for f in oc.facturas],
        vias={"oc": True, "ingreso": recibido, "factura": any(f.validada for f in oc.facturas)},
    )


@r.get("/ordenes-compra")
def ordenes(db: Db, abiertas: bool = False, yo: Actor = con("compras.ver")):
    q = select(OrdenCompra).order_by(OrdenCompra.id.desc()).limit(200)
    if abiertas:
        q = q.where(OrdenCompra.estado.in_(["EMITIDA", "PARCIAL"]))
    return [ver_oc(o) for o in db.scalars(q)]


@r.post("/ordenes-compra")
def crear_oc(d: OCNueva, db: Db, yo: Actor = con("compras.crear")):
    prov = buscar(db, Proveedor, d.proveedor_id, "El proveedor")
    oc = OrdenCompra(
        codigo=codigo(db, f"OC-{hoy():%y%m}", 3),
        proveedor_id=prov.id,
        usuario_id=yo.id,
        fecha_entrega=d.fecha_entrega,
        tipo_flete=d.tipo_flete,
        notas=d.notas,
        subtotal=0,
        igv=0,
        total=0,
    )
    oc.proveedor, alzas, igv = prov, [], Decimal(0)
    for i in d.items:
        p = buscar(db, Producto, i.producto_id, "El producto")
        afecto = p.afecto_igv if i.afecto_igv is None else i.afecto_igv
        if p.ultimo_costo and i.precio > p.ultimo_costo:
            alzas.append(f"{p.nombre} +{(i.precio / p.ultimo_costo - 1) * 100:.1f} % (S/ {p.ultimo_costo:.2f} → S/ {i.precio:.2f})")
        oc.items.append(
            OrdenCompraItem(
                producto_id=p.id, producto=p, cantidad=i.cantidad, precio=i.precio, precio_anterior=p.ultimo_costo, afecto_igv=afecto, recibido=Decimal(0)
            )
        )
        base = dinero(i.cantidad * i.precio)
        oc.subtotal += base
        if afecto:
            igv += dinero(base * Decimal(str(config(db, "igv_pct"))) / 100)
    oc.igv, oc.total = igv, oc.subtotal + igv
    db.add(oc)
    for rid in d.requerimientos:
        x = bloquear(db, Requerimiento, rid, "El requerimiento")
        regla(x.estado == "PENDIENTE", f"{x.codigo} ya fue atendido")
        x.estado = "ATENDIDO"
    db.flush()
    if alzas:
        avisar(db, ["PRODUCCION", "GERENCIA"], "Alza de precio: revisar el costeo", "; ".join(alzas), "costeo", "critico")
    avisar(db, ["PRODUCCION", "ADMINISTRACION"], f"{oc.codigo} emitida", f"{prov.nombre} · S/ {oc.total:,.2f}", "compras", excepto=yo.id)
    auditar(db, yo.id, "Emitió la orden de compra", "orden_compra", oc.codigo, proveedor=prov.nombre, total=str(oc.total))
    return {**ver_oc(oc), "alzas": alzas}


class Seguimiento(BaseModel):
    seguimiento: Literal["DISEÑO", "EN_SERIGRAFIA", "EN_CAMINO"] | None


@r.patch("/ordenes-compra/{id_}")
def seguir_oc(id_: int, d: Seguimiento, db: Db, yo: Actor = con("compras.requerir")):
    oc = bloquear(db, OrdenCompra, id_, "La orden")
    regla(oc.estado in ("EMITIDA", "PARCIAL"), "La orden ya no está pendiente de llegada")
    if d.seguimiento == "EN_SERIGRAFIA" and oc.seguimiento != "EN_SERIGRAFIA":
        oc.seguimiento_desde = hoy()
    oc.seguimiento = d.seguimiento
    auditar(db, yo.id, "Actualizó el seguimiento de", "orden_compra", oc.codigo, seguimiento=d.seguimiento)
    return ver_oc(oc)


@r.post("/ordenes-compra/{id_}/anular")
def anular_oc(id_: int, db: Db, yo: Actor = con("compras.crear")):
    oc = bloquear(db, OrdenCompra, id_, "La orden")
    regla(oc.estado == "EMITIDA" and not oc.facturas and not any(i.recibido for i in oc.items), "La orden ya tiene ingresos o facturas")
    oc.estado = "ANULADA"
    auditar(db, yo.id, "Anuló la orden de compra", "orden_compra", oc.codigo)
    return ver_oc(oc)


@r.get("/ordenes-compra/{id_}/pdf")
def oc_pdf(id_: int, db: Db, yo: Actor = con("compras.ver")):
    oc = buscar(db, OrdenCompra, id_, "La orden")
    planta = almacen(db, "PLANTA_MP")
    pdf = documento(
        config(db, "empresa"),
        "Orden de compra",
        oc.codigo,
        [
            ("Proveedor", oc.proveedor.nombre),
            ("RUC / DNI", oc.proveedor.documento),
            ("Emisión", fecha(oc.creado_en)),
            ("Entrega", fecha(oc.fecha_entrega)),
            ("Flete", "A cargo del proveedor" if oc.tipo_flete == "PROVEEDOR" else "Propio"),
            ("Lugar", planta.direccion or planta.nombre),
        ],
        [
            (
                ["Producto", "Cantidad", "Unidad", "P. unitario", "IGV", "Subtotal"],
                [
                    [
                        i.producto.nombre,
                        f"{i.cantidad:,.2f}",
                        i.producto.unidad.title(),
                        soles(i.precio),
                        "Afecto" if i.afecto_igv else "Inafecto",
                        soles(dinero(i.cantidad * i.precio)),
                    ]
                    for i in oc.items
                ],
            )
        ],
        [("Subtotal", soles(oc.subtotal)), ("IGV", soles(oc.igv)), ("Total", soles(oc.total))],
        [oc.notas] if oc.notas else [],
        marca="ANULADA" if oc.estado == "ANULADA" else None,
    )
    return descarga(pdf, f"{oc.codigo}.pdf")


# ---------- recepción ----------
class RecepcionNueva(BaseModel):
    oc_item_id: int
    almacen_id: int
    cantidad: Decimal = Field(gt=0)
    sacos: int | None = Field(None, ge=0)
    precio: Decimal | None = Field(None, gt=0)
    observacion: str | None = None


def fuera_de_horario(db, momento: datetime) -> bool:
    h = config(db, "horario_planta")
    if momento.weekday() == 6:
        return True
    fin = h["fin_sabado"] if momento.weekday() == 5 else h["fin"]
    return not time.fromisoformat(h["inicio"]) <= momento.astimezone(LIMA).time().replace(tzinfo=None) <= time.fromisoformat(fin)


def ver_recepcion(db, x: Recepcion) -> dict:
    p, oc = x.lote.producto, x.oc_item.oc
    por = db.get(Usuario, x.muestreado_por_id) if x.muestreado_por_id else None
    return fila(
        x,
        producto=p.nombre,
        unidad=p.unidad,
        categoria=p.categoria,
        dias_fumigacion=p.dias_fumigacion,
        proveedor=oc.proveedor.nombre,
        oc=oc.codigo,
        precio_oc=x.oc_item.precio,
        almacen=x.almacen.nombre,
        usuario=x.usuario.nombre,
        lote=x.lote.codigo,
        lote_estado=x.lote.estado,
        muestreado_por=por.nombre if por else None,
    )


@r.get("/recepciones")
def recepciones(db: Db, yo: Actor = con("recepcion.ver")):
    q = select(Recepcion).order_by(Recepcion.id.desc()).limit(100)
    return {"ingresos": [ver_recepcion(db, x) for x in db.scalars(q)], "limites": config(db, "limites_muestreo")}


@r.post("/recepciones")
def recibir(d: RecepcionNueva, db: Db, yo: Actor = con("recepcion.crear")):
    item = buscar(db, OrdenCompraItem, d.oc_item_id, "El ítem de la orden")
    oc = bloquear(db, OrdenCompra, item.oc_id, "La orden")
    db.refresh(item)
    regla(oc.estado in ("EMITIDA", "PARCIAL"), "La orden no está pendiente de recepción")
    pendiente = item.cantidad - item.recibido
    regla(pendiente > 0, "Ese producto de la orden ya se recibió completo")
    regla(
        d.cantidad <= pendiente + item.cantidad * TOLERANCIA,
        f"La orden solo espera {num(pendiente)}. Corrige la cantidad o emite otra orden por la diferencia",
    )
    alm, p = buscar(db, Almacen, d.almacen_id, "El almacén"), item.producto
    regla(alm.codigo != "TRANSITO_LIMA", "Tránsito Lima no recibe compras")
    momento, tarde = ahora(), fuera_de_horario(db, ahora())
    cuarentena = p.categoria == "MP" or tarde
    precio = d.precio or item.precio
    cod = codigo(db, "IM", 6)
    lote = Lote(
        codigo=cod if cuarentena else codigo_lote(db, p, hoy()),
        producto_id=p.id,
        proveedor_id=oc.proveedor_id,
        fecha=hoy(),
        costo=precio,
        estado="CUARENTENA" if cuarentena else "DISPONIBLE",
        producto=p,
    )
    db.add(lote)
    db.flush()
    mover(db, lote, alm.id, "INGRESO", d.cantidad, f"{cod} · {oc.codigo}", yo.id)
    x = Recepcion(
        codigo=cod,
        oc_item_id=item.id,
        almacen_id=alm.id,
        lote_id=lote.id,
        usuario_id=yo.id,
        cantidad=d.cantidad,
        sacos=d.sacos,
        precio=precio,
        fuera_horario=tarde,
        observacion=d.observacion,
        momento=momento,
        estado="CUARENTENA" if cuarentena else "CONFORME",
    )
    x.oc_item, x.almacen, x.lote, x.usuario = item, alm, lote, yo.usuario
    db.add(x)
    item.recibido += d.cantidad
    if precio > item.precio:
        avisar(
            db,
            ["GERENCIA", "ADMINISTRACION"],
            f"{cod}: precio mayor al de la orden",
            f"{p.nombre}: S/ {precio:.2f} contra S/ {item.precio:.2f} en {oc.codigo}",
            "recepcion",
            "aviso",
        )
    p.ultimo_costo = precio
    _estado_oc(oc)
    db.flush()
    texto = f"{p.nombre} · {num(d.cantidad)} {p.unidad.lower()} en {alm.nombre}"
    if cuarentena:
        avisar(
            db,
            ["PRODUCCION", "SUPERVISION"],
            f"{cod} en cuarentena: falta muestrear",
            texto + (" · llegó fuera de horario" if tarde else ""),
            "recepcion",
            "aviso",
            excepto=yo.id,
        )
    avisar_externo(db, [alm], f"Ingreso {cod}: {texto}", yo.id)
    auditar(db, yo.id, "Recibió mercadería", "recepcion", cod, producto=p.nombre, cantidad=str(d.cantidad), oc=oc.codigo)
    return ver_recepcion(db, x)


def _estado_oc(oc: OrdenCompra) -> None:
    if oc.estado in ("VALIDADA", "ANULADA"):
        return
    completo = all(i.recibido >= i.cantidad * (1 - TOLERANCIA) for i in oc.items)
    # Una factura que llega antes que la mercadería no debe impedir la recepción.
    if completo and any(f.observacion and not f.validada for f in oc.facturas):
        oc.estado = "OBSERVADA"
    else:
        oc.estado = "RECIBIDA" if completo else "PARCIAL" if any(i.recibido for i in oc.items) else "EMITIDA"


class Muestreo(BaseModel):
    humedad: Decimal = Field(ge=0, le=100)
    danado: Decimal = Field(ge=0, le=100)
    impurezas: Decimal = Field(ge=0, le=100)
    infestado: Decimal = Field(Decimal(0), ge=0, le=100)


class Liberacion(BaseModel):
    muestreo: Muestreo
    pastillas: int | None = Field(None, ge=0)


NOMBRES = {"humedad": "humedad", "danado": "grano dañado", "impurezas": "impurezas", "infestado": "infestado"}


@r.post("/recepciones/{id_}/liberar")
def liberar(id_: int, d: Liberacion, db: Db, yo: Actor = con("recepcion.liberar")):
    x = bloquear(db, Recepcion, id_, "El ingreso")
    regla(x.estado == "CUARENTENA", "El ingreso ya no está en cuarentena")
    limites = config(db, "limites_muestreo")
    fuera = [NOMBRES[k] for k, v in d.muestreo.model_dump().items() if v > Decimal(str(limites[k]))]
    regla(not fuera, f"Fuera de rango: {', '.join(fuera)}. Corrige el muestreo o rechaza el ingreso")
    lote, p = x.lote, x.lote.producto
    lote.codigo = codigo_lote(db, p, hoy())
    x.estado, x.muestreo = "CONFORME", {k: float(v) for k, v in d.muestreo.model_dump().items()}
    x.muestreado_por_id, x.muestreado_en = yo.id, ahora()
    if p.dias_fumigacion:
        iniciar_fumigacion(db, lote, x.cantidad, p.dias_fumigacion, d.pastillas, yo)
    else:
        lote.estado = "DISPONIBLE"
    avisar(
        db,
        ["GERENCIA", "ADMINISTRACION"],
        f"{x.codigo} conforme: lote {lote.codigo}",
        f"{p.nombre} · {num(x.cantidad)} {p.unidad.lower()}" + (" · en fumigación" if p.dias_fumigacion else ""),
        "recepcion",
        "ok",
        excepto=yo.id,
    )
    auditar(db, yo.id, "Liberó de cuarentena", "recepcion", x.codigo, lote=lote.codigo, muestreo=x.muestreo)
    return ver_recepcion(db, x)


def iniciar_fumigacion(db, lote: Lote, cantidad: Decimal, dias: int, pastillas: int | None, yo: Actor) -> Fumigacion:
    fin = ahora() + timedelta(days=dias)
    f = Fumigacion(
        lote_id=lote.id,
        cantidad=cantidad,
        dias=dias,
        pastillas=pastillas,
        inicio=ahora(),
        fin_exposicion=fin,
        fin_ventilacion=fin + timedelta(hours=config(db, "ventilacion_horas")),
        usuario_id=yo.id,
    )
    lote.estado = "FUMIGACION"
    db.add(f)
    return f


class Rechazo(BaseModel):
    devolucion: Literal["PROVEEDOR_RECOGE", "PROVEEDOR_PAGA_FLETE"]
    motivo: str = Field(min_length=4, max_length=300)
    muestreo: Muestreo | None = None


@r.post("/recepciones/{id_}/rechazar")
def rechazar(id_: int, d: Rechazo, db: Db, yo: Actor = con("recepcion.liberar")):
    x = bloquear(db, Recepcion, id_, "El ingreso")
    regla(x.estado == "CUARENTENA", "El ingreso ya no está en cuarentena")
    oc = bloquear(db, OrdenCompra, x.oc_item.oc_id)
    # El stock puede haberse trasladado mientras estaba en cuarentena: sale de donde esté.
    for e in _existencias(db, x.lote_id):
        mover(db, x.lote, e.almacen_id, "SALIDA", -e.cantidad, f"Devolución {x.codigo}", yo.id)
    x.lote.estado, x.estado, x.devolucion = "DEVUELTO", "DEVUELTO", d.devolucion
    x.observacion = d.motivo
    x.muestreo = {k: float(v) for k, v in d.muestreo.model_dump().items()} if d.muestreo else None
    x.muestreado_por_id, x.muestreado_en = yo.id, ahora()
    x.oc_item.recibido = max(Decimal(0), x.oc_item.recibido - x.cantidad)
    _estado_oc(oc)
    avisar(
        db,
        ["GERENCIA", "ADMINISTRACION"],
        f"{x.codigo} rechazado",
        f"{x.lote.producto.nombre} · {d.motivo} · "
        + ("el proveedor recoge" if d.devolucion == "PROVEEDOR_RECOGE" else "el proveedor paga el flete de retorno"),
        "recepcion",
        "critico",
        excepto=yo.id,
    )
    auditar(db, yo.id, "Rechazó el ingreso", "recepcion", x.codigo, motivo=d.motivo)
    return ver_recepcion(db, x)


def _existencias(db, lote_id: int):
    return list(db.scalars(select(Existencia).where(Existencia.lote_id == lote_id, Existencia.cantidad > 0)))


# ---------- factura y 3 vías ----------
class FacturaNueva(BaseModel):
    numero: str = Field(min_length=3, max_length=30)
    fecha: date
    total: Decimal = Field(gt=0)
    igv: Decimal = Field(Decimal(0), ge=0)
    producto_facturado: str | None = Field(None, max_length=160)


@r.post("/ordenes-compra/{id_}/factura")
def registrar_factura(id_: int, d: FacturaNueva, db: Db, yo: Actor = con("compras.validar")):
    """Cruza OC, ingreso y factura. Si algo no coincide queda observada y no pasa a pagos hasta aceptarla."""
    oc = bloquear(db, OrdenCompra, id_, "La orden")
    regla(oc.estado not in ("ANULADA", "VALIDADA"), "La orden está anulada o ya fue validada")
    regla(d.igv < d.total, "El IGV no puede superar el total")
    repetida = db.scalar(select(FacturaCompra).join(OrdenCompra).where(OrdenCompra.proveedor_id == oc.proveedor_id, FacturaCompra.numero == d.numero))
    regla(not repetida, "Esa factura del proveedor ya está registrada")
    tasa = Decimal(str(config(db, "igv_pct"))) / 100
    esperado = dinero(sum((min(i.recibido, i.cantidad) * i.precio * (1 + tasa if i.afecto_igv else 1) for i in oc.items), Decimal(0)))
    ya = sum((f.total for f in oc.facturas), Decimal(0))
    diferencias = []
    if not any(i.recibido for i in oc.items):
        diferencias.append("todavía no hay ingreso en almacén")
    elif abs(d.total + ya - esperado) > esperado * TOLERANCIA:
        diferencias.append(f"facturado S/ {d.total + ya:,.2f} contra S/ {esperado:,.2f} recibido")
    if db.scalar(select(Recepcion.id).join(OrdenCompraItem).where(OrdenCompraItem.oc_id == oc.id, Recepcion.estado == "CUARENTENA")):
        diferencias.append("hay mercadería en cuarentena")
    if d.producto_facturado:
        diferencias.append(f"la factura dice «{d.producto_facturado}»; el kárdex conserva el producto físico")
    f = FacturaCompra(
        numero=d.numero,
        fecha=d.fecha,
        base=d.total - d.igv,
        igv=d.igv,
        total=d.total,
        producto_facturado=d.producto_facturado,
        observacion="; ".join(diferencias) or None,
        validada=False,
    )
    oc.facturas.append(f)
    db.flush()
    if not diferencias:
        _validar(db, oc, f, yo)
    _estado_oc(oc)
    auditar(db, yo.id, "Registró la factura de compra", "orden_compra", oc.codigo, factura=d.numero, diferencias=diferencias)
    return ver_oc(oc)


def _validar(db, oc: OrdenCompra, f: FacturaCompra, yo: Actor) -> None:
    f.validada = True
    db.add(
        CuentaPagar(
            proveedor_id=oc.proveedor_id,
            documento=f.numero,
            fecha=f.fecha,
            vence=f.fecha + timedelta(days=oc.proveedor.plazo_dias),
            monto=f.total,
            saldo=f.total,
            oc_id=oc.id,
        )
    )
    completo = all(i.recibido >= i.cantidad * (1 - TOLERANCIA) for i in oc.items)
    if completo and all(x.validada for x in oc.facturas):
        oc.estado = "VALIDADA"


class Aceptacion(BaseModel):
    nota: str = Field(min_length=4, max_length=300)


@r.post("/facturas-compra/{id_}/aceptar")
def aceptar_factura(id_: int, d: Aceptacion, db: Db, yo: Actor = con("compras.validar")):
    f = bloquear(db, FacturaCompra, id_, "La factura")
    oc = bloquear(db, OrdenCompra, f.oc_id)
    regla(not f.validada, "La factura ya está validada")
    regla(any(i.recibido for i in oc.items), "No se puede validar una factura sin ingreso en almacén")
    en_cuarentena = select(Recepcion.id).join(OrdenCompraItem).where(OrdenCompraItem.oc_id == oc.id, Recepcion.estado == "CUARENTENA")
    regla(not db.scalar(en_cuarentena), "Espera el muestreo: la mercadería sigue en cuarentena")
    f.observacion = f"{f.observacion or ''} · Aceptada: {d.nota}".strip(" ·")
    _validar(db, oc, f, yo)
    _estado_oc(oc)
    auditar(db, yo.id, "Aceptó una factura observada", "orden_compra", oc.codigo, factura=f.numero, nota=d.nota)
    return ver_oc(oc)
