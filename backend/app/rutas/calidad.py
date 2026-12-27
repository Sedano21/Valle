"""Fumigación, certificados, reclamos, merma enviada a lavado y mantenimiento."""

import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..db import Db, ahora, fila, hoy, num
from ..modelos import (
    Certificado,
    Cliente,
    Comprobante,
    Existencia,
    Fumigacion,
    Lavado,
    Lote,
    Mantenimiento,
    Producto,
    Reclamo,
)
from ..seguridad import Actor, con
from ..servicios.almacen import almacen, codigo_lote, mover, repartir_peps, stock
from ..servicios.comunes import auditar, avisar, bloquear, buscar, codigo, config, descarga, regla
from ..servicios.pdf import documento, fecha
from .compras import iniciar_fumigacion

r = APIRouter(tags=["calidad"])


@r.get("/fumigaciones")
def fumigaciones(db: Db, yo: Actor = con("calidad.ver")):
    q = select(Fumigacion).order_by(Fumigacion.destape.is_not(None), Fumigacion.fin_ventilacion, Fumigacion.id.desc()).limit(40)
    return [
        fila(f, lote=f.lote.codigo, producto=f.lote.producto.nombre, unidad=f.lote.producto.unidad, lista=not f.destape and ahora() >= f.fin_ventilacion)
        for f in db.scalars(q)
    ]


class FumigacionNueva(BaseModel):
    lote_id: int
    dias: int = Field(ge=3, le=5)
    pastillas: int | None = Field(None, ge=0)


@r.post("/fumigaciones")
def fumigar(d: FumigacionNueva, db: Db, yo: Actor = con("calidad.fumigar")):
    lote = bloquear(db, Lote, d.lote_id, "El lote")
    regla(lote.estado == "DISPONIBLE", "Solo se fumigan lotes disponibles; los de cuarentena se fumigan al liberarlos")
    regla(lote.producto.categoria == "MP", "La fumigación aplica a materia prima")
    hay = sum(db.scalars(select(Existencia.cantidad).where(Existencia.lote_id == lote.id)), Decimal(0))
    regla(hay > 0, "El lote no tiene stock")
    f = iniciar_fumigacion(db, lote, hay, d.dias, d.pastillas, yo)
    db.flush()
    auditar(db, yo.id, "Inició la fumigación de", "lote", lote.codigo, dias=d.dias)
    return fila(f)


@r.post("/fumigaciones/{id_}/destapar")
def destapar(id_: int, db: Db, yo: Actor = con("calidad.fumigar")):
    f = bloquear(db, Fumigacion, id_, "La fumigación")
    regla(not f.destape, "El lote ya fue destapado")
    regla(ahora() >= f.fin_ventilacion, f"Todavía no: exposición y ventilación terminan el {f.fin_ventilacion.astimezone(ahora().tzinfo):%d/%m a las %H:%M}")
    f.destape, f.lote.estado = ahora(), "DISPONIBLE"
    cert = Certificado(
        codigo=codigo(db, f"CF{hoy():%Y}-FG"),
        tipo="FUMIGACION",
        lote_id=f.lote_id,
        fecha=hoy(),
        datos={
            "Producto": f.lote.producto.nombre,
            "Cantidad": f"{num(f.cantidad)} {f.lote.producto.unidad.lower()}",
            "Fumigante": "Fosfuro de aluminio (fosfina)" + (f", {f.pastillas} pastillas" if f.pastillas else ""),
            "Inicio": f"{f.inicio.astimezone(ahora().tzinfo):%d/%m/%Y %H:%M}",
            "Exposición": f"{f.dias} días",
            "Ventilación": f"{config(db, 'ventilacion_horas')} horas",
            "Destape": f"{ahora():%d/%m/%Y %H:%M}",
        },
    )
    db.add(cert)
    avisar(
        db,
        ["PRODUCCION", "SUPERVISION"],
        f"Lote {f.lote.codigo} liberado de fumigación",
        "Ya se puede usar en producción. La constancia espera la firma de Producción.",
        "calidad",
        "ok",
        excepto=yo.id,
    )
    auditar(db, yo.id, "Destapó el lote", "lote", f.lote.codigo)
    return fila(f)


# ---------- certificados ----------
class CertificadoNuevo(BaseModel):
    lote_id: int
    humedad: Decimal = Field(ge=0, le=100)
    color: str = Field("Característico", max_length=60)
    olor: str = Field("Característico", max_length=60)
    sabor: str = Field("Característico", max_length=60)
    referencia: str | None = Field(None, max_length=80)


def _ver_certificado(c: Certificado) -> dict:
    return fila(c, lote=c.lote.codigo, producto=c.lote.producto.nombre, firmado_por=c.firmado_por.nombre if c.firmado_por else None)


@r.get("/certificados")
def certificados(db: Db, yo: Actor = con("calidad.ver")):
    return [_ver_certificado(c) for c in db.scalars(select(Certificado).order_by(Certificado.id.desc()).limit(100))]


@r.post("/certificados")
def crear_certificado(d: CertificadoNuevo, db: Db, yo: Actor = con("calidad.firmar")):
    lote = buscar(db, Lote, d.lote_id, "El lote")
    regla(lote.estado == "DISPONIBLE", "Solo se certifican lotes liberados")
    limite = config(db, "limites_muestreo")["humedad"]
    regla(d.humedad <= limite, f"La humedad supera el límite de {limite} %")
    datos = {
        "Producto": lote.producto.nombre,
        "F. de producción": fecha(lote.fecha),
        "F. de vencimiento": fecha(lote.vence),
        "Humedad": f"{num(d.humedad)} % (máx. {limite} %)",
        "Color": d.color,
        "Olor": d.olor,
        "Sabor": d.sabor,
    }
    if d.referencia:
        datos["Norma de referencia"] = d.referencia
    c = Certificado(codigo=codigo(db, f"CF{hoy():%Y}-CC"), tipo="CALIDAD", lote_id=lote.id, fecha=hoy(), datos=datos)
    c.lote = lote
    db.add(c)
    db.flush()
    _firmar(c, yo)
    auditar(db, yo.id, "Emitió y firmó", "certificado", c.codigo, lote=lote.codigo)
    return _ver_certificado(c)


def _firmar(c: Certificado, yo: Actor) -> None:
    """Sello interno: huella del contenido, el firmante y la hora. No reemplaza a una firma digital con certificado RENIEC."""
    c.firmado_por_id, c.firmado_por, c.firmado_en = yo.id, yo.usuario, ahora()
    contenido = json.dumps([c.codigo, c.lote_id, c.datos, yo.id, c.firmado_en.isoformat()], ensure_ascii=False, sort_keys=True)
    c.firma = hashlib.sha256(contenido.encode()).hexdigest()


@r.post("/certificados/{id_}/firmar")
def firmar(id_: int, db: Db, yo: Actor = con("calidad.firmar")):
    c = bloquear(db, Certificado, id_, "El certificado")
    regla(not c.firma, "El documento ya está firmado")
    _firmar(c, yo)
    auditar(db, yo.id, "Firmó", "certificado", c.codigo)
    return _ver_certificado(c)


@r.get("/certificados/{id_}/pdf")
def certificado_pdf(id_: int, db: Db, yo: Actor = con("calidad.ver")):
    c = buscar(db, Certificado, id_, "El certificado")
    titulo = "Certificado de calidad" if c.tipo == "CALIDAD" else "Constancia de fumigación"
    notas = (
        [f"Firmado por {c.firmado_por.nombre} el {c.firmado_en.astimezone(ahora().tzinfo):%d/%m/%Y %H:%M}. Código de verificación {c.firma[:16]}."]
        if c.firma
        else []
    )
    pdf = documento(
        config(db, "empresa"),
        titulo,
        c.codigo,
        [("Lote", c.lote.codigo), ("Fecha", fecha(c.fecha))],
        [(["Análisis" if c.tipo == "CALIDAD" else "Dato", "Resultado"], [[k, v] for k, v in c.datos.items()])],
        notas=notas,
        marca=None if c.firma else "SIN FIRMA",
    )
    return descarga(pdf, f"{c.codigo}.pdf")


# ---------- reclamos ----------
class ReclamoNuevo(BaseModel):
    cliente_id: int
    lote_codigo: str | None = None
    comprobante_id: int | None = None
    motivo: Literal["ROTO", "HUMEDAD", "ETIQUETA", "CALIDAD", "FALTANTE", "OTRO"]
    detalle: str = Field(min_length=4, max_length=500)
    cantidad: Decimal = Field(gt=0)
    descuento: Decimal = Field(Decimal(0), ge=0)


def _ver_reclamo(x: Reclamo) -> dict:
    return fila(x, cliente=x.cliente.nombre, lote=x.lote.codigo if x.lote else None, producto=x.lote.producto.nombre if x.lote else None)


@r.get("/reclamos")
def reclamos(db: Db, yo: Actor = con("reclamos.ver")):
    return [_ver_reclamo(x) for x in db.scalars(select(Reclamo).order_by(Reclamo.id.desc()).limit(200))]


@r.post("/reclamos")
def crear_reclamo(d: ReclamoNuevo, db: Db, yo: Actor = con("reclamos.crear")):
    cliente = buscar(db, Cliente, d.cliente_id, "El cliente")
    lote = None
    if d.lote_codigo:
        lote = db.scalar(select(Lote).where(Lote.codigo == d.lote_codigo.strip().upper()))
        regla(lote, f"No existe el lote {d.lote_codigo}")
    if d.comprobante_id:
        regla(buscar(db, Comprobante, d.comprobante_id, "El comprobante").cliente_id == cliente.id, "El comprobante es de otro cliente")
    x = Reclamo(codigo=codigo(db, "RC"), lote_id=lote.id if lote else None, **d.model_dump(exclude={"lote_codigo"}))
    x.cliente, x.lote = cliente, lote
    db.add(x)
    db.flush()
    avisar(db, ["PRODUCCION", "GERENCIA", "ADMINISTRACION"], f"Reclamo {x.codigo} de {cliente.nombre}", d.detalle, "reclamos", "aviso", excepto=yo.id)
    auditar(db, yo.id, "Registró el reclamo", "reclamo", x.codigo, cliente=cliente.nombre)
    return _ver_reclamo(x)


class DecisionReclamo(BaseModel):
    decision: Literal["REPROCESO", "MERMA_ANIMAL", "LAVADO", "REPOSICION", "NO_PROCEDE"]
    descuento: Decimal = Field(Decimal(0), ge=0)
    recuperable_id: int | None = None  # producto recuperable al que reingresa si va a reproceso


@r.post("/reclamos/{id_}/decidir")
def decidir_reclamo(id_: int, d: DecisionReclamo, db: Db, yo: Actor = con("reclamos.decidir")):
    x = bloquear(db, Reclamo, id_, "El reclamo")
    regla(x.estado == "ABIERTO", "El reclamo ya tiene una decisión")
    regla(d.decision != "NO_PROCEDE" or not d.descuento, "Un reclamo que no procede no lleva descuento")
    x.decision, x.descuento = d.decision, d.descuento
    if d.decision == "REPROCESO":
        regla(d.recuperable_id, "Elige a qué recuperable reingresa la mercadería")
        p = buscar(db, Producto, d.recuperable_id, "El producto")
        regla(p.categoria == "RECUPERABLE", f"{p.nombre} no está marcado como recuperable")
        factor = x.lote.producto.kg_por_unidad if x.lote else Decimal(1)
        lote = Lote(codigo=codigo_lote(db, p, hoy()), producto_id=p.id, fecha=hoy(), costo=Decimal(0), producto=p)
        db.add(lote)
        db.flush()
        mover(db, lote, almacen(db, "PLANTA_MP").id, "INGRESO", x.cantidad * factor / p.kg_por_unidad, x.codigo, yo.id)
    elif d.decision == "LAVADO":
        regla(x.lote, "Indica el lote del reclamo para enviarlo a lavado")
        db.add(
            Lavado(
                producto_id=x.lote.producto_id,
                kg=x.cantidad * x.lote.producto.kg_por_unidad,
                motivo=f"Reclamo {x.codigo}",
                salida=hoy(),
                retorno_estimado=hoy() + timedelta(days=7),
            )
        )
    # Con descuento queda abierto hasta que Administración emita la nota de crédito.
    x.estado = "DECIDIDO" if x.descuento else "CERRADO"
    if x.descuento:
        avisar(
            db, "ADMINISTRACION", f"{x.codigo}: emitir nota de crédito", f"{x.cliente.nombre} · S/ {x.descuento:,.2f}", "facturacion", "aviso", excepto=yo.id
        )
    auditar(db, yo.id, "Decidió el reclamo", "reclamo", x.codigo, decision=d.decision, descuento=str(d.descuento))
    return _ver_reclamo(x)


# ---------- lavado ----------
class LavadoNuevo(BaseModel):
    producto_id: int
    kg: Decimal = Field(gt=0)
    motivo: str = Field(min_length=3, max_length=120)


class LavadoRetorno(BaseModel):
    kg: Decimal = Field(ge=0)


@r.get("/lavados")
def lavados(db: Db, yo: Actor = con("reclamos.ver")):
    return [
        fila(x, producto=x.producto.nombre, recuperado_pct=round(float(x.kg_retorno / x.kg * 100), 1) if x.kg_retorno is not None else None)
        for x in db.scalars(select(Lavado).order_by(Lavado.retorno.is_not(None), Lavado.id.desc()).limit(60))
    ]


@r.post("/lavados")
def enviar_lavado(d: LavadoNuevo, db: Db, yo: Actor = con("mantenimiento.editar")):
    """Sale del kárdex del recuperable o materia prima elegida y se sigue hasta que vuelve."""
    p = buscar(db, Producto, d.producto_id, "El producto")
    cantidad = d.kg / p.kg_por_unidad
    regla(stock(db, p.id) >= cantidad, f"Solo hay {num(stock(db, p.id))} {p.unidad.lower()} de {p.nombre}")
    x = Lavado(**d.model_dump(), salida=hoy(), retorno_estimado=hoy() + timedelta(days=7))
    db.add(x)
    db.flush()
    for e, cant in repartir_peps(db, p.id, cantidad):
        mover(db, e.lote, e.almacen_id, "SALIDA", -cant, f"Lavado {x.id}", yo.id)
    auditar(db, yo.id, "Envió a lavado", "lavado", str(x.id), producto=p.nombre, kg=str(d.kg))
    return fila(x)


@r.post("/lavados/{id_}/retorno")
def retorno_lavado(id_: int, d: LavadoRetorno, db: Db, yo: Actor = con("mantenimiento.editar")):
    x = bloquear(db, Lavado, id_, "El envío")
    regla(not x.retorno, "El envío ya volvió")
    regla(d.kg <= x.kg, "No puede volver más de lo que salió")
    x.retorno, x.kg_retorno = hoy(), d.kg
    if d.kg:
        lote = Lote(codigo=codigo_lote(db, x.producto, hoy()), producto_id=x.producto_id, fecha=hoy(), costo=x.producto.ultimo_costo)
        db.add(lote)
        db.flush()
        mover(db, lote, almacen(db, "PLANTA_MP").id, "INGRESO", d.kg / x.producto.kg_por_unidad, f"Retorno de lavado {x.id}", yo.id)
    auditar(db, yo.id, "Registró el retorno de lavado", "lavado", str(x.id), kg=str(d.kg))
    return fila(x)


# ---------- mantenimiento ----------
class MantenimientoDatos(BaseModel):
    nombre: str = Field(min_length=3, max_length=120)
    tipo: Literal["PREVENTIVO", "CALIBRACION", "LABORATORIO"]
    responsable: str | None = Field(None, max_length=80)
    frecuencia_dias: int = Field(ge=1, le=1825)
    proximo: date


class MantenimientoHecho(BaseModel):
    fecha: date
    nota: str | None = None


@r.get("/mantenimientos")
def mantenimientos(db: Db, yo: Actor = con("mantenimiento.ver")):
    return [fila(m, dias=(m.proximo - hoy()).days) for m in db.scalars(select(Mantenimiento).order_by(Mantenimiento.proximo))]


@r.post("/mantenimientos")
def crear_mantenimiento(d: MantenimientoDatos, db: Db, yo: Actor = con("mantenimiento.editar")):
    m = Mantenimiento(**d.model_dump())
    db.add(m)
    db.flush()
    auditar(db, yo.id, "Programó mantenimiento", "mantenimiento", m.nombre[:60])
    return fila(m)


@r.post("/mantenimientos/{id_}/hecho")
def mantenimiento_hecho(id_: int, d: MantenimientoHecho, db: Db, yo: Actor = con("mantenimiento.editar")):
    m = bloquear(db, Mantenimiento, id_, "El mantenimiento")
    regla(d.fecha <= hoy(), "La fecha es futura")
    m.ultimo, m.nota, m.proximo = d.fecha, d.nota, d.fecha + timedelta(days=m.frecuencia_dias)
    auditar(db, yo.id, "Registró mantenimiento", "mantenimiento", m.nombre[:60], fecha=str(d.fecha), nota=d.nota)
    return fila(m)
