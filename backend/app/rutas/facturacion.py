"""Facturas, boletas, notas de crédito y débito, sustento y portal del cliente."""

from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import extract, select

from ..db import Db, dinero, fila, hoy
from ..modelos import Aplicacion, Cliente, Comprobante, Despacho, Detraccion, Pedido, Reclamo
from ..seguridad import Actor, con
from ..servicios import facturacion as fac
from ..servicios import sunat
from ..servicios.comunes import (
    XLSX,
    archivos_de,
    auditar,
    avisar,
    bloquear,
    buscar,
    config,
    descarga,
    guardar_archivo,
    regla,
    ruta_archivo,
)
from ..servicios.excel import libro
from ..servicios.pdf import a_pdf, documento, fecha, soles, unir

r = APIRouter(tags=["facturacion"])
NOMBRE_TIPO = {
    "FACTURA": "Factura electrónica",
    "BOLETA": "Boleta de venta electrónica",
    "NC": "Nota de crédito electrónica",
    "ND": "Nota de débito electrónica",
    "NOTA_PEDIDO": "Nota de pedido",
}
# Orden exacto en que el portal del cliente pide el sustento.
SUSTENTO = [
    ("FACTURA", "Factura"),
    ("VALIDACION", "Constancia de validación SUNAT"),
    ("GUIA_SELLADA", "Guía sellada por el centro de distribución"),
    ("RESUMEN", "Resumen de recepción sellado"),
    ("OC", "Orden de compra del cliente"),
]
PASOS_PORTAL = ["Buscar la orden de compra en el portal", "Subir factura, XML y PDF de sustento", "Agrupar y enviar", "Revisar el estado"]


def ver_comprobante(c: Comprobante) -> dict:
    return fila(
        c,
        codigo=c.codigo,
        cliente=c.cliente.nombre,
        referencia=c.referencia.codigo if c.referencia else None,
        usa_portal=c.cliente.usa_portal,
        items=[fila(i, "costo") for i in c.items],
    )


def _visibles(yo: Actor):
    q = select(Comprobante).join(Cliente)
    return q.where(Cliente.zona == "LIMA") if yo.roles == {"VENTAS_LIMA"} else q


@r.get("/comprobantes")
def comprobantes(db: Db, tipo: str | None = None, cliente_id: int | None = None, yo: Actor = con("facturacion.ver")):
    q = _visibles(yo).order_by(Comprobante.fecha.desc(), Comprobante.id.desc()).limit(300)
    if tipo:
        q = q.where(Comprobante.tipo == tipo)
    if cliente_id:
        q = q.where(Comprobante.cliente_id == cliente_id)
    return [ver_comprobante(c) for c in db.scalars(q)]


class FacturaNueva(BaseModel):
    despacho_id: int | None = None
    pedido_id: int | None = None  # venta directa
    oc_cliente: str | None = Field(None, max_length=60)


def _faltantes(cliente: Cliente, oc: str | None, lotes: str | None, sin_precio: list[str]) -> list[str]:
    falta = []
    if cliente.requiere_oc and not oc:
        falta.append("OC del cliente")
    if cliente.requiere_lote and not lotes:
        falta.append("lote")
    if not cliente.direccion:
        falta.append("dirección fiscal del cliente")
    return falta + [f"precio de {n}" for n in sin_precio]


@r.post("/comprobantes/factura")
def emitir_factura(d: FacturaNueva, db: Db, yo: Actor = con("facturacion.emitir")):
    regla(bool(d.despacho_id) != bool(d.pedido_id), "Elige un despacho o una venta directa")
    if d.despacho_id:
        desp = bloquear(db, Despacho, d.despacho_id, "El despacho")
        regla(desp.estado == "CON_GUIA", "El despacho necesita sus guías antes de facturar")
        regla(all(g.estado in ("ACEPTADA", "ANULADA", "ENVIADA") for g in desp.guias), "Hay una guía sin aceptar: reinténtala o anúlala primero")
        pedidos, cliente = [x.pedido for x in desp.pedidos], desp.cliente
        origen = [(i.pedido_item, i.lote.producto, i.cantidad) for i in desp.items]
        lotes = ", ".join(sorted({i.lote.codigo for i in desp.items}))
    else:
        ped = bloquear(db, Pedido, d.pedido_id, "El pedido")
        regla(ped.modalidad == "VENTA_DIRECTA", "Solo las ventas directas se facturan sin despacho")
        regla(ped.estado == "ENTREGADO", "La venta directa ya fue facturada o anulada")
        pedidos, cliente, lotes = [ped], ped.cliente, None
        origen = [(i, i.producto, i.cantidad) for i in ped.items]
    oc = d.oc_cliente or next((p.oc_cliente for p in pedidos if p.oc_cliente), None)
    # Varios lotes del mismo ítem van en una sola línea.
    agrupado: dict[int, list] = {}
    for item, prod, cant in origen:
        agrupado.setdefault(item.id, [item, prod, Decimal(0)])[2] += cant
    falta = _faltantes(cliente, oc, lotes if d.despacho_id else None, [p.nombre for i, p, _ in agrupado.values() if not i.precio])
    if d.pedido_id and "lote" in falta:
        falta.remove("lote")  # la mercadería no pasó por planta
    if falta:
        raise HTTPException(409, f"Factura bloqueada. Falta: {', '.join(falta)}")
    items = [fac.linea(db, p, p.nombre, cant, i.precio, p.afecto_igv, p.unidad) for i, p, cant in agrupado.values()]
    portal = cliente.usa_portal
    c = fac.crear(
        db,
        "FACTURA" if len(cliente.documento) == 11 else "BOLETA",
        cliente,
        items,
        despacho_id=d.despacho_id,
        pedido_id=d.pedido_id,
        oc_cliente=oc,
        lotes=lotes[:200] if lotes else None,
        al_credito=cliente.plazo_dias > 0,
        vence=fac.vencimiento(cliente, hoy()),
        portal_estado="POR_SUBIR" if portal else None,
        portal_checklist=[],
    )
    for p in pedidos:
        p.estado, p.oc_cliente = "FACTURADO", p.oc_cliente or oc
    if d.despacho_id:
        desp.estado = "FACTURADO"
    auditar(db, yo.id, "Emitió", "comprobante", c.codigo, cliente=cliente.nombre, total=str(c.total))
    _enviar(db, c)
    if c.estado != "RECHAZADA":
        avisar(db, "GERENCIA", f"{c.codigo} emitida", f"{cliente.nombre} · S/ {c.total:,.2f}", "facturacion", "ok", excepto=yo.id)
    return {**ver_comprobante(c), "reclamos_pendientes": _reclamos(db, cliente.id)}


def _reclamos(db, cliente_id: int) -> list[dict]:
    q = select(Reclamo).where(Reclamo.cliente_id == cliente_id, Reclamo.estado == "DECIDIDO", Reclamo.descuento > 0)
    return [{"id": x.id, "codigo": x.codigo, "descuento": float(x.descuento), "detalle": x.detalle} for x in db.scalars(q)]


def _enviar(db, c: Comprobante, reintento: bool = False) -> None:
    sunat.enviar(db, c, reintento)
    if c.estado == "RECHAZADA":
        _deshacer(db, c)
        avisar(db, ["ADMINISTRACION", "GERENCIA"], f"{c.codigo} rechazado por SUNAT", str((c.respuesta or {}).get("mensaje", "")), "facturacion", "critico")


def _deshacer(db, c: Comprobante) -> None:
    """Un comprobante rechazado o anulado no se cobra, y su despacho o pedido vuelve a quedar por facturar."""
    if c.tipo in ("NC", "ND"):
        if c.tipo == "NC":
            ref = bloquear(db, Comprobante, c.referencia_id)
            ref.saldo += c.total
            fac.actualizar_pedidos(db, ref)
        for x in db.scalars(select(Reclamo).where(Reclamo.comprobante_id == c.id, Reclamo.estado == "CERRADO")):
            x.estado = "DECIDIDO"
        c.saldo = Decimal(0)
        return
    c.saldo = Decimal(0)
    if c.despacho_id:
        d = db.get(Despacho, c.despacho_id)
        d.estado = "CON_GUIA"
        for x in d.pedidos:
            x.pedido.estado = "DESPACHADO"
    elif c.pedido_id:
        db.get(Pedido, c.pedido_id).estado = "ENTREGADO"


@r.post("/comprobantes/{id_}/reintentar")
def reintentar(id_: int, db: Db, yo: Actor = con("facturacion.emitir")):
    c = bloquear(db, Comprobante, id_, "El comprobante")
    regla(c.estado in ("PENDIENTE", "ENVIADA"), "El comprobante ya tiene respuesta de SUNAT")
    _enviar(db, c, reintento=True)
    return ver_comprobante(c)


class Baja(BaseModel):
    motivo: str = Field(min_length=4, max_length=100)


@r.post("/comprobantes/{id_}/anular")
def anular(id_: int, d: Baja, db: Db, yo: Actor = con("facturacion.emitir")):
    c = bloquear(db, Comprobante, id_, "El comprobante")
    regla(c.tipo != "NOTA_PEDIDO", "Las notas de pedido se anulan desde el pedido")
    regla(c.estado == "ACEPTADA", "Solo se da de baja un comprobante aceptado")
    regla((hoy() - c.fecha).days <= 7, "Pasaron más de 7 días: corrige con una nota de crédito")
    if c.tipo != "NC":
        regla(c.saldo == c.total, "Ya tiene cobros, detracciones o notas aplicadas")
        regla(
            not db.scalar(select(Detraccion.id).where(Detraccion.comprobante_id == c.id, Detraccion.estado == "PENDIENTE")),
            "Tiene una detracción o retención registrada",
        )
    resp = sunat.proveedor()
    try:
        x = resp.anular(c, d.motivo)
    except sunat.ErrorEnvio as e:
        raise HTTPException(502, str(e)) from e
    regla(x.estado != "RECHAZADA", f"No se pudo dar de baja: {x.datos.get('mensaje')}")
    c.estado, c.respuesta = "ANULADA", {**(c.respuesta or {}), "baja": x.datos, "motivo_baja": d.motivo}
    _deshacer(db, c)
    auditar(db, yo.id, "Dio de baja", "comprobante", c.codigo, motivo=d.motivo)
    return ver_comprobante(c)


class NotaNueva(BaseModel):
    tipo: Literal["NC", "ND"] = "NC"
    referencia_id: int
    motivo: Literal["REBATE", "DEVOLUCION", "DESCUENTO_ITEM", "AUMENTO"]
    descripcion: str = Field(min_length=4, max_length=200)
    monto: Decimal = Field(gt=0)  # sin IGV
    reclamo_id: int | None = None


@r.post("/comprobantes/nota")
def emitir_nota(d: NotaNueva, db: Db, yo: Actor = con("facturacion.emitir")):
    ref = bloquear(db, Comprobante, d.referencia_id, "El comprobante")
    regla(ref.tipo in ("FACTURA", "BOLETA") and ref.estado == "ACEPTADA", "La nota debe modificar una factura o boleta aceptada")
    regla((d.tipo == "ND") == (d.motivo == "AUMENTO"), "El motivo no corresponde al tipo de nota")
    afecto = ref.gravado > 0 and ref.exonerado == 0
    if ref.gravado > 0 and ref.exonerado > 0:
        raise HTTPException(409, "La factura mezcla productos gravados y exonerados: emite la nota desde el portal de SUNAT")
    items = [fac.linea(db, None, d.descripcion, Decimal(1), dinero(d.monto), afecto)]
    total = items[0].subtotal + items[0].igv
    reclamo = None
    if d.reclamo_id:
        reclamo = bloquear(db, Reclamo, d.reclamo_id, "El reclamo")
        regla(reclamo.cliente_id == ref.cliente_id and reclamo.estado == "DECIDIDO", "El reclamo no tiene un descuento pendiente de este cliente")
    if d.tipo == "NC":
        regla(total + fac.nc_vigentes(db, ref.id) <= ref.total, "Las notas de crédito no pueden superar el total del comprobante")
        regla(total <= ref.saldo, f"El saldo de {ref.codigo} es S/ {ref.saldo:,.2f}. Elige otra factura pendiente del cliente")
    c = fac.crear(db, d.tipo, ref.cliente, items, referencia=ref, motivo=d.motivo, vence=fac.vencimiento(ref.cliente, hoy()) if d.tipo == "ND" else None)
    if d.tipo == "NC":
        ref.saldo -= total
        fac.actualizar_pedidos(db, ref)
    if reclamo:
        reclamo.estado, reclamo.comprobante_id = "CERRADO", c.id
    auditar(db, yo.id, "Emitió", "comprobante", c.codigo, modifica=ref.codigo, motivo=d.motivo, total=str(c.total))
    _enviar(db, c)
    return ver_comprobante(c)


# ---------- PDF y sustento ----------
def pdf_comprobante(db, c: Comprobante) -> bytes:
    simulado = (c.respuesta or {}).get("simulado")
    marca = (
        "ANULADA"
        if c.estado == "ANULADA"
        else "DOCUMENTO INTERNO"
        if c.tipo == "NOTA_PEDIDO"
        else "SIN VALOR TRIBUTARIO"
        if simulado
        else "PENDIENTE DE SUNAT"
        if c.estado != "ACEPTADA"
        else None
    )
    datos = [
        ("Cliente", c.cliente.nombre),
        ("RUC / DNI", c.cliente.documento),
        ("Dirección", c.cliente.direccion),
        ("Emisión", fecha(c.fecha)),
        ("Vence", fecha(c.vence)),
        ("OC del cliente", c.oc_cliente),
        ("Lotes", c.lotes),
        ("Pago", "Crédito" if c.al_credito else "Contado"),
    ]
    if c.referencia:
        datos += [("Modifica", c.referencia.codigo), ("Motivo", (c.motivo or "").replace("_", " ").capitalize())]
    igv = config(db, "igv_pct")
    return documento(
        config(db, "empresa"),
        NOMBRE_TIPO[c.tipo],
        f"{c.serie}-{c.numero:08d}",
        datos,
        [
            (
                ["Descripción", "Cantidad", "Unidad", "V. unitario", "Importe"],
                [[i.descripcion, f"{i.cantidad:,.2f}", i.unidad.title(), soles(i.precio), soles(i.subtotal)] for i in c.items],
            )
        ],
        [("Gravado", soles(c.gravado)), ("Exonerado", soles(c.exonerado)), (f"IGV {igv} %", soles(c.igv)), ("Total", soles(c.total))],
        [str(c.respuesta.get("cadena_para_codigo_qr"))] if c.respuesta and c.respuesta.get("cadena_para_codigo_qr") else [],
        marca,
    )


@r.get("/comprobantes/{id_}/pdf")
def comprobante_pdf(id_: int, db: Db, yo: Actor = con("facturacion.ver")):
    c = db.scalar(_visibles(yo).where(Comprobante.id == id_))
    if not c:
        raise HTTPException(404, "El comprobante no existe")
    return descarga(pdf_comprobante(db, c), f"{c.codigo}.pdf")


@r.get("/comprobantes/{id_}/sustento")
def ver_sustento(id_: int, db: Db, yo: Actor = con("facturacion.emitir")):
    c = buscar(db, Comprobante, id_, "El comprobante")
    docs = []
    for tipo, nombre in SUSTENTO:
        archivo = next(iter(archivos_de(db, "comprobante", c.id, tipo)), None)
        auto = tipo == "FACTURA" and c.estado == "ACEPTADA"
        docs.append(
            {
                "tipo": tipo,
                "nombre": nombre,
                "archivo": fila(archivo, "ruta") if archivo else None,
                "automatico": auto and not archivo,
                "listo": bool(archivo or auto),
            }
        )
    return {"comprobante": ver_comprobante(c), "documentos": docs, "listo": all(x["listo"] for x in docs), "pasos": PASOS_PORTAL}


@r.post("/comprobantes/{id_}/sustento")
def generar_sustento(id_: int, db: Db, yo: Actor = con("facturacion.emitir")):
    """Une los cinco documentos en el orden del portal y guarda el PDF resultante."""
    c, partes, falta = buscar(db, Comprobante, id_, "El comprobante"), [], []
    for tipo, nombre in SUSTENTO:
        archivo = next(iter(archivos_de(db, "comprobante", c.id, tipo)), None)
        if archivo:
            regla(archivo.mime in ("application/pdf", "image/png", "image/jpeg"), f"{nombre}: sube un PDF o una foto")
            partes.append(a_pdf(ruta_archivo(archivo), archivo.mime))
        elif tipo == "FACTURA" and c.estado == "ACEPTADA":
            partes.append(pdf_comprobante(db, c))
        else:
            falta.append(nombre)
    regla(not falta, f"Falta: {', '.join(falta)}")
    try:
        pdf = unir(partes)
    except Exception as e:
        raise HTTPException(422, "Uno de los PDF está dañado o protegido con clave") from e
    a = guardar_archivo(db, pdf, f"sustento-{c.codigo}.pdf", "comprobante", c.id, "SUSTENTO", yo.id)
    auditar(db, yo.id, "Generó el sustento de", "comprobante", c.codigo)
    return fila(a, "ruta")


class Portal(BaseModel):
    checklist: list[int] | None = None
    estado: Literal["SUBIDO", "APROBADO", "OBSERVADO"] | None = None
    fecha_aprobacion: date | None = None


@r.post("/comprobantes/{id_}/portal")
def actualizar_portal(id_: int, d: Portal, db: Db, yo: Actor = con("facturacion.emitir")):
    """La aprobación en el portal fija el vencimiento real: plazo del cliente ajustado a su ventana de pago."""
    c = bloquear(db, Comprobante, id_, "El comprobante")
    regla(c.portal_estado, "Este cliente no usa portal")
    if d.checklist is not None:
        c.portal_checklist = sorted({n for n in d.checklist if 0 <= n < len(PASOS_PORTAL)})
    if d.estado:
        regla(d.estado != "SUBIDO" or archivos_de(db, "comprobante", c.id, "SUSTENTO"), "Primero genera el PDF de sustento")
        regla(d.estado == "SUBIDO" or c.portal_estado != "POR_SUBIR", "Primero marca el comprobante como subido")
        c.portal_estado = d.estado
        if d.estado == "APROBADO":
            aprobado = d.fecha_aprobacion or hoy()
            regla(c.fecha <= aprobado <= hoy(), "La fecha de aprobación no es válida")
            c.portal_aprobado, c.vence = aprobado, fac.vencimiento(c.cliente, aprobado)
        auditar(db, yo.id, f"Portal: {d.estado.lower()}", "comprobante", c.codigo, vence=str(c.vence))
    return ver_comprobante(c)


@r.get("/rebates")
def rebates(anio: int, mes: int, db: Db, excel: bool = False, yo: Actor = con("facturacion.emitir")):
    q = (
        select(Comprobante)
        .where(
            Comprobante.tipo == "NC",
            Comprobante.motivo == "REBATE",
            Comprobante.estado.not_in(fac.ANULADOS),
            extract("year", Comprobante.fecha) == anio,
            extract("month", Comprobante.fecha) == mes,
        )
        .order_by(Comprobante.id)
    )
    notas = list(db.scalars(q))
    if excel:
        filas = [
            [n.codigo, n.fecha, n.cliente.nombre, n.referencia.codigo, n.items[0].descripcion, float(n.gravado + n.exonerado), float(n.igv), float(n.total)]
            for n in notas
        ]
        filas.append(["TOTAL", None, None, None, None] + [sum(f[k] for f in filas) for k in (5, 6, 7)])
        return descarga(
            libro([("Rebates", ["Nota", "Fecha", "Cliente", "Factura", "Detalle", "Base", "IGV", "Total"], filas)]), f"rebates-{anio}-{mes:02d}.xlsx", XLSX
        )
    return {"notas": [ver_comprobante(n) for n in notas], "total": float(sum((n.total for n in notas), Decimal(0)))}


@r.get("/comprobantes/{id_}/cobros")
def cobros(id_: int, db: Db, yo: Actor = con("cobranzas.ver")):
    q = select(Aplicacion).where(Aplicacion.comprobante_id == id_).order_by(Aplicacion.id)
    return [fila(a, fecha=a.movimiento.fecha, cuenta=a.movimiento.cuenta.nombre, operacion=a.movimiento.operacion) for a in db.scalars(q)]


@r.get("/reclamos-por-descontar")
def reclamos_por_descontar(cliente_id: int, db: Db, yo: Actor = con("facturacion.emitir")):
    return _reclamos(db, cliente_id)
