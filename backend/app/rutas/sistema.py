"""Sesión, usuarios, coberturas, auditoría, avisos, ajustes y archivos."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Cookie, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, func, or_, select, update

from ..config import ajustes
from ..db import Db, fila, hoy
from ..modelos import (
    Archivo,
    Auditoria,
    Cliente,
    Cobertura,
    Comprobante,
    Despacho,
    Lote,
    Mensaje,
    Notificacion,
    OrdenCompra,
    OrdenProduccion,
    Pedido,
    Producto,
    Recepcion,
    Usuario,
)
from ..permisos import PERMISOS, ROLES
from ..seguridad import (
    CLAVE_MINIMA,
    COOKIE,
    Actor,
    Sesionado,
    cerrar_sesiones,
    clave_correcta,
    con,
    hash_clave,
    iniciar_sesion,
)
from ..servicios.alertas import alertas_de
from ..servicios.comunes import (
    CONFIG_BASE,
    auditar,
    avisar,
    buscar,
    config,
    entregar_archivo,
    guardar_archivo,
    guardar_config,
    leer_subida,
    regla,
)

r = APIRouter(tags=["sistema"])
Rol = Literal["GERENCIA", "PRODUCCION", "SUPERVISION", "ADMINISTRACION", "VENTAS_LIMA"]


class Ingreso(BaseModel):
    usuario: str
    clave: str


@r.post("/sesion")
def entrar(d: Ingreso, db: Db, request: Request, response: Response):
    if request.headers.get("x-requested-with") != "valle":
        raise HTTPException(403, "Solicitud no válida")
    token, u = iniciar_sesion(db, d.usuario, d.clave)
    auditar(db, u.id, "Inició sesión", "usuario", u.usuario)
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=ajustes().cookie_segura, max_age=ajustes().sesion_horas * 3600)
    return {"debe_cambiar_clave": u.debe_cambiar_clave}


@r.delete("/yo/sesion")
def salir(yo: Sesionado, db: Db, response: Response):
    cerrar_sesiones(db, yo.id)
    response.delete_cookie(COOKIE)
    return {"ok": True}


@r.get("/yo")
def yo_soy(yo: Sesionado, db: Db):
    sin_leer = db.scalar(select(func.count()).select_from(Notificacion).where(Notificacion.usuario_id == yo.id, ~Notificacion.leida))
    return {
        **fila(yo.usuario, "clave_hash", "intentos", "bloqueado_hasta"),
        "rol_nombre": ROLES[yo.usuario.rol],
        "cubre": sorted(yo.roles - {yo.usuario.rol}),
        "permisos": sorted(yo.permisos),
        "avisos_sin_leer": sin_leer,
        "sunat": ajustes().sunat_proveedor,
        "empresa": config(db, "empresa")["razon_social"],
        "igv_pct": config(db, "igv_pct"),
        "hoy": hoy().isoformat(),
    }


class CambioClave(BaseModel):
    actual: str
    nueva: str = Field(min_length=CLAVE_MINIMA)


@r.post("/yo/clave")
def cambiar_clave(d: CambioClave, yo: Sesionado, db: Db, vg_sesion: Annotated[str | None, Cookie()] = None):
    u = yo.usuario
    regla(clave_correcta(d.actual, u.clave_hash), "La contraseña actual no es correcta")
    regla(d.nueva != d.actual, "La contraseña nueva debe ser distinta")
    u.clave_hash, u.debe_cambiar_clave = hash_clave(d.nueva), False
    cerrar_sesiones(db, u.id, excepto=vg_sesion)
    auditar(db, u.id, "Cambió su contraseña", "usuario", u.usuario)
    return {"ok": True}


# ---------- avisos ----------
@r.get("/avisos")
def avisos(yo: Sesionado, db: Db):
    q = select(Notificacion).where(Notificacion.usuario_id == yo.id).order_by(Notificacion.id.desc()).limit(40)
    return {"alertas": alertas_de(db, yo), "avisos": [fila(n) for n in db.scalars(q)]}


@r.post("/avisos/leidos")
def leer_avisos(yo: Sesionado, db: Db):
    db.execute(update(Notificacion).where(Notificacion.usuario_id == yo.id, ~Notificacion.leida).values(leida=True))
    return {"ok": True}


# ---------- usuarios ----------
class UsuarioNuevo(BaseModel):
    usuario: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9._-]+$")
    nombre: str = Field(min_length=2, max_length=120)
    rol: Rol
    correo: str | None = None
    telefono: str | None = Field(None, pattern=r"^\d{9,15}$")
    canal_avisos: Literal["PANTALLA", "CORREO", "WHATSAPP"] = "PANTALLA"
    clave: str = Field(min_length=CLAVE_MINIMA)


class UsuarioCambio(BaseModel):
    nombre: str | None = Field(None, min_length=2, max_length=120)
    rol: Rol | None = None
    correo: str | None = None
    telefono: str | None = Field(None, pattern=r"^\d{9,15}$")
    canal_avisos: Literal["PANTALLA", "CORREO", "WHATSAPP"] | None = None
    activo: bool | None = None
    clave: str | None = Field(None, min_length=CLAVE_MINIMA)


def _ver_usuario(u: Usuario) -> dict:
    return fila(u, "clave_hash", "intentos", rol_nombre=ROLES[u.rol])


@r.get("/usuarios")
def usuarios(db: Db, yo: Actor = con("usuarios.admin")):
    matriz = [{"permiso": p, "roles": sorted(q)} for p, q in PERMISOS.items()]
    return {"usuarios": [_ver_usuario(u) for u in db.scalars(select(Usuario).order_by(Usuario.nombre))], "roles": ROLES, "matriz": matriz}


@r.post("/usuarios")
def crear_usuario(d: UsuarioNuevo, db: Db, yo: Actor = con("usuarios.admin")):
    regla(not db.scalar(select(Usuario).where(Usuario.usuario == d.usuario)), "Ese nombre de usuario ya existe")
    u = Usuario(**d.model_dump(exclude={"clave"}), clave_hash=hash_clave(d.clave), debe_cambiar_clave=True)
    db.add(u)
    db.flush()
    auditar(db, yo.id, "Creó el usuario", "usuario", u.usuario, rol=u.rol)
    return _ver_usuario(u)


@r.patch("/usuarios/{id_}")
def editar_usuario(id_: int, d: UsuarioCambio, db: Db, yo: Actor = con("usuarios.admin")):
    u = buscar(db, Usuario, id_, "El usuario")
    cambios = d.model_dump(exclude_unset=True, exclude={"clave"})
    if cambios.get("activo") is False or cambios.get("rol", u.rol) != u.rol:
        regla(u.id != yo.id, "No puedes desactivarte ni cambiar tu propio perfil")
    for k, v in cambios.items():
        setattr(u, k, v)
    if d.clave:
        u.clave_hash, u.debe_cambiar_clave, u.bloqueado_hasta, u.intentos = hash_clave(d.clave), True, None, 0
    if d.clave or cambios.get("activo") is False:
        cerrar_sesiones(db, u.id)
    auditar(db, yo.id, "Restableció la clave de" if d.clave else "Editó el usuario", "usuario", u.usuario, **cambios)
    return _ver_usuario(u)


class CoberturaNueva(BaseModel):
    titular_id: int
    reemplazo_id: int
    desde: date
    hasta: date
    nota: str | None = None


JEFATURAS = {"PRODUCCION", "ADMINISTRACION"}


@r.get("/coberturas")
def coberturas(db: Db, yo: Actor = con("usuarios.admin")):
    q = select(Cobertura).order_by(Cobertura.desde.desc())
    return [
        fila(c, titular=c.titular.nombre, titular_rol=ROLES[c.titular.rol], reemplazo=c.reemplazo.nombre, activa=c.desde <= hoy() <= c.hasta)
        for c in db.scalars(q)
    ]


@r.post("/coberturas")
def crear_cobertura(d: CoberturaNueva, db: Db, yo: Actor = con("usuarios.admin")):
    regla(d.hasta >= d.desde, "La fecha final es anterior a la inicial")
    regla(d.titular_id != d.reemplazo_id, "El reemplazo debe ser otra persona")
    titular, reemplazo = buscar(db, Usuario, d.titular_id, "El titular"), buscar(db, Usuario, d.reemplazo_id, "El reemplazo")
    cruces = list(db.scalars(select(Cobertura).where(Cobertura.desde <= d.hasta, Cobertura.hasta >= d.desde)))
    regla(all(c.titular_id not in (titular.id, reemplazo.id) for c in cruces), "El titular o su reemplazo ya tienen vacaciones registradas en esas fechas")
    regla(all(c.reemplazo_id != titular.id for c in cruces), "Esa persona está cubriendo a otra en esas fechas")
    if titular.rol in JEFATURAS:
        regla(all(c.titular.rol not in JEFATURAS for c in cruces), "Producción y Administración nunca pueden salir de vacaciones a la vez")
    c = Cobertura(**d.model_dump())
    db.add(c)
    db.flush()
    auditar(db, yo.id, "Registró vacaciones con cobertura", "cobertura", titular.usuario, reemplazo=reemplazo.usuario, desde=str(d.desde), hasta=str(d.hasta))
    avisar(
        db,
        [titular.rol, reemplazo.rol],
        f"{reemplazo.nombre} cubrirá a {titular.nombre}",
        f"Del {d.desde:%d/%m} al {d.hasta:%d/%m}. Recibirá sus permisos solo en esas fechas.",
        "panel",
    )
    return fila(c)


@r.delete("/coberturas/{id_}")
def quitar_cobertura(id_: int, db: Db, yo: Actor = con("usuarios.admin")):
    c = buscar(db, Cobertura, id_, "La cobertura")
    auditar(db, yo.id, "Quitó la cobertura", "cobertura", c.titular.usuario, desde=str(c.desde), hasta=str(c.hasta))
    db.delete(c)
    return {"ok": True}


@r.get("/auditoria")
def auditoria(db: Db, q: str = "", antes: int | None = None, yo: Actor = con("usuarios.admin")):
    s = select(Auditoria).order_by(Auditoria.id.desc()).limit(60)
    if antes:
        s = s.where(Auditoria.id < antes)
    if q:
        s = s.where(
            or_(
                Auditoria.accion.icontains(q, autoescape=True),
                Auditoria.referencia.icontains(q, autoescape=True),
                Auditoria.entidad.icontains(q, autoescape=True),
            )
        )
    return [fila(a, usuario=a.usuario.nombre if a.usuario else "Sistema") for a in db.scalars(s)]


@r.get("/ajustes")
def ver_ajustes(db: Db, yo: Actor = con("usuarios.admin")):
    a = ajustes()
    pendientes = db.scalar(select(func.count()).select_from(Mensaje).where(Mensaje.estado != "ENVIADO"))
    return {
        "ajustes": {k: config(db, k) for k in CONFIG_BASE},
        "integraciones": {"sunat": a.sunat_proveedor, "correo": bool(a.smtp_host), "whatsapp": bool(a.whatsapp_url), "mensajes_pendientes": pendientes},
    }


class Ajuste(BaseModel):
    valor: Any


@r.put("/ajustes/{clave}")
def cambiar_ajuste(clave: str, d: Ajuste, db: Db, yo: Actor = con("usuarios.admin")):
    guardar_config(db, clave, d.valor)
    auditar(db, yo.id, "Cambió un ajuste", "ajuste", clave, valor=d.valor)
    return {"ok": True}


# ---------- archivos ----------
# Entidad -> permiso para ver y para adjuntar.
ENTIDADES = {
    "comprobante": ("facturacion.ver", "facturacion.emitir"),
    "factura_compra": ("compras.ver", "compras.validar"),
    "pedido": ("pedidos.ver", "pedidos.crear"),
    "tramite": ("tramites.ver", "tramites.editar"),
    "estado_cuenta": ("contabilidad.ver", "contabilidad.editar"),
    "pago": ("pagos.ver", "pagos.ejecutar"),
    "mantenimiento": ("mantenimiento.ver", "mantenimiento.editar"),
    "reclamo": ("reclamos.ver", "reclamos.crear"),
    "contratacion": ("personal.ver", "contratacion.gestionar"),
    "huellero": ("personal.ver", "personal.importar"),
}


def _exigir_archivo(yo: Actor, entidad: str, escribir: bool = False) -> None:
    if entidad not in ENTIDADES:
        raise HTTPException(404, "Tipo de registro desconocido")
    # Ventas Lima ve comprobantes de Lima, no los sustentos; producción solo ve pagos de laboratorio.
    if entidad in ("comprobante", "pago") and not yo.roles & {"GERENCIA", "ADMINISTRACION"}:
        raise HTTPException(403, "Tu perfil no tiene acceso a estos archivos")
    yo.exigir(ENTIDADES[entidad][escribir])


@r.get("/archivos")
def listar_archivos(entidad: str, entidad_id: int, yo: Sesionado, db: Db):
    _exigir_archivo(yo, entidad)
    q = select(Archivo).where(Archivo.entidad == entidad, Archivo.entidad_id == entidad_id).order_by(Archivo.id.desc())
    return [fila(a, "ruta") for a in db.scalars(q)]


@r.post("/archivos")
def subir_archivo(
    archivo: UploadFile, entidad: Annotated[str, Form()], entidad_id: Annotated[int, Form()], tipo: Annotated[str, Form(max_length=40)], yo: Sesionado, db: Db
):
    _exigir_archivo(yo, entidad, escribir=True)
    datos = leer_subida(archivo)
    a = guardar_archivo(db, datos, archivo.filename, entidad, entidad_id, tipo, yo.id)
    auditar(db, yo.id, "Adjuntó un archivo", entidad, str(entidad_id), nombre=a.nombre, tipo=tipo)
    return fila(a, "ruta")


@r.get("/archivos/{id_}")
def bajar_archivo(id_: int, yo: Sesionado, db: Db):
    a = buscar(db, Archivo, id_, "El archivo")
    _exigir_archivo(yo, a.entidad)
    return entregar_archivo(a)


# ---------- búsqueda ----------
@r.get("/buscar")
def buscar_todo(q: str, yo: Sesionado, db: Db):
    if len(q.strip()) < 2:
        return []
    q, salida = q.strip(), []

    def agregar(permiso, consulta, tipo, ruta, texto):
        if yo.puede(permiso):
            for x in db.scalars(consulta.limit(6)):
                titulo, detalle = texto(x)
                salida.append({"tipo": tipo, "ruta": ruta, "id": x.id, "titulo": titulo, "detalle": detalle})

    def tiene(campo):
        return campo.icontains(q, autoescape=True)

    solo_lima = yo.roles == {"VENTAS_LIMA"}
    pedidos = select(Pedido).join(Cliente).where(or_(tiene(Pedido.codigo), tiene(Pedido.oc_cliente), tiene(Cliente.nombre)))
    clientes = select(Cliente).where(or_(tiene(Cliente.nombre), tiene(Cliente.documento)))
    comprobantes = (
        select(Comprobante)
        .join(Cliente)
        .where(or_(tiene(func.concat(Comprobante.serie, "-", func.lpad(cast(Comprobante.numero, String), 5, "0"))), tiene(Comprobante.oc_cliente)))
    )
    if solo_lima:
        pedidos, comprobantes = pedidos.where(Cliente.zona == "LIMA"), comprobantes.where(Cliente.zona == "LIMA")
        clientes = clientes.where(Cliente.zona == "LIMA")
    agregar("pedidos.ver", pedidos.order_by(Pedido.id.desc()), "Pedido", "pedidos", lambda x: (x.codigo, x.cliente.nombre))
    agregar("clientes.ver", clientes, "Cliente", "clientes", lambda x: (x.nombre, x.documento))
    agregar("facturacion.ver", comprobantes.order_by(Comprobante.id.desc()), "Comprobante", "facturacion", lambda x: (x.codigo, x.cliente.nombre))
    if not solo_lima:
        agregar("inventario.ver", select(Lote).where(tiene(Lote.codigo)), "Lote", "inventario", lambda x: (x.codigo, x.producto.nombre))
    agregar("compras.ver", select(OrdenCompra).where(tiene(OrdenCompra.codigo)), "Orden de compra", "compras", lambda x: (x.codigo, x.proveedor.nombre))
    agregar("recepcion.ver", select(Recepcion).where(tiene(Recepcion.codigo)), "Ingreso", "recepcion", lambda x: (x.codigo, x.lote.producto.nombre))
    agregar("despachos.ver", select(Despacho).where(tiene(Despacho.codigo)), "Despacho", "despachos", lambda x: (x.codigo, x.cliente.nombre))
    agregar(
        "produccion.ver",
        select(OrdenProduccion).join(Producto).where(or_(tiene(OrdenProduccion.codigo), tiene(Producto.nombre))).order_by(OrdenProduccion.id.desc()),
        "Orden de producción",
        "produccion",
        lambda x: (x.codigo, x.producto.nombre),
    )
    return salida
