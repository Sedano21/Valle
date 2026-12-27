"""Clientes, proveedores, productos, transportistas, almacenes e importación desde las plantillas de Excel."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select

from ..db import Db, fila, hoy
from ..modelos import (
    Almacen,
    Cliente,
    Comprobante,
    CuentaPagar,
    Existencia,
    Lote,
    Producto,
    Proveedor,
    Transportista,
)
from ..seguridad import Actor, Sesionado, con
from ..servicios.almacen import almacen, codigo_lote, mover
from ..servicios.comunes import auditar, buscar, leer_subida, regla
from ..servicios.excel import leer_tabla, texto

r = APIRouter(tags=["maestros"])
Documento = Annotated[str, StringConstraints(pattern=r"^\d{8}$|^\d{11}$")]
Ubigeo = Annotated[str, StringConstraints(pattern=r"^\d{6}$")]
Telefono = Annotated[str, StringConstraints(pattern=r"^\d{9,15}$")]


class ClienteDatos(BaseModel):
    documento: Documento
    nombre: str = Field(min_length=2, max_length=160)
    tipo: str = Field("MINORISTA", max_length=30)
    direccion: str | None = Field(None, max_length=200)
    ubigeo: Ubigeo | None = None
    zona: Literal["LIMA", "HUANCAYO", "OTRA"] = "LIMA"
    telefono: Telefono | None = None
    correo: str | None = Field(None, max_length=120)
    plazo_dias: int = Field(0, ge=0, le=180)
    requiere_oc: bool = False
    requiere_lote: bool = False
    requiere_cita: bool = False
    doble_guia: bool = False
    usa_portal: bool = False
    dias_pago: list[Annotated[int, Field(ge=1, le=31)]] = []
    direccion_entrega: str | None = Field(None, max_length=200)
    ubigeo_entrega: Ubigeo | None = None
    gestor: Literal["ADMINISTRACION", "GERENCIA", "VENTAS_LIMA"] = "ADMINISTRACION"
    activo: bool = True


class ProveedorDatos(BaseModel):
    documento: Documento
    nombre: str = Field(min_length=2, max_length=160)
    direccion: str | None = Field(None, max_length=200)
    telefono: Telefono | None = None
    correo: str | None = Field(None, max_length=120)
    plazo_dias: int = Field(0, ge=0, le=180)
    activo: bool = True


class ProductoDatos(BaseModel):
    codigo: str = Field(min_length=2, max_length=20)
    nombre: str = Field(min_length=2, max_length=160)
    categoria: Literal["MP", "PT", "ENVASE", "INSUMO", "RECUPERABLE"]
    marca: str | None = Field(None, max_length=40)
    unidad: Literal["KG", "BOLSA", "SACO", "UND", "CAJA"] = "KG"
    kg_por_unidad: Decimal = Field(Decimal(1), ge=0)
    afecto_igv: bool = False
    prefijo_lote: str = Field("LT", pattern=r"^[A-Z]{1,6}$")
    dias_fumigacion: int = Field(0, ge=0, le=5)
    vida_util_dias: int = Field(365, ge=1)
    requiere_codificado: bool = False
    stock_minimo: Decimal = Field(Decimal(0), ge=0)
    stock_objetivo: Decimal = Field(Decimal(0), ge=0)
    alerta_pct: int = Field(40, ge=1, le=100)
    precio_lista: Decimal | None = Field(None, ge=0)
    activo: bool = True


class TransportistaDatos(BaseModel):
    documento: Documento | None = None
    empresa: str = Field(min_length=2, max_length=120)
    tipo: Literal["PUBLICO", "PRIVADO", "AGENCIA"] = "PUBLICO"
    chofer: str | None = Field(None, max_length=120)
    chofer_apellidos: str | None = Field(None, max_length=120)
    chofer_documento: Annotated[str, StringConstraints(pattern=r"^\d{8,12}$")] | None = None
    licencia: str | None = Field(None, max_length=12)
    telefono: Telefono | None = None
    placa: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{3}-?[A-Z0-9]{3,4}$")] | None = None
    tonelaje: Decimal = Field(Decimal(10), gt=0)
    carroceria: Literal["FURGON", "TOLDERA", "AGENCIA"] = "FURGON"
    tarifa_kg: Decimal = Field(Decimal("0.15"), ge=0)
    adicional_zona: Decimal = Field(Decimal("0.05"), ge=0)
    apto_cita: bool = False
    activo: bool = True


def _guardar(db, yo: Actor, modelo, datos: BaseModel, id_: int | None, unico: str | None, nombre: str):
    valores = datos.model_dump()
    if unico and valores.get(unico):
        otro = db.scalar(select(modelo).where(getattr(modelo, unico) == valores[unico]))
        regla(not otro or otro.id == id_, f"Ya existe otro registro con {unico} {valores[unico]}")
    obj = buscar(db, modelo, id_, nombre) if id_ else modelo()
    cambios = {k: str(v) for k, v in valores.items() if id_ and getattr(obj, k) != v}
    for k, v in valores.items():
        setattr(obj, k, v)
    db.add(obj)
    db.flush()
    auditar(
        db,
        yo.id,
        f"{'Editó' if id_ else 'Creó'} {nombre[0].lower()}{nombre[1:]}",
        modelo.__tablename__,
        (getattr(obj, "codigo", None) or getattr(obj, "nombre", None) or obj.empresa)[:60],
        **cambios,
    )
    return fila(obj)


@r.get("/clientes")
def clientes(yo: Sesionado, db: Db, todos: bool = False):
    # Producción necesita los nombres para programar y registrar reclamos, pero no los saldos.
    q = select(Cliente).order_by(Cliente.nombre)
    if not todos:
        q = q.where(Cliente.activo)
    if yo.roles == {"VENTAS_LIMA"}:
        q = q.where(Cliente.zona == "LIMA")
    if not yo.puede("clientes.ver"):
        return [{"id": c.id, "nombre": c.nombre} for c in db.scalars(q)]
    saldos = dict(
        db.execute(
            select(Comprobante.cliente_id, func.sum(Comprobante.saldo))
            .where(
                Comprobante.tipo.in_(["FACTURA", "BOLETA", "NOTA_PEDIDO", "ND"]),
                Comprobante.estado.not_in(["RECHAZADA", "ANULADA"]),
            )
            .group_by(Comprobante.cliente_id)
        ).all()
    )
    return [fila(c, saldo=saldos.get(c.id, 0)) for c in db.scalars(q)]


@r.post("/clientes")
def crear_cliente(d: ClienteDatos, db: Db, yo: Actor = con("clientes.editar")):
    return _guardar(db, yo, Cliente, d, None, "documento", "El cliente")


@r.put("/clientes/{id_}")
def editar_cliente(id_: int, d: ClienteDatos, db: Db, yo: Actor = con("clientes.editar")):
    return _guardar(db, yo, Cliente, d, id_, "documento", "El cliente")


@r.get("/proveedores")
def proveedores(db: Db, yo: Actor = con("compras.ver")):
    return [fila(p) for p in db.scalars(select(Proveedor).where(Proveedor.activo).order_by(Proveedor.nombre))]


@r.post("/proveedores")
def crear_proveedor(d: ProveedorDatos, db: Db, yo: Actor = con("clientes.editar")):
    return _guardar(db, yo, Proveedor, d, None, "documento", "El proveedor")


@r.put("/proveedores/{id_}")
def editar_proveedor(id_: int, d: ProveedorDatos, db: Db, yo: Actor = con("clientes.editar")):
    return _guardar(db, yo, Proveedor, d, id_, "documento", "El proveedor")


@r.get("/productos")
def productos(yo: Sesionado, db: Db, categoria: str | None = None):
    q = select(Producto).where(Producto.activo).order_by(Producto.nombre)
    if categoria:
        q = q.where(Producto.categoria.in_(categoria.split(",")))
    stock = dict(
        db.execute(select(Lote.producto_id, func.sum(Existencia.cantidad)).join(Existencia).where(Lote.estado == "DISPONIBLE").group_by(Lote.producto_id)).all()
    )
    ocultos = [] if yo.puede("costeo.ver") or yo.puede("compras.ver") else ["ultimo_costo"]
    return [fila(p, *ocultos, stock=stock.get(p.id, 0)) for p in db.scalars(q)]


@r.post("/productos")
def crear_producto(d: ProductoDatos, db: Db, yo: Actor = con("productos.editar")):
    return _guardar(db, yo, Producto, d, None, "codigo", "El producto")


@r.put("/productos/{id_}")
def editar_producto(id_: int, d: ProductoDatos, db: Db, yo: Actor = con("productos.editar")):
    p = buscar(db, Producto, id_, "El producto")
    if p.unidad != d.unidad or p.kg_por_unidad != d.kg_por_unidad:
        regla(
            not db.scalar(select(Lote.id).where(Lote.producto_id == id_).limit(1)), "El producto ya tiene lotes: crea otro código para cambiar la presentación"
        )
    return _guardar(db, yo, Producto, d, id_, "codigo", "El producto")


@r.get("/transportistas")
def transportistas(db: Db, yo: Actor = con("despachos.ver")):
    return [fila(t) for t in db.scalars(select(Transportista).where(Transportista.activo).order_by(Transportista.empresa))]


@r.post("/transportistas")
def crear_transportista(d: TransportistaDatos, db: Db, yo: Actor = con("transportistas.editar")):
    return _guardar(db, yo, Transportista, d, None, None, "El transportista")


@r.put("/transportistas/{id_}")
def editar_transportista(id_: int, d: TransportistaDatos, db: Db, yo: Actor = con("transportistas.editar")):
    return _guardar(db, yo, Transportista, d, id_, None, "El transportista")


@r.get("/almacenes")
def almacenes(yo: Sesionado, db: Db):
    return [fila(a) for a in db.scalars(select(Almacen).order_by(Almacen.id))]


class AlmacenDatos(BaseModel):
    nombre: str = Field(min_length=2, max_length=80)
    direccion: str | None = Field(None, max_length=200)
    ubigeo: Ubigeo | None = None
    capacidad_kg: Decimal = Field(ge=0)


@r.put("/almacenes/{id_}")
def editar_almacen(id_: int, d: AlmacenDatos, db: Db, yo: Actor = con("usuarios.admin")):
    return _guardar(db, yo, Almacen, d, id_, None, "El almacén")


# ---------- importación ----------
def _persona(f: dict) -> str:
    nombre = texto(f.get("razonsocial"))
    if nombre:
        return nombre
    return " ".join(x for x in (texto(f.get(k)) for k in ("apellidopaterno", "apellidomaterno", "primernombre", "segundonombre")) if x)


def _documento(v) -> str:
    d = texto(v)
    return d.zfill(8) if d.isdigit() and 6 <= len(d) < 8 else d


def _numero(v) -> Decimal:
    try:
        n = Decimal(texto(v).replace(",", "") or "0")
    except InvalidOperation as e:
        raise ValueError(f"«{v}» no es un número") from e
    if not n.is_finite():
        raise ValueError(f"«{v}» no es un número")
    return n


def _fecha(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(texto(v), formato).date()
        except ValueError:
            continue
    return None


def _importar_cliente(db, f, yo):
    doc = _documento(f.get("documentoidentidad"))
    if db.scalar(select(Cliente).where(Cliente.documento == doc)):
        return "repetido"
    depto = texto(f.get("departamento")).upper()
    d = ClienteDatos(
        documento=doc,
        nombre=_persona(f),
        tipo=texto(f.get("tiporelacion")).upper() or "MINORISTA",
        direccion=texto(f.get("direccion")) or None,
        zona="LIMA" if depto == "LIMA" else "HUANCAYO" if depto.startswith("JUN") else "OTRA",
    )
    db.add(Cliente(**d.model_dump()))


def _importar_proveedor(db, f, yo):
    doc = _documento(f.get("documentoidentidad"))
    if db.scalar(select(Proveedor).where(Proveedor.documento == doc)):
        return "repetido"
    tel = "".join(c for c in texto(f.get("telefonomovil")) if c.isdigit())
    d = ProveedorDatos(
        documento=doc,
        nombre=_persona(f),
        direccion=texto(f.get("direccion")) or None,
        telefono=tel if 9 <= len(tel) <= 15 else None,
        correo=texto(f.get("email")) or None,
    )
    db.add(Proveedor(**d.model_dump()))


def _importar_inventario(db, f, yo):
    cod, cantidad = texto(f.get("codigo")).upper(), _numero(f.get("cantidad"))
    if not cod:
        raise ValueError("falta el código")
    nombre, lugar = texto(f.get("articulo")), texto(f.get("almacen")).upper()
    p = db.scalar(select(Producto).where(Producto.codigo == cod))
    if p and db.scalar(select(Lote.id).where(Lote.producto_id == p.id).limit(1)):
        return "repetido"
    es_pt = "TERMINADO" in lugar
    if not p:
        unidad = {"BOLSAS": "BOLSA", "SACOS": "SACO", "KG": "KG", "KILOGRAMOS": "KG", "CAJAS": "CAJA"}.get(texto(f.get("unidad")).upper(), "UND")
        d = ProductoDatos(
            codigo=cod,
            nombre=nombre,
            categoria="PT" if es_pt else "MP" if "PRIMA" in lugar else "INSUMO",
            unidad=unidad,
            kg_por_unidad=_kg_del_nombre(nombre) if unidad != "KG" else Decimal(1),
            dias_fumigacion=5 if "PRIMA" in lugar else 0,
        )
        p = Producto(**d.model_dump())
        db.add(p)
        db.flush()
    if cantidad > 0:
        costo = _numero(f.get("costototalsoles"))
        lote = Lote(codigo=codigo_lote(db, p, hoy()), producto_id=p.id, fecha=hoy(), costo=costo / cantidad if costo else None)
        db.add(lote)
        db.flush()
        mover(db, lote, almacen(db, "PLANTA_PT" if es_pt else "PLANTA_MP").id, "INGRESO", cantidad, "Inventario inicial", yo.id)


def _kg_del_nombre(nombre: str) -> Decimal:
    """«… X 180G» → 0.180 · «… X 5KG» → 5. Sin peso en el nombre devuelve 1."""
    m = re.search(r"X\s*([\d.]+)\s*(KG|G)\b", nombre.upper())
    if not m:
        return Decimal(1)
    n = Decimal(m[1])
    return n if m[2] == "KG" else n / 1000


def _importar_cobrar(db, f, yo):
    doc, saldo = _documento(f.get("ruc/dni")), _numero(f.get("saldo"))
    c = db.scalar(select(Cliente).where(Cliente.documento == doc))
    if not c:
        raise ValueError(f"el cliente {doc or 'sin documento'} no está en el maestro")
    if texto(f.get("moneda")).upper().startswith("D"):
        raise ValueError("está en dólares: regístralo a mano en soles")
    serie, numero, emision = texto(f.get("serie comprobante")), int(_numero(f.get("numero comprobante"))), _fecha(f.get("fecha emision"))
    if not (serie and numero and emision and saldo > 0):
        raise ValueError("falta serie, número, fecha o saldo")
    if db.scalar(select(Comprobante).where(Comprobante.tipo == "FACTURA", Comprobante.serie == serie, Comprobante.numero == numero)):
        return "repetido"
    db.add(
        Comprobante(
            tipo="FACTURA",
            serie=serie[:4],
            numero=numero,
            fecha=emision,
            cliente_id=c.id,
            total=saldo,
            saldo=saldo,
            exonerado=saldo,
            vence=_fecha(f.get("vencimiento")) or emision,
            estado="ACEPTADA",
            motivo="SALDO_INICIAL",
        )
    )


def _importar_pagar(db, f, yo):
    doc, saldo = _documento(f.get("ruc/dni")), _numero(f.get("saldo"))
    nombre = texto(f.get("proveedor"))
    p = (
        db.scalar(select(Proveedor).where(Proveedor.documento == doc))
        if doc
        else db.scalar(select(Proveedor).where(func.upper(Proveedor.nombre) == nombre.upper()))
    )
    if not p:
        raise ValueError(f"el proveedor {nombre or doc} no está en el maestro")
    if texto(f.get("moneda")).upper().startswith("D"):
        raise ValueError("está en dólares: regístralo a mano en soles")
    if saldo <= 0:
        raise ValueError("falta el saldo")
    documento = texto(f.get("numero comprobante")) or "Saldo inicial"
    if db.scalar(select(CuentaPagar).where(CuentaPagar.proveedor_id == p.id, CuentaPagar.documento == documento)):
        return "repetido"
    emision = _fecha(f.get("fecha emision")) or hoy()
    db.add(CuentaPagar(proveedor_id=p.id, documento=documento, fecha=emision, vence=_fecha(f.get("vencimiento")) or emision, monto=saldo, saldo=saldo))


IMPORTADORES = {
    "clientes": (_importar_cliente, "documentoidentidad"),
    "proveedores": (_importar_proveedor, "documentoidentidad"),
    "inventario": (_importar_inventario, "codigo"),
    "cuentas-cobrar": (_importar_cobrar, "saldo"),
    "cuentas-pagar": (_importar_pagar, "saldo"),
}


@r.post("/importar/{tipo}")
def importar(tipo: str, archivo: UploadFile, db: Db, yo: Actor = con("importar.maestros")):
    """Carga una plantilla. Las filas con error se informan y no impiden cargar las demás."""
    if tipo not in IMPORTADORES:
        raise HTTPException(404, "Plantilla desconocida")
    funcion, clave = IMPORTADORES[tipo]
    filas = leer_tabla(leer_subida(archivo, {".xlsx", ".csv"}), archivo.filename)
    if not filas or clave not in filas[0]:
        raise HTTPException(422, f"No es la plantilla de {tipo}: falta la columna «{clave}»")
    creados, repetidos, errores = 0, 0, []
    for n, f in enumerate(filas, 2):
        if not texto(f.get(clave)):
            continue
        try:
            with db.begin_nested():
                if funcion(db, f, yo) == "repetido":
                    repetidos += 1
                else:
                    creados += 1
        except HTTPException as e:
            errores.append({"fila": n, "error": e.detail})
        except ValueError as e:  # incluye los errores de validación de Pydantic
            detalle = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()) if hasattr(e, "errors") else str(e)
            errores.append({"fila": n, "error": detalle})
    auditar(db, yo.id, "Importó una plantilla", tipo, archivo.filename[:60], creados=creados, errores=len(errores))
    return {"creados": creados, "repetidos": repetidos, "errores": errores}
