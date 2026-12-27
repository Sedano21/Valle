"""Centro de alertas: se calcula en el momento con el estado real, según los permisos de cada persona."""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import LIMA, ahora, hoy
from ..modelos import (
    Almacen,
    Certificado,
    Cliente,
    Comprobante,
    Conteo,
    Contratacion,
    Cotizacion,
    Despacho,
    Empleado,
    Existencia,
    FacturaCompra,
    Fumigacion,
    Guia,
    Kardex,
    Lote,
    Mantenimiento,
    MovimientoBanco,
    Obligacion,
    OrdenProduccion,
    Pedido,
    Permiso,
    PlanillaPago,
    Prestamo,
    Recepcion,
    Reclamo,
    Requerimiento,
    Tramite,
)
from .almacen import niveles
from .comunes import config

ORDEN = {"critico": 0, "aviso": 1, "info": 2, "ok": 3}


SINGULAR = {
    "pedidos": "pedido", "pasaron": "pasó", "esperan": "espera", "listos": "listo", "guías": "guía", "despachos": "despacho", "comprobantes": "comprobante",
    "facturas": "factura", "observadas": "observada", "reclamos": "reclamo", "ingresos": "ingreso", "constancias": "constancia", "diferencias": "diferencia",
    "órdenes": "orden", "requerimientos": "requerimiento", "lotes": "lote", "permisos": "permiso", "solicitudes": "solicitud", "documentos": "documento",
    "pagos": "pago",
}  # fmt: skip


def concordar(titulo: str) -> str:
    """Convierte «1 pedidos esperan fecha» en «1 pedido espera fecha»."""
    return " ".join(SINGULAR.get(x, x) for x in titulo.split(" ")) if titulo.startswith("1 ") else titulo


def alertas_de(db: Session, yo) -> list[dict]:
    salida: list[dict] = []
    dia = hoy()

    def agregar(nivel: str, titulo: str, detalle: str, ruta: str) -> None:
        salida.append({"nivel": nivel, "titulo": concordar(titulo), "detalle": concordar(detalle), "ruta": ruta})

    def cuantos(q) -> int:
        return db.scalar(select(func.count()).select_from(q.subquery()))

    def nombres(lista, n=3) -> str:
        lista = list(lista)
        return ", ".join(lista[:n]) + (f" y {len(lista) - n} más" if len(lista) > n else "")

    if yo.roles == {"VENTAS_LIMA"}:
        _lima(db, dia, agregar)
        return salida

    # ---- pedidos y despacho ----
    if yo.puede("pedidos.ver"):
        abiertos = ["POR_CONFIRMAR", "PROGRAMADO", "EN_PRODUCCION", "LISTO"]
        ps = list(
            db.scalars(
                select(Pedido)
                .where(Pedido.modalidad == "PLANTA", Pedido.estado.in_(abiertos), Pedido.fecha_entrega <= dia + timedelta(days=1))
                .order_by(Pedido.fecha_entrega)
            )
        )
        tarde = [p for p in ps if p.fecha_entrega < dia]
        if tarde:
            agregar("critico", f"{len(tarde)} pedidos pasaron su fecha de entrega", nombres(f"{p.codigo} {p.cliente.nombre}" for p in tarde), "pedidos")
        pronto = [p for p in ps if p.fecha_entrega >= dia]
        if pronto:
            agregar("aviso", f"{len(pronto)} pedidos por entregar hoy o mañana", nombres(f"{p.codigo} {p.cliente.nombre}" for p in pronto), "pedidos")
    if yo.puede("pedidos.confirmar") and "PRODUCCION" in yo.roles:
        n = cuantos(select(Pedido.id).where(Pedido.estado == "POR_CONFIRMAR"))
        if n:
            agregar("aviso", f"{n} pedidos esperan fecha", "Confírmalos o programa su orden de producción.", "pedidos")
    if yo.puede("despachos.gestionar"):
        listos = list(db.scalars(select(Pedido).where(Pedido.estado == "LISTO")))
        if listos:
            agregar("info", f"{len(listos)} pedidos listos para despachar", nombres(p.codigo for p in listos), "despachos")
        n = cuantos(select(Guia.id).where(Guia.estado.in_(["PENDIENTE", "RECHAZADA"])))
        if n:
            agregar("critico", f"{n} guías sin aceptar por SUNAT", "Reinténtalas o anúlalas antes de facturar.", "despachos")
        n = cuantos(select(Despacho.id).where(Despacho.estado == "CON_GUIA"))
        if n:
            agregar("aviso", f"{n} despachos por facturar", "Ya salieron con guía.", "despachos")
        citas = db.scalars(select(Despacho).where(Despacho.cita >= ahora(), Despacho.cita <= ahora() + timedelta(days=2), Despacho.estado != "ENTREGADO"))
        for d in citas:
            agregar("info", f"Cita {d.cita.astimezone(LIMA):%d/%m %H:%M}", f"{d.codigo} · {d.cliente.nombre}", "despachos")
    if yo.puede("despachos.cargar"):
        n = cuantos(select(Despacho.id).where(Despacho.estado == "POR_CARGAR"))
        if n:
            agregar("aviso", f"{n} despachos por cargar", "Registra las cantidades finales por lote.", "despachos")

    # ---- facturación y cobranza ----
    if yo.puede("facturacion.emitir"):
        n = cuantos(select(Comprobante.id).where(Comprobante.estado == "PENDIENTE"))
        if n:
            agregar("critico", f"{n} comprobantes sin enviar a SUNAT", "El proveedor no respondió. Reinténtalos.", "facturacion")
        n = cuantos(select(Comprobante.id).where(Comprobante.portal_estado.in_(["POR_SUBIR", "OBSERVADO"]), Comprobante.estado == "ACEPTADA"))
        if n:
            agregar("aviso", f"{n} facturas por subir al portal", "Mientras no se aprueben, el plazo de pago no corre.", "facturacion")
        n = cuantos(select(Reclamo.id).where(Reclamo.estado == "DECIDIDO"))
        if n:
            agregar("aviso", f"{n} reclamos con descuento pendiente", "Falta emitir la nota de crédito.", "facturacion")
    if yo.puede("cobranzas.ver"):
        vencidos = list(
            db.scalars(
                select(Comprobante)
                .where(
                    Comprobante.saldo > 0,
                    Comprobante.vence < dia,
                    Comprobante.estado.not_in(["RECHAZADA", "ANULADA"]),
                    Comprobante.portal_estado.is_(None) | (Comprobante.portal_estado == "APROBADO"),
                )
                .order_by(Comprobante.vence)
            )
        )
        por_cliente: dict[str, list] = {}
        for c in vencidos:
            por_cliente.setdefault(c.cliente.nombre, []).append(c)
        for nombre, cs in sorted(por_cliente.items(), key=lambda x: -sum(c.saldo for c in x[1]))[:3]:
            dias = (dia - cs[0].vence).days
            agregar(
                "critico" if dias > 30 else "aviso",
                f"{nombre}: S/ {sum(c.saldo for c in cs):,.2f} vencido",
                f"{len(cs)} comprobantes, el más antiguo con {dias} días de atraso.",
                "cobranzas",
            )
        total = db.scalar(select(func.sum(MovimientoBanco.por_aplicar)).where(MovimientoBanco.por_aplicar > 0, MovimientoBanco.cliente_id.is_(None)))
        if total:
            agregar("aviso", f"S/ {total:,.2f} en abonos sin identificar", "Asigna el cliente y el comprobante.", "cobranzas")

    # ---- pagos ----
    if yo.puede("pagos.aprobar"):
        for p in db.scalars(select(PlanillaPago).where(PlanillaPago.estado == "PROPUESTA")):
            agregar("critico", f"Planilla {p.semana} espera tu aprobación", f"{len(p.pagos)} pagos · S/ {sum(x.propuesto for x in p.pagos):,.2f}", "pagos")
    if yo.puede("pagos.ejecutar"):
        for p in db.scalars(select(PlanillaPago).where(PlanillaPago.estado == "APROBADA")):
            agregar("aviso", f"Planilla {p.semana} aprobada, por ejecutar", "Registra el N.º de operación de cada pago.", "pagos")
    if yo.puede("contabilidad.ver"):
        for o in db.scalars(select(Obligacion).where(~Obligacion.pagado, Obligacion.vence <= dia + timedelta(days=7)).order_by(Obligacion.vence)):
            d = (o.vence - dia).days
            agregar(
                "critico" if d <= 2 else "aviso",
                f"{o.nombre} {o.periodo} " + ("venció" if d < 0 else "vence hoy" if d == 0 else f"vence en {d} días"),
                f"S/ {o.monto:,.2f}" if o.monto else "Falta el monto.",
                "contabilidad",
            )
        for p in db.scalars(select(Prestamo).where(Prestamo.cuotas_pagadas < Prestamo.cuotas_total, Prestamo.proximo_vencimiento <= dia + timedelta(days=5))):
            agregar("aviso", f"Cuota de {p.entidad}", f"S/ {p.cuota:,.2f} · vence el {p.proximo_vencimiento:%d/%m}", "pagos")
    if yo.puede("compras.validar"):
        n = cuantos(select(FacturaCompra.id).where(~FacturaCompra.validada))
        if n:
            agregar("aviso", f"{n} facturas de compra observadas", "OC, ingreso y factura no coinciden.", "compras")

    # ---- planta ----
    if yo.puede("recepcion.liberar") or yo.puede("tablero.ver"):
        ing = list(db.scalars(select(Recepcion).where(Recepcion.estado == "CUARENTENA").order_by(Recepcion.id)))
        if ing:
            agregar("aviso", f"{len(ing)} ingresos en cuarentena", nombres(f"{x.codigo} {x.lote.producto.nombre}" for x in ing), "recepcion")
    if yo.puede("calidad.fumigar"):
        for f in db.scalars(select(Fumigacion).where(Fumigacion.destape.is_(None), Fumigacion.fin_ventilacion <= ahora())):
            agregar("ok", f"Lote {f.lote.codigo} listo para destapar", f"{f.lote.producto.nombre}: exposición y ventilación cumplidas.", "calidad")
    if yo.puede("calidad.firmar"):
        n = cuantos(select(Certificado.id).where(Certificado.firma.is_(None)))
        if n:
            agregar("info", f"{n} constancias por firmar", "Fumigaciones terminadas.", "calidad")
        n = cuantos(select(Conteo.id).where(Conteo.estado == "PENDIENTE"))
        if n:
            agregar("aviso", f"{n} diferencias de conteo", "Decide si se ajusta el stock.", "inventario")
    if yo.puede("produccion.registrar"):
        hoy_ops = cuantos(select(OrdenProduccion.id).where(OrdenProduccion.fecha == dia, OrdenProduccion.estado.in_(["PROGRAMADA", "EN_PROCESO"])))
        if hoy_ops:
            agregar("info", f"{hoy_ops} órdenes para hoy", "Registra cada paso y el balance al cerrar.", "produccion")
    if yo.puede("compras.requerir"):
        for x in niveles(db):
            if x["nivel"] != "ok":
                det = f"Quedan {x['stock']:,.0f} {x['unidad'].lower()}"
                if x["categoria"] == "ENVASE" and x["pct"] is not None:
                    det += f" ({x['pct']:.0f} % del objetivo)"
                elif x["dias"] is not None:
                    det += f", {x['dias']:.0f} días de consumo"
                det += f". {x['oc']['codigo']} en camino." if x["oc"] else ". Sin orden de compra abierta."
                agregar("aviso" if x["oc"] else x["nivel"], f"{x['producto']}: stock bajo", det, "envases")
    if yo.puede("compras.crear"):
        n = cuantos(select(Requerimiento.id).where(Requerimiento.estado == "PENDIENTE"))
        if n:
            agregar("aviso", f"{n} requerimientos de planta", "Esperan orden de compra.", "compras")
        limite = ahora() - timedelta(days=config(db, "dias_sin_rotacion"))
        movidos = select(Kardex.lote_id).where(Kardex.momento >= limite)
        quietos = list(
            db.execute(
                select(Lote, func.sum(Existencia.cantidad))
                .join(Existencia)
                .join(Almacen)
                .where(Existencia.cantidad > 0, Lote.id.not_in(movidos))
                .group_by(Lote.id)
                .limit(20)
            )
        )
        if quietos:
            agregar("info", f"{len(quietos)} lotes sin rotación", nombres(f"{lt.codigo} {lt.producto.nombre}" for lt, _ in quietos), "inventario")
    if yo.puede("mantenimiento.ver"):
        for m in db.scalars(select(Mantenimiento).where(Mantenimiento.proximo <= dia + timedelta(days=7)).order_by(Mantenimiento.proximo).limit(5)):
            d = (m.proximo - dia).days
            detalle = f"Venció hace {-d} días" if d < 0 else "Vence hoy" if d == 0 else f"Vence en {d} días"
            agregar("critico" if d < 0 else "aviso", m.nombre, detalle, "mantenimiento")
    if yo.puede("reclamos.decidir"):
        n = cuantos(select(Reclamo.id).where(Reclamo.estado == "ABIERTO"))
        if n:
            agregar("aviso", f"{n} reclamos sin decisión", "Define destino y descuento.", "reclamos")

    # ---- personas y trámites ----
    for permiso, areas in (("personal.jefaturas", ["JEFATURA"]), ("personal.planta", ["PLANTA", "SUPERVISION"])):
        if yo.puede(permiso):
            n = cuantos(select(Permiso.id).join(Empleado).where(Permiso.estado == "PENDIENTE", Empleado.area.in_(areas)))
            if n:
                agregar("aviso", f"{n} permisos por aprobar", "Personal de planta." if areas[0] == "PLANTA" else "Jefaturas.", "personal")
    if yo.puede("contratacion.aprobar"):
        n = cuantos(select(Contratacion.id).where(Contratacion.estado == "SOLICITADA"))
        if n:
            agregar("aviso", f"{n} solicitudes de personal", "Define sueldo y fecha de ingreso.", "personal")
    if yo.puede("tramites.ver"):
        if yo.puede("tramites.firmar"):
            n = cuantos(select(Tramite.id).where(Tramite.requiere_firma, Tramite.firmado_en.is_(None), Tramite.estado == "ABIERTO"))
            if n:
                agregar("aviso", f"{n} documentos por firmar", "Trámites y cartas.", "tramites")
        for t in db.scalars(select(Tramite).where(Tramite.estado == "ABIERTO", Tramite.vence <= dia + timedelta(days=7)).order_by(Tramite.vence).limit(5)):
            d = (t.vence - dia).days
            detalle = "vencido" if d < 0 else "vence hoy" if d == 0 else f"vence en {d} días"
            agregar("critico" if d < 0 else "aviso", t.nombre, f"{t.entidad} · {detalle}", "tramites")
    return sorted(salida, key=lambda a: ORDEN[a["nivel"]])


def _lima(db: Session, dia, agregar) -> None:
    abiertos = ["POR_CONFIRMAR", "PROGRAMADO", "EN_PRODUCCION", "LISTO"]
    ps = list(db.scalars(select(Pedido).join(Cliente).where(Cliente.zona == "LIMA", Pedido.estado.in_(abiertos)).order_by(Pedido.fecha_entrega)))
    for p in ps[:6]:
        espera = p.estado == "POR_CONFIRMAR"
        agregar(
            "aviso" if espera or p.fecha_entrega < dia else "info",
            f"{p.codigo} · {p.cliente.nombre}",
            "Planta todavía no confirma la fecha." if espera else f"Entrega {(p.fecha_confirmada or p.fecha_entrega):%d/%m}.",
            "pedidos",
        )
    vencido = db.scalar(
        select(func.sum(Comprobante.saldo))
        .join(Cliente)
        .where(Cliente.zona == "LIMA", Cliente.gestor == "VENTAS_LIMA", Comprobante.vence < dia, Comprobante.estado.not_in(["RECHAZADA", "ANULADA"]))
    ) or Decimal(0)
    if vencido:
        agregar("aviso", f"S/ {vencido:,.2f} vencido en tus clientes", "Recuérdales el pago.", "facturacion")
    c = db.scalar(select(Cotizacion).where(Cotizacion.vence >= dia, Cotizacion.cliente_id.is_(None)).order_by(Cotizacion.id.desc()).limit(1))
    if c:
        agregar("ok", "Precio de hoy actualizado", f"{c.producto.nombre}: S/ {c.precio_contado:,.2f} contado", "cotizador")
