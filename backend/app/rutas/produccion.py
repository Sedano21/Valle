"""Órdenes de producción, balance de masa, rendimientos, costeo y fichas de maquinaria."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..db import Db, ahora, fila, hoy, num
from ..modelos import (
    ConsumoProduccion,
    Empleado,
    FichaMaquina,
    Lote,
    OrdenProduccion,
    PasoProduccion,
    Pedido,
    Producto,
    RecetaCosto,
    RecetaMezcla,
    Rendimiento,
    SalidaProduccion,
)
from ..seguridad import Actor, Sesionado, con
from ..servicios.almacen import almacen, codigo_lote, exigir_disponible, mover, por_recibir, stock
from ..servicios.comunes import auditar, avisar, bloquear, buscar, codigo, config, descarga, guardar_config, regla
from ..servicios.costeo import APROVECHABLE, costo
from ..servicios.pdf import documento, fecha

r = APIRouter(tags=["produccion"])
Linea = Literal["SELECCION", "HARINAS", "HOJUELAS", "ENVASADO"]

# (paso, minutos que deben pasar desde el anterior)
SECUENCIAS: dict[str, list[tuple[str, int]]] = {
    "SELECCION": [("Primera pasada", 0), ("Segunda pasada", 0)],
    "HARINAS": [("Tostado", 0), ("Molienda (tras 1 h de enfriado)", 60), ("Envasado (tras 1 día de enfriado)", 1440)],
    "HOJUELAS": [("Tostado", 0), ("Laminado", 0), ("Envasado (tras 1 h de enfriado)", 60)],
    "ENVASADO": [("Envasado", 0)],
}


def ver_op(o: OrdenProduccion, detalle: bool = False) -> dict:
    pasos = [fila(p, listo_desde=_listo_desde(o.pasos, i)) for i, p in enumerate(o.pasos)]
    d = fila(
        o,
        producto=o.producto.nombre,
        unidad=o.producto.unidad,
        kg=o.cantidad * o.producto.kg_por_unidad,
        pedido=o.pedido.codigo if o.pedido else None,
        cliente=o.pedido.cliente.nombre if o.pedido else None,
        pasos=pasos,
        avance=round(100 * sum(p.hecho_en is not None for p in o.pasos) / max(1, len(o.pasos))),
    )
    if detalle or o.estado == "TERMINADA":
        d["consumos"] = [
            fila(
                c,
                lote=c.lote.codigo,
                producto=c.lote.producto.nombre,
                unidad=c.lote.producto.unidad,
                proveedor=c.lote.proveedor.nombre if c.lote.proveedor else None,
            )
            for c in o.consumos
        ]
        d["salidas"] = [fila(s, lote=s.lote.codigo if s.lote else None, producto=s.lote.producto.nombre if s.lote else None) for s in o.salidas]
        d["aprovechable_pct"] = _aprovechable(o)
    return d


def _listo_desde(pasos: list[PasoProduccion], i: int) -> datetime | None:
    if i == 0 or not pasos[i - 1].hecho_en:
        return None
    return pasos[i - 1].hecho_en + timedelta(minutes=pasos[i].espera_min)


def _aprovechable(o: OrdenProduccion) -> float | None:
    if not o.kg_ingreso:
        return None
    return round(float(sum(s.kg for s in o.salidas if s.tipo in APROVECHABLE) / o.kg_ingreso * 100), 1)


class OPNueva(BaseModel):
    linea: Linea
    producto_id: int
    pedido_id: int | None = None
    cantidad: Decimal = Field(gt=0)
    fecha: date
    horas: Decimal = Field(gt=0, le=24)
    notas: str | None = None


@r.get("/plan")
def plan(db: Db, desde: date | None = None, yo: Actor = con("produccion.ver")):
    """Semana de trabajo con horas ocupadas y libres por línea, para responder fechas sin preguntar."""
    ref = desde or hoy()
    lunes = ref - timedelta(days=ref.weekday())
    ops = list(
        db.scalars(
            select(OrdenProduccion)
            .where(
                OrdenProduccion.fecha >= lunes,
                OrdenProduccion.fecha < lunes + timedelta(days=6),
                OrdenProduccion.estado != "ANULADA",
            )
            .order_by(OrdenProduccion.fecha, OrdenProduccion.linea, OrdenProduccion.id)
        )
    )
    capacidad = config(db, "capacidad_horas")
    dias = []
    for n in range(6):
        d = lunes + timedelta(days=n)
        usadas = {ln: float(sum((o.horas for o in ops if o.fecha == d and o.linea == ln), Decimal(0))) for ln in capacidad}
        dias.append(
            {
                "fecha": d.isoformat(),
                "ordenes": [ver_op(o) for o in ops if o.fecha == d],
                "libres": {ln: max(0.0, capacidad[ln] - usadas[ln]) for ln in capacidad},
                "usadas": usadas,
            }
        )
    atrasadas = db.scalars(
        select(OrdenProduccion).where(OrdenProduccion.fecha < lunes, OrdenProduccion.estado.in_(["PROGRAMADA", "EN_PROCESO"])).order_by(OrdenProduccion.fecha)
    )
    return {"lunes": lunes.isoformat(), "dias": dias, "capacidad": capacidad, "atrasadas": [ver_op(o) for o in atrasadas]}


@r.get("/ordenes-produccion/{id_}")
def orden(id_: int, db: Db, yo: Actor = con("produccion.ver")):
    o = buscar(db, OrdenProduccion, id_, "La orden")
    ficha = db.scalar(select(FichaMaquina).where(FichaMaquina.producto_id == o.producto_id, FichaMaquina.vigente))
    return {**ver_op(o, detalle=True), "ficha": fila(ficha) if ficha else None}


@r.post("/ordenes-produccion")
def crear_op(d: OPNueva, db: Db, yo: Actor = con("produccion.planificar")):
    p = buscar(db, Producto, d.producto_id, "El producto")
    regla(p.categoria in ("PT", "MP"), "Elige un producto terminado o un grano por seleccionar")
    regla(d.fecha >= hoy(), "La fecha ya pasó")
    capacidad = Decimal(str(config(db, "capacidad_horas")[d.linea]))
    usadas = db.scalar(
        select(func.coalesce(func.sum(OrdenProduccion.horas), 0)).where(
            OrdenProduccion.fecha == d.fecha, OrdenProduccion.linea == d.linea, OrdenProduccion.estado != "ANULADA"
        )
    )
    regla(usadas + d.horas <= capacidad, f"La línea solo tiene {num(max(Decimal(0), capacidad - usadas))} h libres el {d.fecha:%d/%m}")
    if d.pedido_id:
        ped = buscar(db, Pedido, d.pedido_id, "El pedido")
        regla(ped.modalidad == "PLANTA" and ped.estado in ("POR_CONFIRMAR", "PROGRAMADO", "EN_PRODUCCION"), "El pedido no está pendiente de producción")
        regla(any(i.producto_id == p.id for i in ped.items) or d.linea == "SELECCION", "El pedido no incluye ese producto")
        if ped.estado == "POR_CONFIRMAR":
            ped.estado, ped.fecha_confirmada = "PROGRAMADO", ped.fecha_confirmada or ped.fecha_entrega
    o = OrdenProduccion(codigo=codigo(db, "OP"), **d.model_dump())
    o.producto = p
    secuencia = list(SECUENCIAS[d.linea])
    if p.requiere_codificado and d.linea != "SELECCION":
        # Las bolsas se codifican antes de llenarlas.
        secuencia.insert(len(secuencia) - 1, ("Codificado de envases", 0))
        envasado, espera = secuencia[-1]
        if espera:  # el enfriado se cuenta desde la molienda, no desde el codificado
            secuencia[-2], secuencia[-1] = ("Codificado de envases", espera), (envasado, 0)
    o.pasos = [PasoProduccion(orden=n, nombre=nombre, espera_min=esp) for n, (nombre, esp) in enumerate(secuencia, 1)]
    db.add(o)
    db.flush()
    avisar(
        db, "SUPERVISION", f"{o.codigo} programada para el {o.fecha:%d/%m}", f"{p.nombre} · {num(o.cantidad)} {p.unidad.lower()}", "produccion", excepto=yo.id
    )
    auditar(db, yo.id, "Programó la orden", "op", o.codigo, producto=p.nombre, fecha=str(d.fecha))
    return ver_op(o)


class OPCambio(BaseModel):
    fecha: date | None = None
    horas: Decimal | None = Field(None, gt=0, le=24)
    notas: str | None = None


@r.patch("/ordenes-produccion/{id_}")
def mover_op(id_: int, d: OPCambio, db: Db, yo: Actor = con("produccion.planificar")):
    o = bloquear(db, OrdenProduccion, id_, "La orden")
    regla(o.estado == "PROGRAMADA", "La orden ya empezó")
    nueva, horas = d.fecha or o.fecha, d.horas or o.horas
    regla(nueva >= hoy(), "La fecha ya pasó")
    capacidad = Decimal(str(config(db, "capacidad_horas")[o.linea]))
    usadas = db.scalar(
        select(func.coalesce(func.sum(OrdenProduccion.horas), 0)).where(
            OrdenProduccion.fecha == nueva, OrdenProduccion.linea == o.linea, OrdenProduccion.estado != "ANULADA", OrdenProduccion.id != o.id
        )
    )
    regla(usadas + horas <= capacidad, f"La línea solo tiene {num(max(Decimal(0), capacidad - usadas))} h libres el {nueva:%d/%m}")
    o.fecha, o.horas = nueva, horas
    if d.notas is not None:
        o.notas = d.notas
    auditar(db, yo.id, "Reprogramó la orden", "op", o.codigo, fecha=str(nueva))
    return ver_op(o)


@r.post("/ordenes-produccion/{id_}/anular")
def anular_op(id_: int, db: Db, yo: Actor = con("produccion.planificar")):
    o = bloquear(db, OrdenProduccion, id_, "La orden")
    regla(o.estado == "PROGRAMADA", "Solo se anulan órdenes que no han empezado")
    o.estado = "ANULADA"
    auditar(db, yo.id, "Anuló la orden", "op", o.codigo)
    return ver_op(o)


@r.post("/ordenes-produccion/{id_}/avanzar")
def avanzar(id_: int, db: Db, yo: Actor = con("produccion.registrar")):
    o = bloquear(db, OrdenProduccion, id_, "La orden")
    regla(o.estado in ("PROGRAMADA", "EN_PROCESO"), "La orden ya está cerrada")
    i = next((n for n, p in enumerate(o.pasos) if not p.hecho_en), None)
    regla(i is not None, "Todos los pasos están hechos: registra el balance para cerrar la orden")
    listo = _listo_desde(o.pasos, i)
    regla(
        not listo or ahora() >= listo,
        f"Falta enfriado: «{o.pasos[i].nombre}» se puede registrar desde el " + (f"{listo.astimezone(ahora().tzinfo):%d/%m a las %H:%M}" if listo else ""),
    )
    o.pasos[i].hecho_en, o.pasos[i].usuario_id = ahora(), yo.id
    o.estado = "EN_PROCESO"
    if o.pedido and o.pedido.estado in ("POR_CONFIRMAR", "PROGRAMADO"):
        o.pedido.estado = "EN_PRODUCCION"
    auditar(db, yo.id, f"Registró «{o.pasos[i].nombre}» en", "op", o.codigo)
    return ver_op(o, detalle=True)


class Consumo(BaseModel):
    lote_id: int
    almacen_id: int
    cantidad: Decimal = Field(gt=0)


class Salida(BaseModel):
    tipo: Literal["PRODUCTO", "EXTRA", "GRANDE", "RECUPERABLE", "MERMA"]
    producto_id: int | None = None  # por defecto, el de la orden; obligatorio en recuperables
    cantidad: Decimal = Field(gt=0)


class Cierre(BaseModel):
    consumos: list[Consumo] = Field(min_length=1)
    salidas: list[Salida] = Field(min_length=1)


@r.post("/ordenes-produccion/{id_}/cerrar")
def cerrar_op(id_: int, d: Cierre, db: Db, yo: Actor = con("produccion.registrar")):
    """Balance de masa: lo que entró contra lo que salió. Los porcentajes se calculan, nunca se exigen."""
    o = bloquear(db, OrdenProduccion, id_, "La orden")
    regla(o.estado == "EN_PROCESO" and all(p.hecho_en for p in o.pasos), "Completa los pasos antes de cerrar la orden")
    kg_in, costo_in, proveedores = Decimal(0), Decimal(0), set()
    for c in d.consumos:
        lote = buscar(db, Lote, c.lote_id, "El lote")
        exigir_disponible(lote)
        mover(db, lote, c.almacen_id, "CONSUMO", -c.cantidad, o.codigo, yo.id)
        kg = c.cantidad * lote.producto.kg_por_unidad if lote.producto.categoria not in ("ENVASE", "INSUMO") else Decimal(0)
        kg_in += kg
        costo_in += c.cantidad * (lote.costo or 0)
        if kg:
            proveedores.add(lote.proveedor_id)
        o.consumos.append(ConsumoProduccion(lote_id=lote.id, almacen_id=c.almacen_id, cantidad=c.cantidad, kg=kg, lote=lote))
    regla(kg_in > 0, "Indica al menos un lote de materia prima")
    kg_out, buenos = Decimal(0), Decimal(0)
    detalle = []
    for s in d.salidas:
        regla(s.tipo != "RECUPERABLE" or s.producto_id, "Elige el producto recuperable")
        p = buscar(db, Producto, s.producto_id or o.producto_id, "El producto")
        if s.tipo == "RECUPERABLE":
            regla(p.categoria == "RECUPERABLE", f"{p.nombre} no está marcado como recuperable")
        kg = s.cantidad if s.tipo == "MERMA" else s.cantidad * p.kg_por_unidad
        kg_out += kg
        buenos += kg if s.tipo in APROVECHABLE else 0
        detalle.append((s, p, kg))
    regla(kg_out <= kg_in, f"Salieron {num(kg_out)} kg y solo entraron {num(kg_in)} kg. Revisa el balance")
    regla(buenos > 0, "Registra al menos una salida aprovechable")
    for s, p, kg in detalle:
        lote = None
        if s.tipo != "MERMA":
            destino = almacen(db, "PLANTA_PT" if p.categoria == "PT" else "PLANTA_MP")
            costo_kg = costo_in / buenos if s.tipo in APROVECHABLE else Decimal(0)
            lote = Lote(
                codigo=codigo_lote(db, p, hoy()),
                producto_id=p.id,
                fecha=hoy(),
                producto=p,
                proveedor_id=proveedores.copy().pop() if len(proveedores) == 1 else None,
                vence=hoy() + timedelta(days=p.vida_util_dias) if p.categoria == "PT" else None,
                costo=costo_kg * p.kg_por_unidad,
            )
            db.add(lote)
            db.flush()
            mover(db, lote, destino.id, "PRODUCCION", s.cantidad, o.codigo, yo.id)
        o.salidas.append(SalidaProduccion(tipo=s.tipo, lote_id=lote.id if lote else None, cantidad=s.cantidad, kg=kg, lote=lote))
    if kg_in > kg_out:
        o.salidas.append(SalidaProduccion(tipo="PERDIDA", cantidad=kg_in - kg_out, kg=kg_in - kg_out))
    o.kg_ingreso, o.estado, o.cerrada_en = kg_in, "TERMINADA", ahora()
    db.flush()
    pct = _aprovechable(o)
    if o.pedido:
        abiertas = db.scalar(
            select(func.count())
            .select_from(OrdenProduccion)
            .where(OrdenProduccion.pedido_id == o.pedido_id, OrdenProduccion.estado.in_(["PROGRAMADA", "EN_PROCESO"]))
        )
        if not abiertas and all(stock(db, i.producto_id) >= i.cantidad for i in o.pedido.items):
            o.pedido.estado = "LISTO"
            avisar(db, ["ADMINISTRACION", "GERENCIA"], f"{o.pedido.codigo} listo para despachar", o.pedido.cliente.nombre, "despachos", "ok")
    avisar(db, "PRODUCCION", f"{o.codigo} cerrada: {num(pct)} % aprovechable", o.producto.nombre, "produccion", "ok", excepto=yo.id)
    auditar(db, yo.id, "Cerró la orden con balance", "op", o.codigo, kg_ingreso=str(kg_in), aprovechable=pct)
    return ver_op(o, detalle=True)


@r.get("/ordenes-produccion/{id_}/pdf")
def op_pdf(id_: int, db: Db, yo: Actor = con("produccion.ver")):
    o = buscar(db, OrdenProduccion, id_, "La orden")
    ficha = db.scalar(select(FichaMaquina).where(FichaMaquina.producto_id == o.producto_id, FichaMaquina.vigente))
    datos = [
        ("Producto", o.producto.nombre),
        ("Línea", o.linea.title()),
        ("Fecha", fecha(o.fecha)),
        ("Horas", f"{num(o.horas)}"),
        ("Cantidad", f"{num(o.cantidad)} {o.producto.unidad.lower()}"),
        ("Pedido", o.pedido.codigo if o.pedido else "Para stock"),
    ]
    tablas = [(["N.°", "Paso", "Hora", "Responsable"], [[str(p.orden), p.nombre, "", ""] for p in o.pasos])]
    if ficha:
        tablas.append((["Malla", "Velocidad", "Tostado", "Enfriado"], [[ficha.malla, ficha.velocidad, ficha.tostado, ficha.enfriado]]))
    return descarga(documento(config(db, "empresa"), "Orden de producción", o.codigo, datos, tablas, notas=[o.notas] if o.notas else []), f"{o.codigo}.pdf")


@r.get("/produccion/balances")
def balances(db: Db, yo: Actor = con("produccion.ver")):
    ops = list(db.scalars(select(OrdenProduccion).where(OrdenProduccion.estado == "TERMINADA").order_by(OrdenProduccion.cerrada_en.desc()).limit(60)))
    prov: dict[str, list] = {}
    for o in ops:
        nombres = {c.lote.proveedor.nombre for c in o.consumos if c.kg and c.lote.proveedor}
        if len(nombres) == 1:  # con mezcla de proveedores no se puede atribuir el rendimiento
            x = prov.setdefault(nombres.pop(), [0, Decimal(0), Decimal(0)])
            x[0] += 1
            x[1] += o.kg_ingreso
            x[2] += sum((s.kg for s in o.salidas if s.tipo in APROVECHABLE), Decimal(0))
    return {
        "ordenes": [ver_op(o) for o in ops],
        "proveedores": sorted(
            ({"proveedor": k, "ordenes": n, "kg": float(e), "aprovechable_pct": round(float(b / e * 100), 1)} for k, (n, e, b) in prov.items()),
            key=lambda x: -x["aprovechable_pct"],
        ),
    }


@r.get("/produccion/faltantes")
def faltantes(db: Db, yo: Actor = con("produccion.ver")):
    """Materia prima y envases que piden las OP abiertas, menos lo que hay y lo que ya viene en camino."""
    necesita: dict[int, Decimal] = {}
    for o in db.scalars(select(OrdenProduccion).where(OrdenProduccion.estado.in_(["PROGRAMADA", "EN_PROCESO"]))):
        receta = db.scalar(select(RecetaCosto).where(RecetaCosto.producto_id == o.producto_id))
        if not receta:
            continue
        kg = o.cantidad * o.producto.kg_por_unidad / (receta.rendimiento_pct / 100)
        for m in receta.mezcla:
            necesita[m.producto_id] = necesita.get(m.producto_id, Decimal(0)) + kg * m.pct / 100
        if receta.envase_id:
            necesita[receta.envase_id] = necesita.get(receta.envase_id, Decimal(0)) + o.cantidad
    salida = []
    for pid, n in necesita.items():
        p = db.get(Producto, pid)
        hay, viene = stock(db, pid, solo_disponible=False), por_recibir(db, pid)
        falta = n - hay - viene
        salida.append(
            {
                "producto_id": pid,
                "producto": p.nombre,
                "unidad": p.unidad,
                "necesita": round(float(n), 2),
                "hay": float(hay),
                "por_recibir": float(viene),
                "falta": round(max(0.0, float(falta)), 2),
            }
        )
    return sorted(salida, key=lambda x: -x["falta"])


# ---------- rendimientos ----------
class RendimientoNuevo(BaseModel):
    empleado_id: int
    producto_id: int
    lote_id: int | None = None
    actividad: str = Field(min_length=3, max_length=40)
    fecha: date
    inicio: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    fin: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    kg: Decimal = Field(gt=0)


@r.get("/operarias")
def operarias(db: Db, yo: Actor = con("produccion.ver")):
    q = select(Empleado).where(Empleado.activo, Empleado.area == "PLANTA").order_by(Empleado.nombre)
    return [{"id": e.id, "nombre": e.nombre} for e in db.scalars(q)]


@r.post("/rendimientos")
def registrar_rendimiento(d: RendimientoNuevo, db: Db, yo: Actor = con("produccion.registrar")):
    minutos = [int(t[:2]) * 60 + int(t[3:]) for t in (d.inicio, d.fin)]
    regla(minutos[1] > minutos[0], "La hora de fin debe ser posterior al inicio")
    regla(d.fecha <= hoy(), "La fecha es futura")
    cruce = db.scalar(
        select(Rendimiento.id)
        .where(Rendimiento.empleado_id == d.empleado_id, Rendimiento.fecha == d.fecha, Rendimiento.inicio < d.fin, Rendimiento.fin > d.inicio)
        .limit(1)
    )
    regla(not cruce, "Esa persona ya tiene un registro en ese horario")
    buscar(db, Empleado, d.empleado_id, "La persona")
    horas = Decimal(minutos[1] - minutos[0]) / 60
    x = Rendimiento(**d.model_dump(), horas=horas, usuario_id=yo.id)
    db.add(x)
    db.flush()
    return {**fila(x), "kg_hora": round(float(d.kg / horas), 1)}


@r.delete("/rendimientos/{id_}")
def borrar_rendimiento(id_: int, db: Db, yo: Actor = con("produccion.registrar")):
    x = buscar(db, Rendimiento, id_, "El registro")
    regla(x.fecha >= hoy() - timedelta(days=7), "Solo se corrigen registros de los últimos 7 días")
    auditar(db, yo.id, "Borró un rendimiento", "rendimiento", str(id_), **{k: v for k, v in fila(x).items() if k != "id"})
    db.delete(x)
    return {"ok": True}


@r.get("/rendimientos")
def rendimientos(db: Db, dias: int = 30, yo: Actor = con("produccion.ver")):
    desde = hoy() - timedelta(days=min(dias, 366))
    filas = list(db.scalars(select(Rendimiento).where(Rendimiento.fecha >= desde).order_by(Rendimiento.fecha.desc(), Rendimiento.id.desc())))

    def grupo(clave, nombre):
        g: dict = {}
        for x in filas:
            k = clave(x)
            if k is not None:
                a = g.setdefault(k, {"nombre": nombre(x), "kg": Decimal(0), "horas": Decimal(0)})
                a["kg"] += x.kg
                a["horas"] += x.horas
        return sorted(
            (
                {"nombre": a["nombre"], "kg": float(a["kg"]), "horas": round(float(a["horas"]), 1), "kg_hora": round(float(a["kg"] / a["horas"]), 1)}
                for a in g.values()
            ),
            key=lambda a: -a["kg_hora"],
        )

    total_h = sum((x.horas for x in filas), Decimal(0))
    return {
        "registros": [
            fila(x, empleado=x.empleado.nombre, producto=x.producto.nombre, lote=x.lote.codigo if x.lote else None, kg_hora=round(float(x.kg / x.horas), 1))
            for x in filas[:80]
        ],
        "personas": grupo(lambda x: x.empleado_id, lambda x: x.empleado.nombre),
        "lotes": grupo(lambda x: x.lote_id, lambda x: f"{x.lote.codigo} · {x.producto.nombre}"),
        "promedio": round(float(sum((x.kg for x in filas), Decimal(0)) / total_h), 1) if total_h else None,
    }


# ---------- costeo ----------
class Mezcla(BaseModel):
    producto_id: int
    pct: Decimal = Field(gt=0, le=100)


class RecetaDatos(BaseModel):
    rendimiento_pct: Decimal = Field(gt=0, le=100)
    envase_id: int | None = None
    kg_hora: Decimal = Field(gt=0)
    kwh_kg: Decimal = Field(Decimal(0), ge=0)
    gas_balon_kg: Decimal = Field(Decimal(0), ge=0)
    recuperable_kg: Decimal = Field(Decimal(0), ge=0)
    mezcla: list[Mezcla] = Field(min_length=1)


@r.get("/costeo")
def costeo(db: Db, yo: Actor = con("costeo.ver")):
    recetas = {x.producto_id: x for x in db.scalars(select(RecetaCosto))}
    salida = []
    for p in db.scalars(select(Producto).where(Producto.categoria == "PT", Producto.activo).order_by(Producto.nombre)):
        c, rec = costo(db, p), recetas.get(p.id)
        margen = float((float(p.precio_lista) - c["costo_unidad"]) / float(p.precio_lista) * 100) if p.precio_lista else None
        salida.append(
            {
                **c,
                "producto": p.nombre,
                "unidad": p.unidad,
                "kg_por_unidad": float(p.kg_por_unidad),
                "precio_lista": float(p.precio_lista) if p.precio_lista else None,
                "margen_pct": round(margen, 1) if margen is not None else None,
                "receta": fila(rec, mezcla=[fila(m, producto=m.producto.nombre) for m in rec.mezcla]) if rec else None,
            }
        )
    return {"productos": salida, "parametros": config(db, "costeo")}


@r.put("/costeo/{producto_id}")
def guardar_receta(producto_id: int, d: RecetaDatos, db: Db, yo: Actor = con("costeo.editar")):
    p = buscar(db, Producto, producto_id, "El producto")
    regla(sum(m.pct for m in d.mezcla) == 100, "La mezcla debe sumar 100 %")
    x = db.scalar(select(RecetaCosto).where(RecetaCosto.producto_id == producto_id)) or RecetaCosto(producto_id=producto_id)
    for k, v in d.model_dump(exclude={"mezcla"}).items():
        setattr(x, k, v)
    x.mezcla = [RecetaMezcla(producto_id=m.producto_id, pct=m.pct) for m in d.mezcla]
    db.add(x)
    db.flush()
    db.refresh(x)
    auditar(db, yo.id, "Actualizó la receta de costeo", "producto", p.codigo)
    return costo(db, p)


class ParametrosCosteo(BaseModel):
    kwh: Decimal = Field(gt=0)
    balon_gas: Decimal = Field(gt=0)
    hora_hombre: Decimal = Field(gt=0)
    costo_fijo_kg: Decimal = Field(ge=0)


@r.put("/costeo-parametros")
def guardar_parametros(d: ParametrosCosteo, db: Db, yo: Actor = con("costeo.editar")):
    valores = {k: float(v) for k, v in d.model_dump().items()}
    guardar_config(db, "costeo", valores)
    auditar(db, yo.id, "Cambió los parámetros de costeo", "ajuste", "costeo", **valores)
    return valores


# ---------- fichas ----------
class FichaDatos(BaseModel):
    producto_id: int
    malla: str = Field(min_length=1, max_length=80)
    velocidad: str = Field(min_length=1, max_length=80)
    tostado: str = Field(min_length=1, max_length=80)
    enfriado: str = Field(min_length=1, max_length=80)
    cuidados: str | None = None


@r.get("/fichas")
def fichas(db: Db, yo: Actor = con("fichas.ver")):
    q = select(FichaMaquina).join(Producto).order_by(Producto.nombre, FichaMaquina.version.desc())
    return [fila(f, producto=f.producto.nombre, firmado_por=f.firmado_por.nombre if f.firmado_por else None) for f in db.scalars(q)]


@r.post("/fichas")
def crear_ficha(d: FichaDatos, yo: Sesionado, db: Db):
    """Cada cambio crea una versión nueva firmada; las anteriores quedan como historial."""
    yo.exigir("fichas.editar")
    p = buscar(db, Producto, d.producto_id, "El producto")
    anteriores = list(db.scalars(select(FichaMaquina).where(FichaMaquina.producto_id == p.id).with_for_update()))
    for f in anteriores:
        f.vigente = False
    f = FichaMaquina(**d.model_dump(), version=max([x.version for x in anteriores], default=0) + 1, firmado_por_id=yo.id, firmado_en=ahora())
    db.add(f)
    db.flush()
    auditar(db, yo.id, "Firmó la ficha de maquinaria", "ficha", p.codigo, version=f.version)
    return fila(f)
