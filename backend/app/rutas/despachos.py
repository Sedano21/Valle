"""Del cuadro de carga a la guía: la guía solo exige carga y transporte, nunca la OC del cliente."""

from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select

from ..db import Db, ahora, fila, hoy, num
from ..modelos import (
    CambioCita,
    Comprobante,
    Despacho,
    DespachoItem,
    DespachoPedido,
    Guia,
    Lote,
    Pedido,
    Transportista,
)
from ..seguridad import Actor, con
from ..servicios import sunat
from ..servicios.almacen import almacen, exigir_disponible, mover, repartir_peps
from ..servicios.comunes import auditar, avisar, bloquear, buscar, codigo, config, descarga, regla, siguiente
from ..servicios.facturacion import ANULADOS
from ..servicios.pdf import documento, fecha

r = APIRouter(tags=["despachos"])
ORDEN = ["POR_CARGAR", "CARGADO", "VALIDADO", "CON_TRANSPORTE", "CON_GUIA", "FACTURADO", "ENTREGADO"]


def kg_despacho(d: Despacho) -> Decimal:
    return sum((i.cantidad * i.lote.producto.kg_por_unidad for i in d.items), Decimal(0))


def flete(d: Despacho) -> Decimal | None:
    t = d.transportista
    if not t or t.tipo == "AGENCIA":
        return None
    return kg_despacho(d) * (t.tarifa_kg + (t.adicional_zona if d.zona_lejana else 0))


def ver_despacho(db, d: Despacho) -> dict:
    c, pedidos = d.cliente, [x.pedido for x in d.pedidos]
    comprobantes = db.scalars(select(Comprobante).where(Comprobante.despacho_id == d.id, Comprobante.tipo.in_(["FACTURA", "BOLETA"])))
    return fila(
        d,
        cliente=c.nombre,
        requiere={"oc": c.requiere_oc, "lote": c.requiere_lote, "cita": c.requiere_cita, "doble_guia": c.doble_guia},
        pedidos=[
            {
                "id": p.id,
                "codigo": p.codigo,
                "oc_cliente": p.oc_cliente,
                "fecha_entrega": p.fecha_entrega.isoformat(),
                "items": [
                    fila(i, "costo_proveedor", producto=i.producto.nombre, unidad=i.producto.unidad, kg_por_unidad=i.producto.kg_por_unidad) for i in p.items
                ],
            }
            for p in pedidos
        ],
        items=[
            fila(
                i,
                lote=i.lote.codigo,
                producto=i.lote.producto.nombre,
                unidad=i.lote.producto.unidad,
                almacen=i.almacen.nombre,
                kg=i.cantidad * i.lote.producto.kg_por_unidad,
            )
            for i in d.items
        ],
        kg=kg_despacho(d),
        flete=flete(d),
        transportista=fila(d.transportista) if d.transportista else None,
        guias=[fila(g, codigo=f"{g.serie}-{g.numero:05d}") for g in d.guias],
        citas=[fila(x) for x in d.citas],
        comprobantes=[{"id": x.id, "codigo": x.codigo, "estado": x.estado, "total": float(x.total)} for x in comprobantes],
    )


@r.get("/despachos")
def despachos(db: Db, yo: Actor = con("despachos.ver")):
    return [ver_despacho(db, d) for d in db.scalars(select(Despacho).order_by(Despacho.id.desc()).limit(80))]


@r.get("/despachos/{id_}")
def despacho(id_: int, db: Db, yo: Actor = con("despachos.ver")):
    return ver_despacho(db, buscar(db, Despacho, id_, "El despacho"))


class DespachoNuevo(BaseModel):
    pedidos: list[int] = Field(min_length=1)


@r.post("/despachos")
def crear_despacho(d: DespachoNuevo, db: Db, yo: Actor = con("despachos.gestionar")):
    pedidos = [bloquear(db, Pedido, i, "El pedido") for i in sorted(set(d.pedidos))]
    regla(len({p.cliente_id for p in pedidos}) == 1, "Un despacho lleva pedidos de un solo cliente")
    for p in pedidos:
        regla(p.modalidad == "PLANTA", f"{p.codigo} no sale de planta")
        regla(p.estado in ("PROGRAMADO", "EN_PRODUCCION", "LISTO"), f"{p.codigo} no está listo para despachar")
        regla(not db.scalar(select(DespachoPedido.despacho_id).where(DespachoPedido.pedido_id == p.id)), f"{p.codigo} ya tiene un despacho")
    x = Despacho(codigo=codigo(db, "DSP"), cliente_id=pedidos[0].cliente_id)
    x.cliente = pedidos[0].cliente
    x.pedidos = [DespachoPedido(pedido_id=p.id, pedido=p) for p in pedidos]
    db.add(x)
    db.flush()
    avisar(
        db, "PRODUCCION", f"{x.codigo}: registrar la carga", f"{x.cliente.nombre} · {', '.join(p.codigo for p in pedidos)}", "despachos", "aviso", excepto=yo.id
    )
    auditar(db, yo.id, "Creó el despacho", "despacho", x.codigo, pedidos=[p.codigo for p in pedidos])
    return ver_despacho(db, x)


@r.get("/despachos/{id_}/sugerencia")
def sugerir_carga(id_: int, db: Db, yo: Actor = con("despachos.ver")):
    """Reparte cada producto entre los lotes disponibles, primero el más antiguo (PEPS)."""
    d, pt, salida = buscar(db, Despacho, id_, "El despacho"), almacen(db, "PLANTA_PT"), []
    for x in d.pedidos:
        for i in x.pedido.items:
            for e, cant in repartir_peps(db, i.producto_id, i.cantidad, [pt.id]):
                salida.append({"pedido_item_id": i.id, "lote_id": e.lote_id, "lote": e.lote.codigo, "almacen_id": e.almacen_id, "cantidad": float(cant)})
    return salida


class ItemCarga(BaseModel):
    pedido_item_id: int
    lote_id: int
    almacen_id: int
    cantidad: Decimal = Field(gt=0)


class Carga(BaseModel):
    items: list[ItemCarga] = Field(min_length=1)


@r.put("/despachos/{id_}/carga")
def cargar(id_: int, c: Carga, db: Db, yo: Actor = con("despachos.cargar")):
    d = bloquear(db, Despacho, id_, "El despacho")
    regla(not d.stock_descontado and not _guias_vivas(d), "Ya hay guías emitidas: anúlalas para cambiar la carga")
    validos = {i.id: i for x in d.pedidos for i in x.pedido.items}
    totales: dict[int, Decimal] = {}
    for viejo in list(d.items):
        db.delete(viejo)
    db.flush()
    for i in c.items:
        pi = validos.get(i.pedido_item_id)
        regla(pi, "Hay un producto que no pertenece a estos pedidos")
        lote = buscar(db, Lote, i.lote_id, "El lote")
        regla(lote.producto_id == pi.producto_id, f"El lote {lote.codigo} no es de {pi.producto.nombre}")
        exigir_disponible(lote)
        totales[pi.id] = totales.get(pi.id, Decimal(0)) + i.cantidad
        db.add(DespachoItem(despacho_id=d.id, **i.model_dump()))
    for pid, total in totales.items():
        regla(total <= validos[pid].cantidad, f"Cargaste más de lo pedido en {validos[pid].producto.nombre}")
    d.estado = "CARGADO"
    db.flush()
    db.refresh(d)
    avisar(db, ["ADMINISTRACION", "GERENCIA"], f"{d.codigo} cargado: {kg_despacho(d):,.0f} kg", d.cliente.nombre, "despachos", "aviso", excepto=yo.id)
    auditar(db, yo.id, "Registró la carga de", "despacho", d.codigo, items=[i.model_dump(mode="json") for i in c.items])
    return ver_despacho(db, d)


@r.post("/despachos/{id_}/validar")
def validar(id_: int, db: Db, yo: Actor = con("despachos.gestionar")):
    d = bloquear(db, Despacho, id_, "El despacho")
    regla(d.estado == "CARGADO", "Primero Producción registra la carga")
    d.estado = "VALIDADO"
    auditar(db, yo.id, "Validó cliente y cantidades de", "despacho", d.codigo)
    return ver_despacho(db, d)


class Transporte(BaseModel):
    transportista_id: int
    zona_lejana: bool = False
    cita: AwareDatetime | None = None
    motivo_cita: str | None = Field(None, max_length=200)


@r.post("/despachos/{id_}/transporte")
def asignar_transporte(id_: int, t: Transporte, db: Db, yo: Actor = con("despachos.gestionar")):
    d = bloquear(db, Despacho, id_, "El despacho")
    regla(d.estado in ("VALIDADO", "CON_TRANSPORTE"), "Este paso va después de validar la carga y antes de emitir guías")
    tr = buscar(db, Transportista, t.transportista_id, "El transportista")
    regla(tr.activo, "El transportista está inactivo")
    kg = kg_despacho(d)
    regla(tr.tipo == "AGENCIA" or kg <= tr.tonelaje * 1000, f"La carga pesa {kg:,.0f} kg y el camión admite {num(tr.tonelaje)} t")
    if d.cliente.requiere_cita:
        regla(tr.apto_cita, "Ese vehículo no está habilitado para el centro de distribución del cliente. Elige otro")
        regla(t.cita, "Registra la cita del centro de distribución")
    _cambiar_cita(db, d, t.cita, t.motivo_cita, yo)
    d.transportista_id, d.transportista, d.zona_lejana, d.estado = tr.id, tr, t.zona_lejana, "CON_TRANSPORTE"
    auditar(db, yo.id, "Asignó transporte a", "despacho", d.codigo, transportista=tr.empresa, placa=tr.placa)
    db.flush()
    db.refresh(d)
    return ver_despacho(db, d)


def _cambiar_cita(db, d: Despacho, cita: datetime | None, motivo: str | None, yo: Actor) -> None:
    if not cita or cita == d.cita:
        return
    db.add(CambioCita(despacho_id=d.id, cita=cita, motivo=motivo or ("Cita inicial" if not d.cita else None), usuario_id=yo.id))
    if d.cita:
        avisar(
            db,
            ["PRODUCCION", "GERENCIA", "ADMINISTRACION"],
            f"Cambió la cita de {d.codigo}",
            f"{d.cliente.nombre}: ahora {cita.astimezone(ahora().tzinfo):%d/%m %H:%M}" + (f" · {motivo}" if motivo else ""),
            "despachos",
            "aviso",
            excepto=yo.id,
        )
    d.cita = cita


class Cita(BaseModel):
    cita: AwareDatetime
    motivo: str = Field(min_length=4, max_length=200)


@r.post("/despachos/{id_}/cita")
def cambiar_cita(id_: int, c: Cita, db: Db, yo: Actor = con("despachos.gestionar")):
    d = bloquear(db, Despacho, id_, "El despacho")
    regla(d.estado != "ENTREGADO", "El despacho ya fue entregado")
    _cambiar_cita(db, d, c.cita, c.motivo, yo)
    auditar(db, yo.id, "Cambió la cita de", "despacho", d.codigo, cita=c.cita.isoformat(), motivo=c.motivo)
    db.flush()
    db.refresh(d)
    return ver_despacho(db, d)


def _guias_vivas(d: Despacho) -> list[Guia]:
    return [g for g in d.guias if g.estado not in ANULADOS]


def _punto(lugar: dict, nombre: str) -> dict:
    regla(lugar["ubigeo"] and lugar["direccion"], f"Falta dirección o ubigeo de {nombre}")
    return lugar


@r.post("/despachos/{id_}/guias")
def emitir_guias(id_: int, db: Db, yo: Actor = con("despachos.gestionar")):
    d = bloquear(db, Despacho, id_, "El despacho")
    regla(d.estado == "CON_TRANSPORTE" and not _guias_vivas(d), "El despacho no está listo para emitir guías")
    t, c = d.transportista, d.cliente
    if sunat.ajustes().sunat_proveedor != "simulado":
        if t.tipo == "PRIVADO":
            regla(
                t.placa and t.chofer and t.chofer_apellidos and t.chofer_documento and t.licencia,
                "Completa placa, nombre, apellidos, documento y licencia del chofer",
            )
        else:
            regla(t.documento and len(t.documento) == 11, "Completa el RUC de la empresa de transporte")
    planta, lima = almacen(db, "PLANTA_PT"), almacen(db, "TRANSITO_LIMA")
    origen = _punto({"direccion": planta.direccion, "ubigeo": planta.ubigeo}, planta.nombre)
    destino = _punto({"direccion": c.direccion_entrega or c.direccion, "ubigeo": c.ubigeo_entrega or c.ubigeo}, c.nombre)
    tramos = [("VENTA", origen, destino)]
    if c.doble_guia:
        paso = _punto({"direccion": lima.direccion, "ubigeo": lima.ubigeo}, lima.nombre)
        tramos = [("TRASLADO", origen, paso), ("VENTA", paso, destino)]
    transporte = {k: getattr(t, k) for k in ("tipo", "empresa", "documento", "chofer", "chofer_apellidos", "chofer_documento", "licencia", "placa")}
    serie = config(db, "series")["GUIA"]
    numeros = [siguiente(db, f"doc:GUIA:{serie}") for _ in tramos]
    nuevas = [
        Guia(serie=serie, numero=n, tipo=tipo, fecha=hoy(), partida=a, llegada=b, transporte=transporte)
        for n, (tipo, a, b) in zip(numeros, tramos, strict=True)
    ]
    d.guias.extend(nuevas)
    if not d.stock_descontado:
        for i in d.items:
            exigir_disponible(i.lote)
            mover(db, i.lote, i.almacen_id, "SALIDA", -i.cantidad, d.codigo, yo.id)
        d.stock_descontado = True
    d.estado = "CON_GUIA"
    for x in d.pedidos:
        x.pedido.estado = "DESPACHADO"
    auditar(db, yo.id, "Emitió guías de", "despacho", d.codigo, guias=[f"{g.serie}-{g.numero}" for g in nuevas])
    for g in nuevas:
        sunat.enviar(db, g)
        _revisar_rechazo(db, g)
    return ver_despacho(db, d)


def _revisar_rechazo(db, g: Guia) -> None:
    if g.estado == "RECHAZADA":
        avisar(db, "ADMINISTRACION", f"Guía {g.serie}-{g.numero:05d} rechazada", str((g.respuesta or {}).get("mensaje", "")), "despachos", "critico")


@r.post("/guias/{id_}/reintentar")
def reintentar_guia(id_: int, db: Db, yo: Actor = con("despachos.gestionar")):
    g = bloquear(db, Guia, id_, "La guía")
    regla(g.estado in ("PENDIENTE", "ENVIADA"), "La guía ya tiene respuesta de SUNAT")
    sunat.enviar(db, g, reintento=True)
    _revisar_rechazo(db, g)
    return ver_despacho(db, g.despacho)


class Anulacion(BaseModel):
    motivo: str = Field(min_length=4, max_length=200)


@r.post("/despachos/{id_}/anular-guias")
def anular_guias(id_: int, a: Anulacion, db: Db, yo: Actor = con("despachos.gestionar")):
    """Vuelve al paso de transporte y repone el stock para corregir chofer o cantidades."""
    d = bloquear(db, Despacho, id_, "El despacho")
    regla(d.estado == "CON_GUIA", "Solo se anulan guías antes de facturar")
    guias = [g for g in d.guias if g.estado != "ANULADA"]
    for g in guias:
        g.estado, g.motivo_anulacion = "ANULADA", a.motivo
    for i in d.items:
        mover(db, i.lote, i.almacen_id, "REVERSA", i.cantidad, f"Anula guías {d.codigo}", yo.id)
    d.stock_descontado, d.estado = False, "VALIDADO"
    for x in d.pedidos:
        x.pedido.estado = "LISTO"
    avisar(db, ["PRODUCCION", "GERENCIA"], f"Guías de {d.codigo} anuladas", a.motivo, "despachos", "aviso", excepto=yo.id)
    auditar(db, yo.id, "Anuló guías de", "despacho", d.codigo, motivo=a.motivo, guias=[f"{g.serie}-{g.numero}" for g in guias])
    return {**ver_despacho(db, d), "baja_manual": sunat.ajustes().sunat_proveedor != "simulado"}


@r.post("/despachos/{id_}/entregar")
def entregar(id_: int, db: Db, yo: Actor = con("despachos.gestionar")):
    d = bloquear(db, Despacho, id_, "El despacho")
    regla(d.estado == "FACTURADO", "Primero emite la factura")
    d.estado, d.entregado_en = "ENTREGADO", ahora()
    auditar(db, yo.id, "Marcó entregado", "despacho", d.codigo)
    return ver_despacho(db, d)


@r.get("/guias/{id_}/pdf")
def guia_pdf(id_: int, db: Db, yo: Actor = con("despachos.ver")):
    return descarga(pdf_guia(db, buscar(db, Guia, id_, "La guía")), f"guia-{id_}.pdf")


def pdf_guia(db, g: Guia) -> bytes:
    d, t = g.despacho, g.transporte
    simulada = (g.respuesta or {}).get("simulado")
    marca = "ANULADA" if g.estado == "ANULADA" else "SIN VALOR TRIBUTARIO" if simulada else "PENDIENTE DE SUNAT" if g.estado != "ACEPTADA" else None
    return documento(
        config(db, "empresa"),
        "Guía de remisión remitente",
        f"{g.serie}-{g.numero:08d}",
        [
            ("Destinatario", config(db, "empresa")["razon_social"] if g.tipo == "TRASLADO" else d.cliente.nombre),
            ("Fecha", fecha(g.fecha)),
            ("Motivo", "Traslado entre establecimientos" if g.tipo == "TRASLADO" else "Venta"),
            ("Peso bruto", f"{kg_despacho(d):,.2f} kg"),
            ("Partida", g.partida["direccion"]),
            ("Llegada", g.llegada["direccion"]),
            ("Transporte", t["empresa"]),
            ("Placa", t.get("placa")),
            ("Chofer", " ".join(x for x in (t.get("chofer"), t.get("chofer_apellidos")) if x) or None),
            ("Despacho", d.codigo),
        ],
        [
            (
                ["Producto", "Lote", "Cantidad", "Unidad"],
                [[i.lote.producto.nombre, i.lote.codigo, f"{i.cantidad:,.2f}", i.lote.producto.unidad.title()] for i in d.items],
            )
        ],
        marca=marca,
    )
