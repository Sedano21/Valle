"""Existencias por lote, kárdex, traslados, conteos y stock mínimo."""

from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..db import Db, fila, num
from ..modelos import (
    Almacen,
    Conteo,
    Existencia,
    Kardex,
    Lote,
)
from ..seguridad import Actor, con
from ..servicios.almacen import avisar_externo, mover, niveles
from ..servicios.comunes import auditar, avisar, bloquear, buscar, regla

r = APIRouter(tags=["inventario"])


@r.get("/existencias")
def existencias(db: Db, yo: Actor = con("inventario.ver")):
    q = select(Existencia).join(Lote).join(Almacen).where(Existencia.cantidad > 0).order_by(Lote.fecha, Lote.id)
    if yo.roles == {"VENTAS_LIMA"}:
        q = q.where(Almacen.codigo.in_(["TRANSITO_LIMA", "PLANTA_PT"]))
    con_costo = yo.puede("costeo.ver") or yo.puede("compras.ver")
    salida = []
    for e in db.scalars(q):
        lt, p = e.lote, e.lote.producto
        salida.append(
            {
                "lote_id": lt.id,
                "lote": lt.codigo,
                "estado": lt.estado,
                "fecha": lt.fecha.isoformat(),
                "vence": lt.vence.isoformat() if lt.vence else None,
                "producto_id": p.id,
                "codigo": p.codigo,
                "producto": p.nombre,
                "categoria": p.categoria,
                "unidad": p.unidad,
                "almacen_id": e.almacen_id,
                "almacen_codigo": e.almacen.codigo,
                "almacen": e.almacen.nombre,
                "cantidad": float(e.cantidad),
                "kg": float(e.cantidad * p.kg_por_unidad),
                "proveedor": lt.proveedor.nombre if lt.proveedor and con_costo else None,
                "costo": float(lt.costo) if lt.costo is not None and con_costo else None,
                "stock_minimo": float(p.stock_minimo),
            }
        )
    return salida


@r.get("/kardex")
def kardex(db: Db, producto_id: int | None = None, lote_id: int | None = None, almacen_id: int | None = None, yo: Actor = con("inventario.ver")):
    if yo.roles == {"VENTAS_LIMA"}:
        raise HTTPException(403, "Tu perfil no ve el kárdex")
    q = select(Kardex).join(Lote).order_by(Kardex.id.desc()).limit(200)
    if producto_id:
        q = q.where(Lote.producto_id == producto_id)
    if lote_id:
        q = q.where(Kardex.lote_id == lote_id)
    if almacen_id:
        q = q.where(Kardex.almacen_id == almacen_id)
    return [
        fila(k, lote=k.lote.codigo, producto=k.lote.producto.nombre, unidad=k.lote.producto.unidad, almacen=k.almacen.nombre, usuario=k.usuario.nombre)
        for k in db.scalars(q)
    ]


class Traslado(BaseModel):
    lote_id: int
    desde_id: int
    hacia_id: int
    cantidad: Decimal = Field(gt=0)


@r.post("/traslados")
def trasladar(d: Traslado, db: Db, yo: Actor = con("inventario.mover")):
    desde, hacia, lote = buscar(db, Almacen, d.desde_id), buscar(db, Almacen, d.hacia_id), buscar(db, Lote, d.lote_id, "El lote")
    regla(desde.id != hacia.id, "Elige un almacén de destino distinto")
    if yo.roles == {"GERENCIA"}:
        regla("EXTERNO" in (desde.codigo, hacia.codigo), "Gerencia solo mueve stock desde o hacia el almacén externo")
    if hacia.codigo == "TRANSITO_LIMA":
        regla(lote.producto.categoria == "PT", "A Tránsito Lima solo va producto terminado")
        regla(lote.estado == "DISPONIBLE", f"El lote {lote.codigo} todavía no está liberado")
    ref = f"{desde.nombre} → {hacia.nombre}"[:80]
    mover(db, lote, desde.id, "TRASLADO", -d.cantidad, ref, yo.id)
    mover(db, lote, hacia.id, "TRASLADO", d.cantidad, ref, yo.id)
    avisar_externo(
        db,
        [desde, hacia],
        f"{yo.usuario.nombre} movió {num(d.cantidad)} {lote.producto.unidad.lower()} de {lote.producto.nombre} ({lote.codigo}): {ref}",
        yo.id,
    )
    auditar(db, yo.id, "Trasladó stock", "lote", lote.codigo, cantidad=str(d.cantidad), ruta=ref)
    return {"ok": True}


# ---------- conteos ----------
class ConteoNuevo(BaseModel):
    lote_id: int
    almacen_id: int
    contado: Decimal = Field(ge=0)
    motivo: str | None = None


@r.get("/conteos")
def conteos(db: Db, yo: Actor = con("inventario.contar")):
    q = select(Conteo).order_by(Conteo.id.desc()).limit(50)
    return [
        fila(
            c,
            lote=c.lote.codigo,
            producto=c.lote.producto.nombre,
            unidad=c.lote.producto.unidad,
            almacen=c.almacen.nombre,
            usuario=c.usuario.nombre,
            diferencia=c.contado - c.sistema,
        )
        for c in db.scalars(q)
    ]


@r.post("/conteos")
def contar(d: ConteoNuevo, db: Db, yo: Actor = con("inventario.contar")):
    lote = buscar(db, Lote, d.lote_id, "El lote")
    e = db.get(Existencia, (d.lote_id, d.almacen_id))
    regla(e, "Ese lote no está en el almacén elegido")
    igual = e.cantidad == d.contado
    c = Conteo(**d.model_dump(), sistema=e.cantidad, usuario_id=yo.id, estado="APLICADO" if igual else "PENDIENTE")
    db.add(c)
    if not igual:
        avisar(
            db,
            "PRODUCCION",
            f"Diferencia de conteo en {lote.codigo}",
            f"{lote.producto.nombre}: sistema {num(e.cantidad)}, contado {num(d.contado)}",
            "inventario",
            "aviso",
            excepto=yo.id,
        )
    auditar(db, yo.id, "Contó el lote", "lote", lote.codigo, sistema=str(e.cantidad), contado=str(d.contado))
    return {"igual": igual}


class Decision(BaseModel):
    aplicar: bool


@r.post("/conteos/{id_}/decidir")
def decidir_conteo(id_: int, d: Decision, db: Db, yo: Actor = con("inventario.ajustar")):
    c = bloquear(db, Conteo, id_, "El conteo")
    regla(c.estado == "PENDIENTE", "El conteo ya fue decidido")
    if d.aplicar:
        e = db.get(Existencia, (c.lote_id, c.almacen_id))
        regla(e.cantidad == c.sistema, "El stock cambió después del conteo: vuelve a contar")
        mover(db, c.lote, c.almacen_id, "AJUSTE", c.contado - c.sistema, f"Conteo {c.id}", yo.id)
    c.estado = "APLICADO" if d.aplicar else "DESCARTADO"
    auditar(db, yo.id, "Aplicó el ajuste de" if d.aplicar else "Descartó el conteo de", "lote", c.lote.codigo)
    return {"ok": True}


class Bloqueo(BaseModel):
    bloquear: bool
    motivo: str = Field(min_length=4, max_length=200)


@r.post("/lotes/{id_}/bloqueo")
def bloquear_lote(id_: int, d: Bloqueo, db: Db, yo: Actor = con("inventario.ajustar")):
    lote = bloquear(db, Lote, id_, "El lote")
    regla(lote.estado == ("DISPONIBLE" if d.bloquear else "BLOQUEADO"), f"El lote está en estado {lote.estado.lower()}")
    lote.estado = "BLOQUEADO" if d.bloquear else "DISPONIBLE"
    auditar(db, yo.id, "Bloqueó el lote" if d.bloquear else "Desbloqueó el lote", "lote", lote.codigo, motivo=d.motivo)
    return {"ok": True}


# ---------- stock mínimo ----------
@r.get("/stock-minimo")
def stock_minimo(db: Db, yo: Actor = con("compras.ver")):
    return niveles(db)
