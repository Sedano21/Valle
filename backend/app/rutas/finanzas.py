"""Bancos, cobranzas, planilla de pagos, caja chica, cierre contable, trámites y tablero gerencial."""

import zipfile
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Literal

from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..db import Db, ahora, dinero, fila, hoy
from ..modelos import (
    Aplicacion,
    Archivo,
    CajaChica,
    Cliente,
    Comprobante,
    ComprobanteItem,
    CuentaBancaria,
    CuentaPagar,
    Detraccion,
    FacturaCompra,
    MovimientoBanco,
    Obligacion,
    OrdenCompra,
    Pago,
    PlanillaPago,
    Prestamo,
    Proveedor,
    Tramite,
)
from ..seguridad import Actor, con
from ..servicios.comunes import (
    XLSX,
    auditar,
    avisar,
    bloquear,
    buscar,
    config,
    descarga,
    leer_subida,
    regla,
    ruta_archivo,
)
from ..servicios.excel import leer_tabla, libro, texto
from ..servicios.facturacion import ANULADOS, actualizar_pedidos
from ..servicios.pdf import documento, soles
from .maestros import _fecha
from .personal import calcular_planilla, hoja_planilla

r = APIRouter(tags=["finanzas"])
COBRABLES = ("FACTURA", "BOLETA", "ND", "NOTA_PEDIDO")


def saldos(db) -> list[dict]:
    movs = dict(db.execute(select(MovimientoBanco.cuenta_id, func.sum(MovimientoBanco.monto)).group_by(MovimientoBanco.cuenta_id)).all())
    return [
        fila(c, saldo=c.saldo_inicial + movs.get(c.id, Decimal(0)))
        for c in db.scalars(select(CuentaBancaria).where(CuentaBancaria.activa).order_by(CuentaBancaria.id))
    ]


def caja_soles(db) -> float:
    """Efectivo disponible: cuentas en soles, sin la de detracciones, que solo sirve para impuestos."""
    return sum(c["saldo"] for c in saldos(db) if c["moneda"] == "PEN" and not c["es_detraccion"])


# ---------- cuentas y movimientos ----------
class CuentaDatos(BaseModel):
    nombre: str = Field(min_length=3, max_length=80)
    moneda: Literal["PEN", "USD"] = "PEN"
    saldo_inicial: Decimal = Decimal(0)
    es_detraccion: bool = False


@r.get("/cuentas")
def cuentas(db: Db, yo: Actor = con("cobranzas.ver")):
    return saldos(db)


@r.post("/cuentas")
def crear_cuenta(d: CuentaDatos, db: Db, yo: Actor = con("cobranzas.editar")):
    regla(not db.scalar(select(CuentaBancaria).where(CuentaBancaria.nombre == d.nombre)), "Ya existe una cuenta con ese nombre")
    c = CuentaBancaria(**d.model_dump())
    db.add(c)
    db.flush()
    auditar(db, yo.id, "Creó la cuenta", "cuenta", c.nombre[:60], saldo_inicial=str(d.saldo_inicial))
    return fila(c)


class MovimientoDatos(BaseModel):
    cuenta_id: int
    fecha: date
    monto: Decimal
    descripcion: str = Field(min_length=3, max_length=200)
    operacion: str | None = Field(None, max_length=40)


def _movimiento(db, **k) -> MovimientoBanco:
    m = MovimientoBanco(**k, por_aplicar=max(Decimal(0), k["monto"]))
    db.add(m)
    return m


@r.get("/movimientos")
def movimientos(db: Db, cuenta_id: int | None = None, por_aplicar: bool = False, yo: Actor = con("cobranzas.ver")):
    q = select(MovimientoBanco).order_by(MovimientoBanco.fecha.desc(), MovimientoBanco.id.desc()).limit(200)
    if cuenta_id:
        q = q.where(MovimientoBanco.cuenta_id == cuenta_id)
    if por_aplicar:
        q = q.where(MovimientoBanco.por_aplicar > 0)
    return [fila(m, cuenta=m.cuenta.nombre, moneda=m.cuenta.moneda, cliente=m.cliente.nombre if m.cliente else None) for m in db.scalars(q)]


@r.post("/movimientos")
def crear_movimiento(d: MovimientoDatos, db: Db, yo: Actor = con("cobranzas.editar")):
    regla(d.monto != 0 and d.fecha <= hoy(), "Revisa el monto y la fecha")
    c = buscar(db, CuentaBancaria, d.cuenta_id, "La cuenta")
    m = _movimiento(db, **d.model_dump())
    db.flush()
    auditar(db, yo.id, "Registró un movimiento en", "cuenta", c.nombre[:60], monto=str(d.monto), descripcion=d.descripcion)
    return fila(m)


@r.post("/movimientos/importar/{cuenta_id}")
def importar_movimientos(cuenta_id: int, archivo: UploadFile, db: Db, yo: Actor = con("cobranzas.editar")):
    """Excel o CSV del banco con columnas fecha, descripcion, operacion y monto (o cargo y abono)."""
    c = bloquear(db, CuentaBancaria, cuenta_id, "La cuenta")
    filas = leer_tabla(leer_subida(archivo, {".xlsx", ".csv"}), archivo.filename)

    def campo(f: dict, *nombres: str) -> str:
        return next((f[k] for k in f for n in nombres if k.startswith(n) and f[k] not in (None, "")), "")

    def numero(v) -> Decimal:
        try:
            return Decimal(texto(v).replace("S/", "").replace(",", "").strip() or "0")
        except InvalidOperation:
            return Decimal(0)

    nuevos, repetidos, errores = 0, 0, []
    for n, f in enumerate(filas, 2):
        dia = _fecha(campo(f, "fecha"))
        monto = numero(campo(f, "monto", "importe")) or numero(campo(f, "abono")) - abs(numero(campo(f, "cargo")))
        if not dia or not monto:
            errores.append({"fila": n, "error": "falta fecha o monto"})
            continue
        desc = texto(campo(f, "descrip", "concepto", "glosa", "movimiento")) or "Movimiento importado"
        op = texto(campo(f, "operaci", "nro", "número", "numero", "referencia"))[:40] or None
        igual = db.scalar(
            select(MovimientoBanco.id)
            .where(
                MovimientoBanco.cuenta_id == c.id,
                MovimientoBanco.fecha == dia,
                MovimientoBanco.monto == dinero(monto),
                MovimientoBanco.operacion == op if op else MovimientoBanco.descripcion == desc[:200],
            )
            .limit(1)
        )
        if igual:
            repetidos += 1
            continue
        _movimiento(db, cuenta_id=c.id, fecha=dia, monto=dinero(monto), descripcion=desc[:200], operacion=op)
        db.flush()
        nuevos += 1
    auditar(db, yo.id, "Importó movimientos en", "cuenta", c.nombre[:60], nuevos=nuevos, repetidos=repetidos)
    return {"creados": nuevos, "repetidos": repetidos, "errores": errores}


# ---------- cuentas por cobrar ----------
@r.get("/cuentas-cobrar")
def cuentas_cobrar(db: Db, yo: Actor = con("cobranzas.ver")):
    docs = list(
        db.scalars(
            select(Comprobante).where(Comprobante.tipo.in_(COBRABLES), Comprobante.saldo > 0, Comprobante.estado.not_in(ANULADOS)).order_by(Comprobante.vence)
        )
    )
    tramos = {"por_vencer": 0.0, "d1_30": 0.0, "d31_60": 0.0, "d61_90": 0.0, "d90": 0.0}
    salida = []
    for c in docs:
        # Con portal, el plazo recién corre desde la aprobación.
        en_portal = c.portal_estado and c.portal_estado != "APROBADO"
        atraso = 0 if en_portal or not c.vence else max(0, (hoy() - c.vence).days)
        tramos["por_vencer" if not atraso else "d1_30" if atraso <= 30 else "d31_60" if atraso <= 60 else "d61_90" if atraso <= 90 else "d90"] += float(c.saldo)
        salida.append(
            fila(
                c,
                codigo=c.codigo,
                cliente=c.cliente.nombre,
                telefono=c.cliente.telefono,
                gestor=c.cliente.gestor,
                atraso=atraso,
                en_portal=bool(en_portal),
                parcial=c.saldo < c.total,
            )
        )
    return {"documentos": salida, "tramos": tramos, "total": float(sum((c.saldo for c in docs), Decimal(0)))}


class AplicacionDatos(BaseModel):
    comprobante_id: int
    monto: Decimal = Field(gt=0)


class Conciliacion(BaseModel):
    cliente_id: int
    aplicaciones: list[AplicacionDatos] = []


@r.post("/movimientos/{id_}/conciliar")
def conciliar(id_: int, d: Conciliacion, db: Db, yo: Actor = con("cobranzas.editar")):
    """Reparte un abono entre comprobantes. Lo que sobra queda como saldo a favor del cliente."""
    m = bloquear(db, MovimientoBanco, id_, "El abono")
    cliente = buscar(db, Cliente, d.cliente_id, "El cliente")
    regla(m.monto > 0 and m.por_aplicar > 0, "El abono ya está aplicado")
    regla(m.cuenta.moneda == "PEN", "Los abonos en dólares se aplican después de convertirlos a soles")
    regla(m.cliente_id in (None, cliente.id), "Parte de este abono ya se aplicó a otro cliente")
    regla(sum(a.monto for a in d.aplicaciones) <= m.por_aplicar, f"El abono solo tiene S/ {m.por_aplicar:,.2f} por aplicar")
    m.cliente_id, hechos = cliente.id, []
    for a in sorted(d.aplicaciones, key=lambda x: x.comprobante_id):
        c = bloquear(db, Comprobante, a.comprobante_id, "El comprobante")
        regla(c.cliente_id == cliente.id and c.tipo in COBRABLES and c.estado not in ANULADOS, f"{c.codigo} no se puede cobrar a este cliente")
        regla(a.monto <= c.saldo, f"{c.codigo} solo debe S/ {c.saldo:,.2f}")
        c.saldo -= a.monto
        m.por_aplicar -= a.monto
        db.add(Aplicacion(movimiento_id=m.id, comprobante_id=c.id, monto=a.monto))
        actualizar_pedidos(db, c)
        hechos.append({"documento": c.codigo, "aplicado": float(a.monto), "saldo": float(c.saldo)})
    auditar(db, yo.id, "Concilió un abono de", "cliente", cliente.nombre[:60], abono=m.id, aplicaciones=hechos)
    return {"aplicaciones": hechos, "por_aplicar": float(m.por_aplicar)}


@r.get("/recordatorio/{cliente_id}")
def recordatorio(cliente_id: int, db: Db, yo: Actor = con("cobranzas.ver")):
    c = buscar(db, Cliente, cliente_id, "El cliente")
    docs = [x for x in cuentas_cobrar(db, yo)["documentos"] if x["cliente_id"] == c.id and x["atraso"] > 0]
    regla(docs, "Este cliente no tiene comprobantes vencidos")
    lineas = [f"• {x['codigo']}: S/ {x['saldo']:,.2f}, venció el {date.fromisoformat(x['vence']):%d/%m/%Y}" for x in docs]
    mensaje = "\n".join(
        [
            f"Estimados {c.nombre}:",
            "Les recordamos los siguientes comprobantes pendientes de pago:",
            *lineas,
            f"Total: S/ {sum(x['saldo'] for x in docs):,.2f}",
            "Si ya realizaron el depósito, por favor envíennos el voucher.",
            config(db, "empresa")["razon_social"],
        ]
    )
    return {"mensaje": mensaje, "telefono": c.telefono, "correo": c.correo}


# ---------- detracciones y retenciones ----------
class DetraccionNueva(BaseModel):
    comprobante_id: int
    tipo: Literal["DETRACCION", "RETENCION"]
    monto: Decimal = Field(gt=0)


class Constancia(BaseModel):
    constancia: str = Field(min_length=3, max_length=40)
    fecha: date


@r.get("/detracciones")
def detracciones(db: Db, yo: Actor = con("cobranzas.ver")):
    q = select(Detraccion).order_by(Detraccion.estado, Detraccion.id.desc()).limit(200)
    return [fila(d, comprobante=d.comprobante.codigo, cliente=d.comprobante.cliente.nombre) for d in db.scalars(q)]


@r.post("/detracciones")
def crear_detraccion(d: DetraccionNueva, db: Db, yo: Actor = con("cobranzas.editar")):
    c = bloquear(db, Comprobante, d.comprobante_id, "El comprobante")
    regla(c.tipo in ("FACTURA", "BOLETA") and c.estado not in ANULADOS, "Elige una factura vigente")
    otras = Decimal(db.scalar(select(func.coalesce(func.sum(Detraccion.monto), 0)).where(Detraccion.comprobante_id == c.id, Detraccion.estado == "PENDIENTE")))
    regla(d.monto + otras <= c.saldo, f"{c.codigo} solo debe S/ {c.saldo - otras:,.2f}")
    x = Detraccion(**d.model_dump())
    db.add(x)
    db.flush()
    auditar(db, yo.id, f"Registró {d.tipo.lower()} de", "comprobante", c.codigo, monto=str(d.monto))
    return fila(x)


@r.post("/detracciones/{id_}/regularizar")
def regularizar(id_: int, d: Constancia, db: Db, yo: Actor = con("cobranzas.editar")):
    """La detracción entra a la cuenta del Banco de la Nación; la retención queda como crédito tributario."""
    x = bloquear(db, Detraccion, id_, "El registro")
    regla(x.estado == "PENDIENTE", "Ya está regularizada")
    c = bloquear(db, Comprobante, x.comprobante_id)
    regla(x.monto <= c.saldo, f"{c.codigo} solo debe S/ {c.saldo:,.2f}")
    if x.tipo == "DETRACCION":
        bn = db.scalar(select(CuentaBancaria).where(CuentaBancaria.es_detraccion, CuentaBancaria.activa))
        regla(bn, "Primero registra la cuenta de detracciones del Banco de la Nación")
        db.add(
            MovimientoBanco(
                cuenta_id=bn.id,
                fecha=d.fecha,
                monto=x.monto,
                descripcion=f"Detracción {c.codigo}",
                operacion=d.constancia,
                por_aplicar=0,
                cliente_id=c.cliente_id,
            )
        )
    c.saldo -= x.monto
    x.estado, x.constancia, x.fecha = "REGULARIZADA", d.constancia, d.fecha
    actualizar_pedidos(db, c)
    auditar(db, yo.id, f"Regularizó {x.tipo.lower()} de", "comprobante", c.codigo, constancia=d.constancia)
    return fila(x)


# ---------- planilla de pagos ----------
PRIORIDAD = {1: "SUNAT", 2: "Planilla", 3: "Préstamos", 4: "Proveedores"}


def semana_actual() -> str:
    a, s, _ = hoy().isocalendar()
    return f"{a}-S{s:02d}"


def _ver_planilla(db, p: PlanillaPago, yo: Actor) -> dict:
    pagos = list(p.pagos)
    if not yo.roles & {"GERENCIA", "ADMINISTRACION"}:
        pagos = [x for x in pagos if x.categoria == "LABORATORIO"]
    return fila(
        p,
        pagos=[fila(x, cuenta=x.cuenta.nombre if x.cuenta else None) for x in pagos],
        total_propuesto=sum((x.propuesto for x in pagos), Decimal(0)),
        total_aprobado=sum((x.aprobado if x.aprobado is not None else x.propuesto for x in pagos), Decimal(0)),
    )


@r.get("/planillas-pago")
def planillas(db: Db, yo: Actor = con("pagos.ver")):
    q = select(PlanillaPago).order_by(PlanillaPago.semana.desc()).limit(20)
    completo = bool(yo.roles & {"GERENCIA", "ADMINISTRACION"})
    return {"planillas": [_ver_planilla(db, p, yo) for p in db.scalars(q)], "semana": semana_actual(), "caja": caja_soles(db) if completo else None}


@r.post("/planillas-pago")
def crear_planilla(db: Db, yo: Actor = con("pagos.proponer")):
    """Propone la semana con lo que vence en 10 días, en orden: SUNAT, planilla, préstamos y proveedores."""
    s, limite = semana_actual(), hoy() + timedelta(days=10)
    regla(not db.scalar(select(PlanillaPago).where(PlanillaPago.semana == s)), "La planilla de esta semana ya existe")
    regla(not db.scalar(select(PlanillaPago).where(PlanillaPago.estado != "PAGADA")), "Cierra primero la planilla anterior")
    p = PlanillaPago(semana=s)
    for o in db.scalars(select(Obligacion).where(~Obligacion.pagado, Obligacion.monto > 0, Obligacion.vence <= limite).order_by(Obligacion.vence)):
        p.pagos.append(Pago(prioridad=1, beneficiario=f"SUNAT · {o.nombre} {o.periodo}", categoria="SUNAT", propuesto=o.monto, obligacion_id=o.id))
    _sueldos(db, p)
    for x in db.scalars(select(Prestamo).where(Prestamo.cuotas_pagadas < Prestamo.cuotas_total, Prestamo.proximo_vencimiento <= limite)):
        p.pagos.append(
            Pago(
                prioridad=3,
                beneficiario=f"{x.entidad} · cuota {x.cuotas_pagadas + 1}/{x.cuotas_total}",
                categoria="PRESTAMO",
                propuesto=x.cuota,
                prestamo_id=x.id,
            )
        )
    for c in db.scalars(select(CuentaPagar).where(CuentaPagar.saldo > 0, CuentaPagar.vence <= limite).order_by(CuentaPagar.vence)):
        p.pagos.append(
            Pago(prioridad=4, beneficiario=f"{c.proveedor.nombre} · {c.documento}"[:160], categoria=c.categoria, propuesto=c.saldo, cuenta_pagar_id=c.id)
        )
    db.add(p)
    db.flush()
    db.refresh(p)
    auditar(db, yo.id, "Armó la planilla de pagos", "planilla_pago", s, pagos=len(p.pagos))
    return _ver_planilla(db, p, yo)


def _sueldos(db, p: PlanillaPago) -> None:
    """Los sueldos se pagan del 5 al 9: se propone el mes anterior desde fin de mes hasta el día 9, una sola vez."""
    dia = hoy()
    if 9 < dia.day < 25:
        return
    primero = dia.replace(day=1)
    ini = primero if dia.day >= 25 else (primero - timedelta(days=1)).replace(day=1)
    nombre = f"Sueldos {ini:%Y-%m}"
    neto = calcular_planilla(db, ini)["totales"]["neto"]
    if neto > 0 and not db.scalar(select(Pago.id).where(Pago.beneficiario == nombre, Pago.aprobado.is_(None) | (Pago.aprobado > 0))):
        p.pagos.append(Pago(prioridad=2, beneficiario=nombre, categoria="PLANILLA", propuesto=dinero(Decimal(str(neto)))))


class PagoNuevo(BaseModel):
    prioridad: Literal[1, 2, 3, 4]
    beneficiario: str = Field(min_length=3, max_length=160)
    propuesto: Decimal = Field(gt=0)
    cuenta_id: int | None = None
    categoria: Literal["SUNAT", "PLANILLA", "PRESTAMO", "PROVEEDOR", "LABORATORIO", "FLETE"] = "PROVEEDOR"
    cuenta_pagar_id: int | None = None


class PagoCambio(BaseModel):
    propuesto: Decimal | None = Field(None, gt=0)
    cuenta_id: int | None = None


def _planilla_en(db, id_: int, estado: str, mensaje: str) -> PlanillaPago:
    p = bloquear(db, PlanillaPago, id_, "La planilla")
    regla(p.estado == estado, mensaje)
    return p


def _tope_cuenta(db, cuenta_pagar_id: int | None, monto: Decimal) -> None:
    if cuenta_pagar_id:
        cp = buscar(db, CuentaPagar, cuenta_pagar_id, "La cuenta por pagar")
        regla(monto <= cp.saldo, f"El saldo de {cp.documento} es S/ {cp.saldo:,.2f}")


@r.post("/planillas-pago/{id_}/pagos")
def agregar_pago(id_: int, d: PagoNuevo, db: Db, yo: Actor = con("pagos.proponer")):
    p = _planilla_en(db, id_, "BORRADOR", "La planilla ya fue enviada a Gerencia")
    if d.cuenta_pagar_id:
        regla(all(x.cuenta_pagar_id != d.cuenta_pagar_id for x in p.pagos), "Esa cuenta ya está en la planilla")
        _tope_cuenta(db, d.cuenta_pagar_id, d.propuesto)
    db.add(Pago(planilla_id=p.id, **d.model_dump()))
    db.flush()
    db.refresh(p)
    return _ver_planilla(db, p, yo)


@r.patch("/pagos/{id_}")
def cambiar_pago(id_: int, d: PagoCambio, db: Db, yo: Actor = con("pagos.proponer")):
    x = buscar(db, Pago, id_, "El pago")
    p = bloquear(db, PlanillaPago, x.planilla_id)
    if d.propuesto:
        regla(p.estado == "BORRADOR", "La planilla ya fue enviada a Gerencia")
        _tope_cuenta(db, x.cuenta_pagar_id, d.propuesto)
        x.propuesto = d.propuesto
    if d.cuenta_id:
        regla(p.estado != "PAGADA", "La planilla ya se ejecutó")
        x.cuenta_id = buscar(db, CuentaBancaria, d.cuenta_id, "La cuenta").id
    db.flush()
    return _ver_planilla(db, p, yo)


@r.delete("/pagos/{id_}")
def quitar_pago(id_: int, db: Db, yo: Actor = con("pagos.proponer")):
    x = buscar(db, Pago, id_, "El pago")
    p = _planilla_en(db, x.planilla_id, "BORRADOR", "La planilla ya fue enviada a Gerencia")
    db.delete(x)
    db.flush()
    db.refresh(p)
    return _ver_planilla(db, p, yo)


@r.post("/planillas-pago/{id_}/proponer")
def proponer(id_: int, db: Db, yo: Actor = con("pagos.proponer")):
    p = _planilla_en(db, id_, "BORRADOR", "La planilla ya fue enviada")
    regla(p.pagos, "Agrega al menos un pago")
    regla(all(x.cuenta_id for x in p.pagos), "Elige la cuenta de cada pago")
    p.estado = "PROPUESTA"
    total = sum(x.propuesto for x in p.pagos)
    avisar(db, "GERENCIA", f"Planilla {p.semana} por aprobar", f"{len(p.pagos)} pagos · S/ {total:,.2f}", "pagos", "aviso", excepto=yo.id)
    auditar(db, yo.id, "Propuso la planilla de pagos", "planilla_pago", p.semana, total=str(total))
    return _ver_planilla(db, p, yo)


class Aprobacion(BaseModel):
    montos: dict[int, Decimal]  # pago -> monto aprobado; 0 lo posterga


@r.post("/planillas-pago/{id_}/aprobar")
def aprobar(id_: int, d: Aprobacion, db: Db, yo: Actor = con("pagos.aprobar")):
    p = _planilla_en(db, id_, "PROPUESTA", "La planilla no está esperando aprobación")
    for x in p.pagos:
        monto = dinero(d.montos.get(x.id, x.propuesto))
        regla(0 <= monto, "Los montos no pueden ser negativos")
        regla(not (x.prestamo_id or x.obligacion_id) or monto in (0, x.propuesto), f"{x.beneficiario}: se paga completo o se posterga")
        _tope_cuenta(db, x.cuenta_pagar_id, monto)
        x.aprobado = monto
    p.estado, p.aprobada_por_id, p.aprobada_en = "APROBADA", yo.id, ahora()
    total = sum(x.aprobado for x in p.pagos)
    regla(total > 0, "Aprueba al menos un pago")
    avisar(
        db,
        "ADMINISTRACION",
        f"Planilla {p.semana} aprobada",
        f"S/ {total:,.2f}. Ejecuta con el token y registra cada N.º de operación.",
        "pagos",
        "ok",
        excepto=yo.id,
    )
    auditar(
        db,
        yo.id,
        "Aprobó la planilla de pagos",
        "planilla_pago",
        p.semana,
        total=str(total),
        ajustes={x.beneficiario: str(x.aprobado) for x in p.pagos if x.aprobado != x.propuesto},
    )
    return _ver_planilla(db, p, yo)


class Ejecucion(BaseModel):
    operacion: str = Field(min_length=4, max_length=40, pattern=r"^[A-Za-z0-9-]+$")


@r.post("/pagos/{id_}/ejecutar")
def ejecutar(id_: int, d: Ejecucion, db: Db, yo: Actor = con("pagos.ejecutar")):
    """Registra un pago ya hecho en el banco. Sin número de operación no hay pago."""
    x = buscar(db, Pago, id_, "El pago")
    p = _planilla_en(db, x.planilla_id, "APROBADA", "La planilla no está aprobada")
    db.refresh(x)
    regla(not x.pagado_en, "Este pago ya está registrado")
    regla(x.aprobado, "Gerencia postergó este pago")
    regla(
        not db.scalar(select(Pago.id).where(Pago.cuenta_id == x.cuenta_id, Pago.operacion == d.operacion)),
        "Ese número de operación ya se usó en otro pago de la misma cuenta",
    )
    regla(x.cuenta.moneda == "PEN", "Elige una cuenta en soles")
    x.operacion, x.pagado_en = d.operacion, ahora()
    db.add(
        MovimientoBanco(cuenta_id=x.cuenta_id, fecha=hoy(), monto=-x.aprobado, descripcion=f"Pago {x.beneficiario}"[:200], operacion=d.operacion, por_aplicar=0)
    )
    if x.cuenta_pagar_id:
        cp = bloquear(db, CuentaPagar, x.cuenta_pagar_id)
        regla(x.aprobado <= cp.saldo, f"El saldo de {cp.documento} bajó a S/ {cp.saldo:,.2f}")
        cp.saldo -= x.aprobado
    if x.obligacion_id:
        db.get(Obligacion, x.obligacion_id).pagado = True
    if x.prestamo_id:
        pr = bloquear(db, Prestamo, x.prestamo_id)
        pr.cuotas_pagadas += 1
        v = pr.proximo_vencimiento
        a, m = (v.year + 1, 1) if v.month == 12 else (v.year, v.month + 1)
        pr.proximo_vencimiento = date(a, m, min(v.day, monthrange(a, m)[1]))
    auditar(db, yo.id, "Ejecutó un pago", "pago", d.operacion, beneficiario=x.beneficiario, monto=str(x.aprobado))
    db.flush()
    if all(y.pagado_en or not y.aprobado for y in p.pagos):
        p.estado = "PAGADA"
        avisar(db, "GERENCIA", f"Planilla {p.semana} ejecutada", "Todos los pagos tienen N.º de operación. Lista para auditar.", "pagos", "ok", excepto=yo.id)
    return _ver_planilla(db, p, yo)


@r.post("/pagos/{id_}/auditar")
def auditar_pago(id_: int, db: Db, yo: Actor = con("pagos.aprobar")):
    x = bloquear(db, Pago, id_, "El pago")
    regla(x.pagado_en, "El pago todavía no se ejecuta")
    x.auditado = True
    auditar(db, yo.id, "Auditó el pago", "pago", x.operacion, beneficiario=x.beneficiario)
    return _ver_planilla(db, x.planilla, yo)


class CuentaPagarNueva(BaseModel):
    proveedor_id: int
    documento: str = Field(min_length=2, max_length=60)
    fecha: date
    vence: date
    monto: Decimal = Field(gt=0)
    categoria: Literal["LABORATORIO", "FLETE", "PROVEEDOR"]


@r.get("/cuentas-pagar")
def cuentas_pagar(db: Db, yo: Actor = con("cobranzas.ver")):
    q = select(CuentaPagar).where(CuentaPagar.saldo > 0).order_by(CuentaPagar.vence)
    return [fila(c, proveedor=c.proveedor.nombre, dias=(c.vence - hoy()).days) for c in db.scalars(q)]


@r.post("/cuentas-pagar")
def crear_cuenta_pagar(d: CuentaPagarNueva, db: Db, yo: Actor = con("pagos.proponer")):
    """Servicios sin orden de compra de mercadería: laboratorios, fletes facturados y similares."""
    regla(d.vence >= d.fecha, "El vencimiento es anterior a la fecha")
    p = buscar(db, Proveedor, d.proveedor_id, "El proveedor")
    c = CuentaPagar(**d.model_dump(), saldo=d.monto)
    db.add(c)
    db.flush()
    auditar(db, yo.id, "Registró una cuenta por pagar", "proveedor", p.nombre[:60], documento=d.documento, monto=str(d.monto))
    return fila(c)


# ---------- préstamos y caja chica ----------
class PrestamoDatos(BaseModel):
    entidad: str = Field(min_length=2, max_length=80)
    cuota: Decimal = Field(gt=0)
    cuotas_total: int = Field(gt=0, le=480)
    cuotas_pagadas: int = Field(0, ge=0)
    proximo_vencimiento: date


def _ver_prestamo(p: Prestamo) -> dict:
    faltan = p.cuotas_total - p.cuotas_pagadas
    v, m = p.proximo_vencimiento, p.proximo_vencimiento.month - 1 + max(0, faltan - 1)
    return fila(p, faltan=faltan, pendiente=faltan * p.cuota, termina=f"{v.year + m // 12}-{m % 12 + 1:02d}")


@r.get("/prestamos")
def prestamos(db: Db, yo: Actor = con("cobranzas.ver")):
    return [_ver_prestamo(p) for p in db.scalars(select(Prestamo).order_by(Prestamo.proximo_vencimiento))]


@r.post("/prestamos")
def crear_prestamo(d: PrestamoDatos, db: Db, yo: Actor = con("cobranzas.editar")):
    regla(d.cuotas_pagadas < d.cuotas_total, "El préstamo ya estaría pagado")
    p = Prestamo(**d.model_dump())
    db.add(p)
    db.flush()
    auditar(db, yo.id, "Registró un préstamo", "prestamo", p.entidad[:60], cuota=str(d.cuota))
    return _ver_prestamo(p)


class CajaNueva(BaseModel):
    fecha: date
    concepto: str = Field(min_length=3, max_length=160)
    categoria: Literal["FLETE_INTERNO", "OTROS", "REPOSICION"]
    monto: Decimal = Field(gt=0)


@r.get("/caja-chica")
def caja_chica(db: Db, yo: Actor = con("cobranzas.ver")):
    q = select(CajaChica).order_by(CajaChica.fecha.desc(), CajaChica.id.desc()).limit(150)
    return {"movimientos": [fila(x) for x in db.scalars(q)], "saldo": float(db.scalar(select(func.coalesce(func.sum(CajaChica.monto), 0))))}


@r.post("/caja-chica")
def registrar_caja(d: CajaNueva, db: Db, yo: Actor = con("cobranzas.editar")):
    signo = 1 if d.categoria == "REPOSICION" else -1
    x = CajaChica(**d.model_dump(exclude={"monto"}), monto=signo * d.monto, usuario_id=yo.id)
    db.add(x)
    db.flush()
    auditar(db, yo.id, "Registró caja chica", "caja", d.categoria, concepto=d.concepto, monto=str(x.monto))
    return fila(x)


# ---------- cierre contable ----------
class ObligacionDatos(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    periodo: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    vence: date
    monto: Decimal | None = Field(None, ge=0)


@r.get("/obligaciones")
def obligaciones(db: Db, yo: Actor = con("contabilidad.ver")):
    q = select(Obligacion).where((Obligacion.vence >= hoy() - timedelta(days=60)) | ~Obligacion.pagado).order_by(Obligacion.vence)
    return [fila(o, dias=(o.vence - hoy()).days) for o in db.scalars(q)]


@r.post("/obligaciones")
def crear_obligacion(d: ObligacionDatos, db: Db, yo: Actor = con("contabilidad.editar")):
    o = Obligacion(**d.model_dump())
    db.add(o)
    db.flush()
    auditar(db, yo.id, "Registró una obligación tributaria", "obligacion", f"{o.nombre} {o.periodo}"[:60], vence=str(o.vence))
    return fila(o)


@r.put("/obligaciones/{id_}")
def editar_obligacion(id_: int, d: ObligacionDatos, db: Db, yo: Actor = con("contabilidad.editar")):
    o = bloquear(db, Obligacion, id_, "La obligación")
    regla(not o.pagado, "La obligación ya está pagada")
    for k, v in d.model_dump().items():
        setattr(o, k, v)
    auditar(db, yo.id, "Editó una obligación tributaria", "obligacion", f"{o.nombre} {o.periodo}"[:60], monto=str(o.monto))
    return fila(o)


def _mes(periodo: str) -> tuple[date, date]:
    try:
        a, m = map(int, periodo.split("-"))
        return date(a, m, 1), date(a, m, monthrange(a, m)[1])
    except ValueError as e:
        raise HTTPException(422, "El periodo debe tener la forma 2026-12") from e


COD_SUNAT = {"FACTURA": "01", "BOLETA": "03", "NC": "07", "ND": "08"}


def _ventas(db, ini: date, fin: date) -> list[list]:
    q = (
        select(Comprobante)
        .where(
            Comprobante.fecha.between(ini, fin),
            Comprobante.tipo != "NOTA_PEDIDO",
            Comprobante.estado != "RECHAZADA",
            Comprobante.motivo.is_distinct_from("SALDO_INICIAL"),
        )
        .order_by(Comprobante.fecha, Comprobante.id)
    )
    filas = []
    for c in db.scalars(q):
        s = Decimal(0) if c.estado == "ANULADA" else Decimal(-1) if c.tipo == "NC" else Decimal(1)
        filas.append(
            [
                c.fecha,
                c.vence,
                COD_SUNAT[c.tipo],
                c.serie,
                c.numero,
                "6" if len(c.cliente.documento) == 11 else "1",
                c.cliente.documento,
                c.cliente.nombre,
                float(s * c.gravado),
                float(s * c.exonerado),
                float(s * c.igv),
                float(s * c.total),
                c.referencia.codigo if c.referencia else None,
                c.estado,
            ]
        )
    return filas


def _compras(db, ini: date, fin: date) -> tuple[list[list], list[FacturaCompra]]:
    fs = list(db.scalars(select(FacturaCompra).join(OrdenCompra).where(FacturaCompra.fecha.between(ini, fin)).order_by(FacturaCompra.fecha)))
    return [
        [
            f.fecha,
            "01",
            f.numero,
            "6" if len(f.oc.proveedor.documento) == 11 else "1",
            f.oc.proveedor.documento,
            f.oc.proveedor.nombre,
            float(f.base if f.igv else 0),
            float(0 if f.igv else f.base),
            float(f.igv),
            float(f.total),
            f.oc.codigo,
            f.producto_facturado,
            "Validada" if f.validada else "Observada",
        ]
        for f in fs
    ], fs


@r.get("/cierre/{periodo}")
def cierre(periodo: str, db: Db, yo: Actor = con("contabilidad.ver")):
    ini, fin = _mes(periodo)
    v, (c, fs) = _ventas(db, ini, fin), _compras(db, ini, fin)
    escaneadas = {a for a in db.scalars(select(Archivo.entidad_id).where(Archivo.entidad == "factura_compra", Archivo.entidad_id.in_([f.id for f in fs])))}
    clave = ini.year * 100 + ini.month
    estados = list(db.scalars(select(Archivo).where(Archivo.entidad == "estado_cuenta", Archivo.entidad_id == clave)))
    return {
        "periodo": periodo,
        "clave_estados": clave,
        "ventas": len(v),
        "ventas_total": sum(x[11] for x in v),
        "compras": len(c),
        "compras_total": sum(x[9] for x in c),
        "igv_ventas": sum(x[10] for x in v),
        "igv_compras": sum(x[8] for x in c),
        "sin_escanear": [{"id": f.id, "numero": f.numero, "proveedor": f.oc.proveedor.nombre} for f in fs if f.id not in escaneadas],
        "estados_cuenta": [fila(a, "ruta") for a in estados],
        "cuentas": len(saldos(db)),
    }


@r.get("/cierre/{periodo}/paquete")
def paquete(periodo: str, db: Db, yo: Actor = con("contabilidad.ver")):
    """ZIP para la contadora: registros de ventas y compras, planilla, facturas escaneadas y estados de cuenta."""
    ini, fin = _mes(periodo)
    v, (c, fs) = _ventas(db, ini, fin), _compras(db, ini, fin)
    excel = libro(
        [
            (
                "Ventas",
                [
                    "Fecha emisión",
                    "Fecha vencimiento",
                    "Tipo",
                    "Serie",
                    "Número",
                    "Tipo doc.",
                    "RUC/DNI",
                    "Cliente",
                    "Base gravada",
                    "Exonerado",
                    "IGV",
                    "Total",
                    "Doc. que modifica",
                    "Estado",
                ],
                v,
            ),
            (
                "Compras",
                [
                    "Fecha emisión",
                    "Tipo",
                    "Número",
                    "Tipo doc.",
                    "RUC/DNI",
                    "Proveedor",
                    "Base gravada",
                    "No gravado",
                    "IGV",
                    "Total",
                    "OC",
                    "Producto en factura",
                    "Validación",
                ],
                c,
            ),
            ("Planilla", *hoja_planilla(calcular_planilla(db, ini)["filas"])),
        ]
    )
    salida = BytesIO()
    with zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"registros-{periodo}.xlsx", excel)
        grupos = [("compras-escaneadas", "factura_compra", [f.id for f in fs]), ("estados-de-cuenta", "estado_cuenta", [ini.year * 100 + ini.month])]
        for carpeta, entidad, ids in grupos:
            for a in db.scalars(select(Archivo).where(Archivo.entidad == entidad, Archivo.entidad_id.in_(ids))):
                if ruta_archivo(a).exists():
                    z.write(ruta_archivo(a), f"{carpeta}/{a.id}-{a.nombre}")
    auditar(db, yo.id, "Descargó el paquete contable", "cierre", periodo)
    return descarga(salida.getvalue(), f"cierre-{periodo}.zip", "application/zip")


@r.get("/cierre/{periodo}/excel")
def ventas_excel(periodo: str, db: Db, yo: Actor = con("contabilidad.ver")):
    ini, fin = _mes(periodo)
    datos = libro(
        [
            (
                "Ventas",
                ["Fecha", "Vence", "Tipo", "Serie", "Número", "Tipo doc.", "RUC/DNI", "Cliente", "Gravado", "Exonerado", "IGV", "Total", "Modifica", "Estado"],
                _ventas(db, ini, fin),
            )
        ]
    )
    return descarga(datos, f"ventas-{periodo}.xlsx", XLSX)


# ---------- trámites ----------
class TramiteDatos(BaseModel):
    nombre: str = Field(min_length=3, max_length=160)
    entidad: str = Field(min_length=2, max_length=80)
    tipo: Literal["ALQUILER", "BANCO", "SERVICIO", "RECLAMO", "CARTA"]
    vence: date | None = None
    requiere_firma: bool = False
    nota: str | None = None


@r.get("/tramites")
def tramites(db: Db, yo: Actor = con("tramites.ver")):
    q = select(Tramite).order_by(Tramite.estado, Tramite.vence.nulls_last(), Tramite.id.desc()).limit(200)
    return [fila(t, dias=(t.vence - hoy()).days if t.vence else None, antiguedad=(ahora() - t.creado_en).days) for t in db.scalars(q)]


@r.post("/tramites")
def crear_tramite(d: TramiteDatos, db: Db, yo: Actor = con("tramites.editar")):
    t = Tramite(**d.model_dump())
    db.add(t)
    db.flush()
    if t.requiere_firma:
        avisar(db, "GERENCIA", f"Por firmar: {t.nombre}", t.entidad, "tramites", "aviso", excepto=yo.id)
    auditar(db, yo.id, "Registró un trámite", "tramite", t.nombre[:60])
    return fila(t)


@r.post("/tramites/{id_}/firmar")
def firmar_tramite(id_: int, db: Db, yo: Actor = con("tramites.firmar")):
    t = bloquear(db, Tramite, id_, "El trámite")
    regla(t.requiere_firma and not t.firmado_en, "El trámite no espera firma")
    t.firmado_por_id, t.firmado_en = yo.id, ahora()
    avisar(db, "ADMINISTRACION", f"Firmado: {t.nombre}", "Ya se puede enviar.", "tramites", "ok", excepto=yo.id)
    auditar(db, yo.id, "Firmó el trámite", "tramite", t.nombre[:60])
    return fila(t)


@r.post("/tramites/{id_}/cerrar")
def cerrar_tramite(id_: int, db: Db, yo: Actor = con("tramites.editar")):
    t = bloquear(db, Tramite, id_, "El trámite")
    regla(not t.requiere_firma or t.firmado_en, "Falta la firma de Gerencia")
    t.estado = "CERRADO"
    auditar(db, yo.id, "Cerró el trámite", "tramite", t.nombre[:60])
    return fila(t)


# ---------- tablero ----------
def _base(c) -> Decimal:
    return (c.gravado + c.exonerado) * (-1 if c.tipo == "NC" else 1)


def resumen_tablero(db, meses: int = 6) -> dict:
    primero, inicios = hoy().replace(day=1), []
    for n in range(meses - 1, -1, -1):
        m = primero.month - 1 - n
        inicios.append(date(primero.year + m // 12, m % 12 + 1, 1))
    vigentes = select(Comprobante).where(
        Comprobante.fecha >= inicios[0], Comprobante.estado.not_in(ANULADOS), Comprobante.motivo.is_distinct_from("SALDO_INICIAL")
    )
    docs = list(db.scalars(vigentes))
    cobros = list(db.execute(select(MovimientoBanco.fecha, Aplicacion.monto).join(Aplicacion).where(MovimientoBanco.fecha >= inicios[0])))
    serie = []
    for ini in inicios:
        delmes = [c for c in docs if (c.fecha.year, c.fecha.month) == (ini.year, ini.month)]
        ventas = sum((_base(c) for c in delmes), Decimal(0))
        costo = sum((i.costo or Decimal(0) for c in delmes for i in c.items), Decimal(0))
        serie.append(
            {
                "mes": f"{ini:%Y-%m}",
                "facturado": float(ventas),
                "margen_pct": round(float((ventas - costo) / ventas * 100), 1) if ventas > 0 else None,
                "cobrado": float(sum((m for f, m in cobros if (f.year, f.month) == (ini.year, ini.month)), Decimal(0))),
            }
        )
    ids = {c.id: c for c in docs}

    def agrupar(clave) -> list[dict]:
        g: dict[str, list[Decimal]] = {}
        q = select(ComprobanteItem).where(ComprobanteItem.comprobante_id.in_(list(ids)))
        for i in db.scalars(q):
            c = ids[i.comprobante_id]
            k = clave(i, c)
            if k:
                x = g.setdefault(k, [Decimal(0), Decimal(0)])
                x[0] += -i.subtotal if c.tipo == "NC" else i.subtotal
                x[1] += i.costo or 0
        return sorted(
            ({"nombre": k, "ventas": float(v), "margen_pct": round(float((v - co) / v * 100), 1) if v > 0 else None} for k, (v, co) in g.items()),
            key=lambda x: -x["ventas"],
        )[:12]

    fin = config(db, "finanzas")
    margen = serie[-1]["margen_pct"] or next((s["margen_pct"] for s in reversed(serie) if s["margen_pct"]), None)
    equilibrio = fin["gastos_fijos_mes"] / (margen / 100) if margen and margen > 0 and fin["gastos_fijos_mes"] else None
    pr = [_ver_prestamo(p) for p in db.scalars(select(Prestamo).where(Prestamo.cuotas_pagadas < Prestamo.cuotas_total))]
    return {
        "serie": serie,
        "productos": agrupar(lambda i, c: i.producto.nombre if i.producto else None),
        "clientes": agrupar(lambda i, c: c.cliente.nombre),
        "prestamos": pr,
        "cuota_mensual": sum(p["cuota"] for p in pr),
        "equilibrio": round(equilibrio, 2) if equilibrio else None,
        "meta": fin["meta_ventas_mes"] or None,
        "gastos_fijos": fin["gastos_fijos_mes"],
    }


@r.get("/tablero")
def tablero(db: Db, yo: Actor = con("tablero.ver")):
    return resumen_tablero(db)


@r.get("/tablero/pdf")
def tablero_pdf(db: Db, yo: Actor = con("tablero.ver")):
    t = resumen_tablero(db)
    actual = t["serie"][-1]

    def pct(v):
        return f"{v} %" if v is not None else "—"

    return descarga(
        documento(
            config(db, "empresa"),
            "Resumen gerencial",
            actual["mes"],
            [
                ("Facturado", soles(actual["facturado"])),
                ("Cobrado", soles(actual["cobrado"])),
                ("Margen bruto", pct(actual["margen_pct"])),
                ("Punto de equilibrio", soles(t["equilibrio"]) if t["equilibrio"] else "Falta configurar gastos fijos"),
                ("Meta del mes", soles(t["meta"]) if t["meta"] else "Sin definir"),
                ("Cuotas de préstamos", soles(t["cuota_mensual"])),
            ],
            [
                (["Mes", "Facturado", "Cobrado", "Margen"], [[s["mes"], soles(s["facturado"]), soles(s["cobrado"]), pct(s["margen_pct"])] for s in t["serie"]]),
                (["Producto", "Ventas", "Margen"], [[p["nombre"], soles(p["ventas"]), pct(p["margen_pct"])] for p in t["productos"]]),
                (["Cliente", "Ventas", "Margen"], [[p["nombre"], soles(p["ventas"]), pct(p["margen_pct"])] for p in t["clientes"]]),
                (["Préstamo", "Cuota", "Faltan", "Termina"], [[p["entidad"], soles(p["cuota"]), str(p["faltan"]), p["termina"]] for p in t["prestamos"]]),
            ],
            notas=["Ventas sin IGV. Productos y clientes acumulan los últimos seis meses."],
        ),
        f"resumen-{actual['mes']}.pdf",
    )
