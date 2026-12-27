"""Modelo de datos. Las cantidades van en la unidad del producto; los kilos se obtienen con kg_por_unidad."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, CheckConstraint, Date, ForeignKey, Index, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, Momento

Id = Mapped[int]
Json = postgresql.JSONB().with_variant(JSON(), "sqlite")
Cant = Numeric(14, 3)
Precio = Numeric(14, 4)
Soles = Numeric(14, 2)


def pk():
    return mapped_column(primary_key=True)


def fk(tabla: str, **kw):
    return mapped_column(ForeignKey(f"{tabla}.id"), index=True, **kw)


def creado():
    return mapped_column(Momento, server_default=func.now())


# ---------- sistema ----------
class Configuracion(Base):
    __tablename__ = "configuracion"
    clave: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[dict | list | str | float | int] = mapped_column(Json)


class Correlativo(Base):
    __tablename__ = "correlativos"
    clave: Mapped[str] = mapped_column(String(60), primary_key=True)
    ultimo: Mapped[int] = mapped_column(default=0)


class Usuario(Base):
    __tablename__ = "usuarios"
    id: Id = pk()
    usuario: Mapped[str] = mapped_column(String(40), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    rol: Mapped[str] = mapped_column(String(20))
    clave_hash: Mapped[str] = mapped_column(String(200))
    correo: Mapped[str | None] = mapped_column(String(120))
    telefono: Mapped[str | None] = mapped_column(String(20))
    canal_avisos: Mapped[str] = mapped_column(String(10), default="PANTALLA")  # PANTALLA, CORREO, WHATSAPP
    activo: Mapped[bool] = mapped_column(default=True)
    debe_cambiar_clave: Mapped[bool] = mapped_column(default=False)
    intentos: Mapped[int] = mapped_column(default=0)
    bloqueado_hasta: Mapped[datetime | None] = mapped_column(Momento)


class SesionUsuario(Base):
    __tablename__ = "sesiones"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    usuario_id: Mapped[int] = fk("usuarios")
    vence: Mapped[datetime] = mapped_column(Momento)


class Cobertura(Base):
    """Vacaciones de un usuario: mientras duran, el reemplazo recibe también sus permisos."""

    __tablename__ = "coberturas"
    id: Id = pk()
    titular_id: Mapped[int] = fk("usuarios")
    reemplazo_id: Mapped[int] = fk("usuarios")
    desde: Mapped[date] = mapped_column(Date)
    hasta: Mapped[date] = mapped_column(Date)
    nota: Mapped[str | None] = mapped_column(Text)
    titular: Mapped[Usuario] = relationship(foreign_keys=[titular_id])
    reemplazo: Mapped[Usuario] = relationship(foreign_keys=[reemplazo_id])


class Auditoria(Base):
    """Historial inmutable: un disparador de la base de datos impide editar o borrar filas."""

    __tablename__ = "auditoria"
    id: Id = pk()
    momento: Mapped[datetime] = mapped_column(Momento, server_default=func.now(), index=True)
    usuario_id: Mapped[int | None] = fk("usuarios")
    accion: Mapped[str] = mapped_column(String(200))
    entidad: Mapped[str] = mapped_column(String(40))
    referencia: Mapped[str | None] = mapped_column(String(60))
    detalle: Mapped[dict | None] = mapped_column(Json)
    usuario: Mapped[Usuario | None] = relationship()


class Notificacion(Base):
    __tablename__ = "notificaciones"
    id: Id = pk()
    usuario_id: Mapped[int] = fk("usuarios")
    momento: Mapped[datetime] = creado()
    titulo: Mapped[str] = mapped_column(String(200))
    detalle: Mapped[str | None] = mapped_column(Text)
    ruta: Mapped[str] = mapped_column(String(60))
    nivel: Mapped[str] = mapped_column(String(10), default="info")  # info, ok, aviso, critico
    leida: Mapped[bool] = mapped_column(default=False)


class Mensaje(Base):
    """Bandeja de salida de correo y WhatsApp."""

    __tablename__ = "mensajes"
    id: Id = pk()
    momento: Mapped[datetime] = creado()
    canal: Mapped[str] = mapped_column(String(10))
    destino: Mapped[str] = mapped_column(String(120))
    asunto: Mapped[str] = mapped_column(String(200))
    cuerpo: Mapped[str] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")  # PENDIENTE, ENVIADO, ERROR
    intentos: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text)


class Archivo(Base):
    __tablename__ = "archivos"
    id: Id = pk()
    entidad: Mapped[str] = mapped_column(String(40))
    entidad_id: Mapped[int]
    tipo: Mapped[str] = mapped_column(String(40))
    nombre: Mapped[str] = mapped_column(String(200))
    mime: Mapped[str] = mapped_column(String(80))
    ruta: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64))
    creado_en: Mapped[datetime] = creado()
    usuario_id: Mapped[int | None] = fk("usuarios")
    __table_args__ = (Index("ix_archivos_entidad", "entidad", "entidad_id"),)


# ---------- maestros ----------
class Cliente(Base):
    __tablename__ = "clientes"
    id: Id = pk()
    documento: Mapped[str] = mapped_column(String(15), unique=True)
    nombre: Mapped[str] = mapped_column(String(160))
    tipo: Mapped[str] = mapped_column(String(30), default="MINORISTA")
    direccion: Mapped[str | None] = mapped_column(String(200))
    ubigeo: Mapped[str | None] = mapped_column(String(6))
    zona: Mapped[str] = mapped_column(String(20), default="LIMA")  # LIMA, HUANCAYO, OTRA
    telefono: Mapped[str | None] = mapped_column(String(20))
    correo: Mapped[str | None] = mapped_column(String(120))
    plazo_dias: Mapped[int] = mapped_column(default=0)
    requiere_oc: Mapped[bool] = mapped_column(default=False)
    requiere_lote: Mapped[bool] = mapped_column(default=False)
    requiere_cita: Mapped[bool] = mapped_column(default=False)
    doble_guia: Mapped[bool] = mapped_column(default=False)
    usa_portal: Mapped[bool] = mapped_column(default=False)
    dias_pago: Mapped[list] = mapped_column(Json, default=list)  # ventanas de pago del mes, p. ej. [9, 25]
    direccion_entrega: Mapped[str | None] = mapped_column(String(200))
    ubigeo_entrega: Mapped[str | None] = mapped_column(String(6))
    gestor: Mapped[str] = mapped_column(String(20), default="ADMINISTRACION")
    activo: Mapped[bool] = mapped_column(default=True)


class Proveedor(Base):
    __tablename__ = "proveedores"
    id: Id = pk()
    documento: Mapped[str] = mapped_column(String(15), unique=True)
    nombre: Mapped[str] = mapped_column(String(160))
    direccion: Mapped[str | None] = mapped_column(String(200))
    telefono: Mapped[str | None] = mapped_column(String(20))
    correo: Mapped[str | None] = mapped_column(String(120))
    plazo_dias: Mapped[int] = mapped_column(default=0)
    activo: Mapped[bool] = mapped_column(default=True)


class Producto(Base):
    __tablename__ = "productos"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    nombre: Mapped[str] = mapped_column(String(160))
    categoria: Mapped[str] = mapped_column(String(12))  # MP, PT, ENVASE, INSUMO, RECUPERABLE
    marca: Mapped[str | None] = mapped_column(String(40))
    unidad: Mapped[str] = mapped_column(String(10), default="KG")
    kg_por_unidad: Mapped[Decimal] = mapped_column(Cant, default=1)
    afecto_igv: Mapped[bool] = mapped_column(default=False)
    prefijo_lote: Mapped[str] = mapped_column(String(6), default="LT")
    dias_fumigacion: Mapped[int] = mapped_column(default=0)
    vida_util_dias: Mapped[int] = mapped_column(default=365)
    requiere_codificado: Mapped[bool] = mapped_column(default=False)
    stock_minimo: Mapped[Decimal] = mapped_column(Cant, default=0)
    stock_objetivo: Mapped[Decimal] = mapped_column(Cant, default=0)
    alerta_pct: Mapped[int] = mapped_column(default=40)  # envases: avisa al bajar a este % del objetivo
    ultimo_costo: Mapped[Decimal | None] = mapped_column(Precio)
    precio_lista: Mapped[Decimal | None] = mapped_column(Precio)  # sin IGV
    activo: Mapped[bool] = mapped_column(default=True)


class Transportista(Base):
    __tablename__ = "transportistas"
    id: Id = pk()
    documento: Mapped[str | None] = mapped_column(String(15))
    empresa: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[str] = mapped_column(String(10), default="PUBLICO")  # PUBLICO, PRIVADO, AGENCIA
    chofer: Mapped[str | None] = mapped_column(String(120))
    chofer_apellidos: Mapped[str | None] = mapped_column(String(120))
    chofer_documento: Mapped[str | None] = mapped_column(String(15))
    licencia: Mapped[str | None] = mapped_column(String(12))
    telefono: Mapped[str | None] = mapped_column(String(20))
    placa: Mapped[str | None] = mapped_column(String(10))
    tonelaje: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=10)
    carroceria: Mapped[str] = mapped_column(String(10), default="FURGON")  # FURGON, TOLDERA, AGENCIA
    tarifa_kg: Mapped[Decimal] = mapped_column(Precio, default=Decimal("0.15"))
    adicional_zona: Mapped[Decimal] = mapped_column(Precio, default=Decimal("0.05"))
    apto_cita: Mapped[bool] = mapped_column(default=False)  # habilitado para entrar al centro de distribución
    activo: Mapped[bool] = mapped_column(default=True)


class Almacen(Base):
    __tablename__ = "almacenes"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)  # PLANTA_MP, PLANTA_PT, EXTERNO, TRANSITO_LIMA
    nombre: Mapped[str] = mapped_column(String(80))
    direccion: Mapped[str | None] = mapped_column(String(200))
    ubigeo: Mapped[str | None] = mapped_column(String(6))
    capacidad_kg: Mapped[Decimal] = mapped_column(Cant, default=0)


# ---------- comercial ----------
class Pedido(Base):
    __tablename__ = "pedidos"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    cliente_id: Mapped[int] = fk("clientes")
    usuario_id: Mapped[int] = fk("usuarios")
    modalidad: Mapped[str] = mapped_column(String(15))  # PLANTA, VENTA_DIRECTA, NOTA_PEDIDO
    canal: Mapped[str] = mapped_column(String(20), default="DIRECTO")  # LIMA, CORREO, WHATSAPP, LLAMADA, DIRECTO
    creado_en: Mapped[datetime] = creado()
    fecha_entrega: Mapped[date] = mapped_column(Date)
    fecha_confirmada: Mapped[date | None] = mapped_column(Date)
    oc_cliente: Mapped[str | None] = mapped_column(String(60))
    prioridad: Mapped[int] = mapped_column(default=2)  # 1 urgente, 2 normal
    estado: Mapped[str] = mapped_column(String(15))
    proveedor_id: Mapped[int | None] = fk("proveedores")
    notas: Mapped[str | None] = mapped_column(Text)
    cliente: Mapped[Cliente] = relationship()
    usuario: Mapped[Usuario] = relationship()
    items: Mapped[list["PedidoItem"]] = relationship(back_populates="pedido", order_by="PedidoItem.id")


class PedidoItem(Base):
    __tablename__ = "pedido_items"
    id: Id = pk()
    pedido_id: Mapped[int] = fk("pedidos")
    producto_id: Mapped[int] = fk("productos")
    marca: Mapped[str | None] = mapped_column(String(40))
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    precio: Mapped[Decimal | None] = mapped_column(Precio)  # sin IGV
    costo_proveedor: Mapped[Decimal | None] = mapped_column(Precio)  # solo venta directa
    pedido: Mapped[Pedido] = relationship(back_populates="items")
    producto: Mapped[Producto] = relationship()


class Cotizacion(Base):
    __tablename__ = "cotizaciones"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    fecha: Mapped[date] = mapped_column(Date)
    vence: Mapped[date] = mapped_column(Date)
    producto_id: Mapped[int] = fk("productos")
    cliente_id: Mapped[int | None] = fk("clientes")
    origen: Mapped[str] = mapped_column(String(10), default="NACIONAL")  # NACIONAL, IMPORTADO
    costo_kg: Mapped[Decimal] = mapped_column(Precio)
    costo_fijo_kg: Mapped[Decimal] = mapped_column(Precio)
    margen_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    recargo_credito_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    flete_kg: Mapped[Decimal] = mapped_column(Precio, default=0)
    precio_contado: Mapped[Decimal] = mapped_column(Precio)  # por unidad, sin IGV
    precio_credito: Mapped[Decimal] = mapped_column(Precio)
    usuario_id: Mapped[int] = fk("usuarios")
    producto: Mapped[Producto] = relationship()
    cliente: Mapped[Cliente | None] = relationship()


# ---------- compras ----------
class Requerimiento(Base):
    __tablename__ = "requerimientos"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    creado_en: Mapped[datetime] = creado()
    producto_id: Mapped[int] = fk("productos")
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    motivo: Mapped[str | None] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")  # PENDIENTE, ATENDIDO, ANULADO
    usuario_id: Mapped[int] = fk("usuarios")
    producto: Mapped[Producto] = relationship()


class OrdenCompra(Base):
    __tablename__ = "ordenes_compra"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    proveedor_id: Mapped[int] = fk("proveedores")
    usuario_id: Mapped[int] = fk("usuarios")
    creado_en: Mapped[datetime] = creado()
    fecha_entrega: Mapped[date] = mapped_column(Date)
    tipo_flete: Mapped[str] = mapped_column(String(10), default="PROPIO")  # PROPIO, PROVEEDOR
    subtotal: Mapped[Decimal] = mapped_column(Soles)
    igv: Mapped[Decimal] = mapped_column(Soles)
    total: Mapped[Decimal] = mapped_column(Soles)
    estado: Mapped[str] = mapped_column(String(12), default="EMITIDA")  # EMITIDA, PARCIAL, RECIBIDA, OBSERVADA, VALIDADA, ANULADA
    seguimiento: Mapped[str | None] = mapped_column(String(20))  # serigrafía: DISEÑO, EN_SERIGRAFIA, EN_CAMINO
    seguimiento_desde: Mapped[date | None] = mapped_column(Date)
    notas: Mapped[str | None] = mapped_column(Text)
    proveedor: Mapped[Proveedor] = relationship()
    items: Mapped[list["OrdenCompraItem"]] = relationship(back_populates="oc", order_by="OrdenCompraItem.id")
    facturas: Mapped[list["FacturaCompra"]] = relationship(back_populates="oc")


class OrdenCompraItem(Base):
    __tablename__ = "orden_compra_items"
    id: Id = pk()
    oc_id: Mapped[int] = fk("ordenes_compra")
    producto_id: Mapped[int] = fk("productos")
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    precio: Mapped[Decimal] = mapped_column(Precio)  # sin IGV
    precio_anterior: Mapped[Decimal | None] = mapped_column(Precio)
    afecto_igv: Mapped[bool] = mapped_column(default=False)
    recibido: Mapped[Decimal] = mapped_column(Cant, default=0)
    oc: Mapped[OrdenCompra] = relationship(back_populates="items")
    producto: Mapped[Producto] = relationship()


class FacturaCompra(Base):
    __tablename__ = "facturas_compra"
    id: Id = pk()
    oc_id: Mapped[int] = fk("ordenes_compra")
    numero: Mapped[str] = mapped_column(String(30))
    fecha: Mapped[date] = mapped_column(Date)
    base: Mapped[Decimal] = mapped_column(Soles)
    igv: Mapped[Decimal] = mapped_column(Soles, default=0)
    total: Mapped[Decimal] = mapped_column(Soles)
    producto_facturado: Mapped[str | None] = mapped_column(String(160))  # cuando la factura nombra otro producto inafecto
    observacion: Mapped[str | None] = mapped_column(Text)
    validada: Mapped[bool] = mapped_column(default=False)
    oc: Mapped[OrdenCompra] = relationship(back_populates="facturas")
    __table_args__ = (UniqueConstraint("oc_id", "numero"),)


class CuentaPagar(Base):
    __tablename__ = "cuentas_pagar"
    id: Id = pk()
    proveedor_id: Mapped[int] = fk("proveedores")
    documento: Mapped[str] = mapped_column(String(60))
    fecha: Mapped[date] = mapped_column(Date)
    vence: Mapped[date] = mapped_column(Date)
    monto: Mapped[Decimal] = mapped_column(Soles)
    saldo: Mapped[Decimal] = mapped_column(Soles)
    categoria: Mapped[str] = mapped_column(String(15), default="PROVEEDOR")  # PROVEEDOR, LABORATORIO, FLETE
    oc_id: Mapped[int | None] = fk("ordenes_compra")
    pedido_id: Mapped[int | None] = fk("pedidos")
    proveedor: Mapped[Proveedor] = relationship()
    __table_args__ = (CheckConstraint("saldo >= 0", name="ck_cxp_saldo"),)


# ---------- almacén ----------
class Lote(Base):
    __tablename__ = "lotes"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(30), unique=True)
    producto_id: Mapped[int] = fk("productos")
    proveedor_id: Mapped[int | None] = fk("proveedores")
    fecha: Mapped[date] = mapped_column(Date, index=True)
    vence: Mapped[date | None] = mapped_column(Date)
    costo: Mapped[Decimal | None] = mapped_column(Precio)
    estado: Mapped[str] = mapped_column(String(12), default="DISPONIBLE")  # CUARENTENA, FUMIGACION, DISPONIBLE, BLOQUEADO, DEVUELTO
    producto: Mapped[Producto] = relationship()
    proveedor: Mapped[Proveedor | None] = relationship()


class Existencia(Base):
    __tablename__ = "existencias"
    lote_id: Mapped[int] = mapped_column(ForeignKey("lotes.id"), primary_key=True)
    almacen_id: Mapped[int] = mapped_column(ForeignKey("almacenes.id"), primary_key=True)
    cantidad: Mapped[Decimal] = mapped_column(Cant, default=0)
    lote: Mapped[Lote] = relationship()
    almacen: Mapped[Almacen] = relationship()
    __table_args__ = (CheckConstraint("cantidad >= 0", name="ck_existencia_positiva"),)


class Kardex(Base):
    """Movimientos de inventario. Inmutable, igual que la auditoría: los errores se corrigen con otro movimiento."""

    __tablename__ = "kardex"
    id: Id = pk()
    momento: Mapped[datetime] = mapped_column(Momento, server_default=func.now(), index=True)
    lote_id: Mapped[int] = fk("lotes")
    almacen_id: Mapped[int] = fk("almacenes")
    tipo: Mapped[str] = mapped_column(String(15))  # INGRESO, SALIDA, TRASLADO, PRODUCCION, CONSUMO, MERMA, AJUSTE, REVERSA
    cantidad: Mapped[Decimal] = mapped_column(Cant)  # positiva entra, negativa sale
    saldo: Mapped[Decimal] = mapped_column(Cant)
    referencia: Mapped[str] = mapped_column(String(80))
    usuario_id: Mapped[int] = fk("usuarios")
    lote: Mapped[Lote] = relationship()
    almacen: Mapped[Almacen] = relationship()
    usuario: Mapped[Usuario] = relationship()


class Recepcion(Base):
    __tablename__ = "recepciones"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    momento: Mapped[datetime] = creado()
    oc_item_id: Mapped[int] = fk("orden_compra_items")
    almacen_id: Mapped[int] = fk("almacenes")
    lote_id: Mapped[int] = fk("lotes")
    usuario_id: Mapped[int] = fk("usuarios")
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    sacos: Mapped[int | None]
    precio: Mapped[Decimal] = mapped_column(Precio)
    fuera_horario: Mapped[bool] = mapped_column(default=False)
    estado: Mapped[str] = mapped_column(String(12))  # CUARENTENA, CONFORME, DEVUELTO
    muestreo: Mapped[dict | None] = mapped_column(Json)
    muestreado_por_id: Mapped[int | None] = fk("usuarios")
    muestreado_en: Mapped[datetime | None] = mapped_column(Momento)
    devolucion: Mapped[str | None] = mapped_column(String(20))  # PROVEEDOR_RECOGE, PROVEEDOR_PAGA_FLETE
    observacion: Mapped[str | None] = mapped_column(Text)
    oc_item: Mapped[OrdenCompraItem] = relationship()
    almacen: Mapped[Almacen] = relationship()
    lote: Mapped[Lote] = relationship()
    usuario: Mapped[Usuario] = relationship(foreign_keys=[usuario_id])


class Conteo(Base):
    __tablename__ = "conteos"
    id: Id = pk()
    momento: Mapped[datetime] = creado()
    lote_id: Mapped[int] = fk("lotes")
    almacen_id: Mapped[int] = fk("almacenes")
    sistema: Mapped[Decimal] = mapped_column(Cant)
    contado: Mapped[Decimal] = mapped_column(Cant)
    motivo: Mapped[str | None] = mapped_column(Text)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")  # PENDIENTE, APLICADO, DESCARTADO
    usuario_id: Mapped[int] = fk("usuarios")
    lote: Mapped[Lote] = relationship()
    almacen: Mapped[Almacen] = relationship()
    usuario: Mapped[Usuario] = relationship()


class Fumigacion(Base):
    __tablename__ = "fumigaciones"
    id: Id = pk()
    lote_id: Mapped[int] = fk("lotes")
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    dias: Mapped[int]
    pastillas: Mapped[int | None]
    inicio: Mapped[datetime] = mapped_column(Momento)
    fin_exposicion: Mapped[datetime] = mapped_column(Momento)
    fin_ventilacion: Mapped[datetime] = mapped_column(Momento)
    destape: Mapped[datetime | None] = mapped_column(Momento)
    avisado: Mapped[bool] = mapped_column(default=False)
    usuario_id: Mapped[int] = fk("usuarios")
    lote: Mapped[Lote] = relationship()


class Certificado(Base):
    __tablename__ = "certificados"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    tipo: Mapped[str] = mapped_column(String(12))  # CALIDAD, FUMIGACION
    lote_id: Mapped[int] = fk("lotes")
    fecha: Mapped[date] = mapped_column(Date)
    datos: Mapped[dict] = mapped_column(Json)
    firmado_por_id: Mapped[int | None] = fk("usuarios")
    firmado_en: Mapped[datetime | None] = mapped_column(Momento)
    firma: Mapped[str | None] = mapped_column(String(64))
    lote: Mapped[Lote] = relationship()
    firmado_por: Mapped[Usuario | None] = relationship()


# ---------- producción ----------
class OrdenProduccion(Base):
    __tablename__ = "ordenes_produccion"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    linea: Mapped[str] = mapped_column(String(12))  # SELECCION, HARINAS, HOJUELAS, ENVASADO
    producto_id: Mapped[int] = fk("productos")
    pedido_id: Mapped[int | None] = fk("pedidos")
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    fecha: Mapped[date] = mapped_column(Date, index=True)
    horas: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    estado: Mapped[str] = mapped_column(String(12), default="PROGRAMADA")  # PROGRAMADA, EN_PROCESO, TERMINADA, ANULADA
    notas: Mapped[str | None] = mapped_column(Text)
    kg_ingreso: Mapped[Decimal | None] = mapped_column(Cant)
    cerrada_en: Mapped[datetime | None] = mapped_column(Momento)
    producto: Mapped[Producto] = relationship()
    pedido: Mapped[Pedido | None] = relationship()
    pasos: Mapped[list["PasoProduccion"]] = relationship(order_by="PasoProduccion.orden")
    consumos: Mapped[list["ConsumoProduccion"]] = relationship()
    salidas: Mapped[list["SalidaProduccion"]] = relationship()


class PasoProduccion(Base):
    __tablename__ = "pasos_produccion"
    id: Id = pk()
    op_id: Mapped[int] = fk("ordenes_produccion")
    orden: Mapped[int]
    nombre: Mapped[str] = mapped_column(String(60))
    espera_min: Mapped[int] = mapped_column(default=0)  # minutos que deben pasar desde el paso anterior (enfriado)
    hecho_en: Mapped[datetime | None] = mapped_column(Momento)
    usuario_id: Mapped[int | None] = fk("usuarios")


class ConsumoProduccion(Base):
    __tablename__ = "consumos_produccion"
    id: Id = pk()
    op_id: Mapped[int] = fk("ordenes_produccion")
    lote_id: Mapped[int] = fk("lotes")
    almacen_id: Mapped[int] = fk("almacenes")
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    kg: Mapped[Decimal] = mapped_column(Cant)
    lote: Mapped[Lote] = relationship()


class SalidaProduccion(Base):
    __tablename__ = "salidas_produccion"
    id: Id = pk()
    op_id: Mapped[int] = fk("ordenes_produccion")
    tipo: Mapped[str] = mapped_column(String(12))  # PRODUCTO, EXTRA, GRANDE, RECUPERABLE, MERMA, PERDIDA
    lote_id: Mapped[int | None] = fk("lotes")
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    kg: Mapped[Decimal] = mapped_column(Cant)
    lote: Mapped[Lote | None] = relationship()


class Rendimiento(Base):
    __tablename__ = "rendimientos"
    id: Id = pk()
    fecha: Mapped[date] = mapped_column(Date, index=True)
    empleado_id: Mapped[int] = fk("empleados")
    producto_id: Mapped[int] = fk("productos")
    lote_id: Mapped[int | None] = fk("lotes")
    actividad: Mapped[str] = mapped_column(String(40))
    inicio: Mapped[str] = mapped_column(String(5))
    fin: Mapped[str] = mapped_column(String(5))
    horas: Mapped[Decimal] = mapped_column(Numeric(6, 3))
    kg: Mapped[Decimal] = mapped_column(Cant)
    usuario_id: Mapped[int] = fk("usuarios")
    empleado: Mapped["Empleado"] = relationship()
    producto: Mapped[Producto] = relationship()
    lote: Mapped[Lote | None] = relationship()


class RecetaCosto(Base):
    """Supuestos de costeo por producto terminado. Solo sirven para costear: no fijan lo que sale en planta."""

    __tablename__ = "recetas_costo"
    id: Id = pk()
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"), unique=True)
    rendimiento_pct: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=90)  # se usa hasta tener balances reales
    envase_id: Mapped[int | None] = fk("productos")
    kg_hora: Mapped[Decimal] = mapped_column(Cant, default=40)
    kwh_kg: Mapped[Decimal] = mapped_column(Precio, default=0)
    gas_balon_kg: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=0)  # fracción de balón por kg
    recuperable_kg: Mapped[Decimal] = mapped_column(Precio, default=0)  # S/ que se recuperan por kg producido
    producto: Mapped[Producto] = relationship(foreign_keys=[producto_id])
    envase: Mapped[Producto | None] = relationship(foreign_keys=[envase_id])
    mezcla: Mapped[list["RecetaMezcla"]] = relationship(cascade="all, delete-orphan")


class RecetaMezcla(Base):
    __tablename__ = "receta_mezcla"
    id: Id = pk()
    receta_id: Mapped[int] = fk("recetas_costo")
    producto_id: Mapped[int] = fk("productos")
    pct: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    producto: Mapped[Producto] = relationship()


class FichaMaquina(Base):
    __tablename__ = "fichas_maquina"
    id: Id = pk()
    producto_id: Mapped[int] = fk("productos")
    version: Mapped[int]
    vigente: Mapped[bool] = mapped_column(default=True)
    malla: Mapped[str] = mapped_column(String(80))
    velocidad: Mapped[str] = mapped_column(String(80))
    tostado: Mapped[str] = mapped_column(String(80))
    enfriado: Mapped[str] = mapped_column(String(80))
    cuidados: Mapped[str | None] = mapped_column(Text)
    firmado_por_id: Mapped[int | None] = fk("usuarios")
    firmado_en: Mapped[datetime | None] = mapped_column(Momento)
    producto: Mapped[Producto] = relationship()
    firmado_por: Mapped[Usuario | None] = relationship()


class Reclamo(Base):
    __tablename__ = "reclamos"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    creado_en: Mapped[datetime] = creado()
    cliente_id: Mapped[int] = fk("clientes")
    lote_id: Mapped[int | None] = fk("lotes")
    comprobante_id: Mapped[int | None] = fk("comprobantes")
    motivo: Mapped[str] = mapped_column(String(20))  # ROTO, HUMEDAD, ETIQUETA, CALIDAD, FALTANTE, OTRO
    detalle: Mapped[str] = mapped_column(Text)
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    descuento: Mapped[Decimal] = mapped_column(Soles, default=0)
    decision: Mapped[str | None] = mapped_column(String(20))  # REPROCESO, MERMA_ANIMAL, LAVADO, REPOSICION, NO_PROCEDE
    estado: Mapped[str] = mapped_column(String(12), default="ABIERTO")  # ABIERTO, DECIDIDO, CERRADO
    cliente: Mapped[Cliente] = relationship()
    lote: Mapped[Lote | None] = relationship()


class Lavado(Base):
    __tablename__ = "lavados"
    id: Id = pk()
    producto_id: Mapped[int] = fk("productos")
    kg: Mapped[Decimal] = mapped_column(Cant)
    motivo: Mapped[str] = mapped_column(String(120))
    salida: Mapped[date] = mapped_column(Date)
    retorno_estimado: Mapped[date] = mapped_column(Date)
    retorno: Mapped[date | None] = mapped_column(Date)
    kg_retorno: Mapped[Decimal | None] = mapped_column(Cant)
    producto: Mapped[Producto] = relationship()


class Mantenimiento(Base):
    __tablename__ = "mantenimientos"
    id: Id = pk()
    nombre: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[str] = mapped_column(String(15))  # PREVENTIVO, CALIBRACION, LABORATORIO
    responsable: Mapped[str | None] = mapped_column(String(80))
    frecuencia_dias: Mapped[int]
    proximo: Mapped[date] = mapped_column(Date)
    ultimo: Mapped[date | None] = mapped_column(Date)
    nota: Mapped[str | None] = mapped_column(Text)


# ---------- despacho y facturación ----------
class Despacho(Base):
    __tablename__ = "despachos"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    cliente_id: Mapped[int] = fk("clientes")
    creado_en: Mapped[datetime] = creado()
    estado: Mapped[str] = mapped_column(String(15), default="POR_CARGAR")
    # POR_CARGAR, CARGADO, VALIDADO, CON_TRANSPORTE, CON_GUIA, FACTURADO, ENTREGADO
    transportista_id: Mapped[int | None] = fk("transportistas")
    zona_lejana: Mapped[bool] = mapped_column(default=False)
    cita: Mapped[datetime | None] = mapped_column(Momento)
    stock_descontado: Mapped[bool] = mapped_column(default=False)
    entregado_en: Mapped[datetime | None] = mapped_column(Momento)
    cliente: Mapped[Cliente] = relationship()
    transportista: Mapped[Transportista | None] = relationship()
    items: Mapped[list["DespachoItem"]] = relationship(order_by="DespachoItem.id")
    guias: Mapped[list["Guia"]] = relationship(back_populates="despacho", order_by="Guia.id")
    citas: Mapped[list["CambioCita"]] = relationship(order_by="CambioCita.id")
    pedidos: Mapped[list["DespachoPedido"]] = relationship()


class DespachoPedido(Base):
    __tablename__ = "despacho_pedidos"
    despacho_id: Mapped[int] = mapped_column(ForeignKey("despachos.id"), primary_key=True)
    pedido_id: Mapped[int] = mapped_column(ForeignKey("pedidos.id"), primary_key=True)
    pedido: Mapped[Pedido] = relationship()


class DespachoItem(Base):
    __tablename__ = "despacho_items"
    id: Id = pk()
    despacho_id: Mapped[int] = fk("despachos")
    pedido_item_id: Mapped[int] = fk("pedido_items")
    lote_id: Mapped[int] = fk("lotes")
    almacen_id: Mapped[int] = fk("almacenes")
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    pedido_item: Mapped[PedidoItem] = relationship()
    lote: Mapped[Lote] = relationship()
    almacen: Mapped[Almacen] = relationship()


class CambioCita(Base):
    __tablename__ = "cambios_cita"
    id: Id = pk()
    despacho_id: Mapped[int] = fk("despachos")
    momento: Mapped[datetime] = creado()
    cita: Mapped[datetime] = mapped_column(Momento)
    motivo: Mapped[str | None] = mapped_column(Text)
    usuario_id: Mapped[int] = fk("usuarios")


class Guia(Base):
    __tablename__ = "guias"
    id: Id = pk()
    despacho_id: Mapped[int] = fk("despachos")
    serie: Mapped[str] = mapped_column(String(4))
    numero: Mapped[int]
    tipo: Mapped[str] = mapped_column(String(10))  # VENTA, TRASLADO
    fecha: Mapped[date] = mapped_column(Date)
    partida: Mapped[dict] = mapped_column(Json)
    llegada: Mapped[dict] = mapped_column(Json)
    transporte: Mapped[dict] = mapped_column(Json)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")  # PENDIENTE, ENVIADA, ACEPTADA, RECHAZADA, ANULADA
    respuesta: Mapped[dict | None] = mapped_column(Json)
    motivo_anulacion: Mapped[str | None] = mapped_column(Text)
    despacho: Mapped[Despacho] = relationship(back_populates="guias")
    __table_args__ = (UniqueConstraint("serie", "numero"),)


class Comprobante(Base):
    __tablename__ = "comprobantes"
    id: Id = pk()
    tipo: Mapped[str] = mapped_column(String(12))  # FACTURA, BOLETA, NC, ND, NOTA_PEDIDO
    serie: Mapped[str] = mapped_column(String(4))
    numero: Mapped[int]
    fecha: Mapped[date] = mapped_column(Date, index=True)
    cliente_id: Mapped[int] = fk("clientes")
    despacho_id: Mapped[int | None] = fk("despachos")
    pedido_id: Mapped[int | None] = fk("pedidos")
    referencia_id: Mapped[int | None] = fk("comprobantes")  # documento que modifica una NC o ND
    motivo: Mapped[str | None] = mapped_column(String(30))
    oc_cliente: Mapped[str | None] = mapped_column(String(60))
    lotes: Mapped[str | None] = mapped_column(String(200))
    al_credito: Mapped[bool] = mapped_column(default=True)
    gravado: Mapped[Decimal] = mapped_column(Soles, default=0)
    exonerado: Mapped[Decimal] = mapped_column(Soles, default=0)
    igv: Mapped[Decimal] = mapped_column(Soles, default=0)
    total: Mapped[Decimal] = mapped_column(Soles)
    saldo: Mapped[Decimal] = mapped_column(Soles)
    vence: Mapped[date | None] = mapped_column(Date)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")
    # PENDIENTE, ENVIADA, ACEPTADA, RECHAZADA, ANULADA, INTERNO (nota de pedido)
    respuesta: Mapped[dict | None] = mapped_column(Json)
    portal_estado: Mapped[str | None] = mapped_column(String(12))  # POR_SUBIR, SUBIDO, APROBADO, OBSERVADO
    portal_checklist: Mapped[list] = mapped_column(Json, default=list)
    portal_aprobado: Mapped[date | None] = mapped_column(Date)
    cliente: Mapped[Cliente] = relationship()
    referencia: Mapped["Comprobante | None"] = relationship(remote_side=[id])
    items: Mapped[list["ComprobanteItem"]] = relationship(order_by="ComprobanteItem.id")
    __table_args__ = (
        UniqueConstraint("tipo", "serie", "numero"),
        CheckConstraint("saldo >= 0", name="ck_comprobante_saldo"),
    )

    @property
    def codigo(self) -> str:
        return f"{self.serie}-{self.numero:05d}"


class ComprobanteItem(Base):
    __tablename__ = "comprobante_items"
    id: Id = pk()
    comprobante_id: Mapped[int] = fk("comprobantes")
    producto_id: Mapped[int | None] = fk("productos")
    descripcion: Mapped[str] = mapped_column(String(200))
    unidad: Mapped[str] = mapped_column(String(10), default="NIU")
    cantidad: Mapped[Decimal] = mapped_column(Cant)
    precio: Mapped[Decimal] = mapped_column(Precio)  # sin IGV
    afecto_igv: Mapped[bool] = mapped_column(default=False)
    subtotal: Mapped[Decimal] = mapped_column(Soles)
    igv: Mapped[Decimal] = mapped_column(Soles, default=0)
    costo: Mapped[Decimal | None] = mapped_column(Soles)  # costo estándar del momento, para el margen
    producto: Mapped[Producto | None] = relationship()


# ---------- finanzas ----------
class CuentaBancaria(Base):
    __tablename__ = "cuentas_bancarias"
    id: Id = pk()
    nombre: Mapped[str] = mapped_column(String(80), unique=True)
    moneda: Mapped[str] = mapped_column(String(3), default="PEN")
    saldo_inicial: Mapped[Decimal] = mapped_column(Soles, default=0)
    es_detraccion: Mapped[bool] = mapped_column(default=False)
    activa: Mapped[bool] = mapped_column(default=True)


class MovimientoBanco(Base):
    __tablename__ = "movimientos_banco"
    id: Id = pk()
    cuenta_id: Mapped[int] = fk("cuentas_bancarias")
    fecha: Mapped[date] = mapped_column(Date, index=True)
    monto: Mapped[Decimal] = mapped_column(Soles)  # positivo abono, negativo cargo
    descripcion: Mapped[str] = mapped_column(String(200))
    operacion: Mapped[str | None] = mapped_column(String(40))
    por_aplicar: Mapped[Decimal] = mapped_column(Soles, default=0)
    cliente_id: Mapped[int | None] = fk("clientes")
    cuenta: Mapped[CuentaBancaria] = relationship()
    cliente: Mapped[Cliente | None] = relationship()
    __table_args__ = (CheckConstraint("por_aplicar >= 0", name="ck_mov_por_aplicar"),)


class Aplicacion(Base):
    """Cuánto de un abono bancario paga cada comprobante. Permite abonos parciales."""

    __tablename__ = "aplicaciones"
    id: Id = pk()
    movimiento_id: Mapped[int] = fk("movimientos_banco")
    comprobante_id: Mapped[int] = fk("comprobantes")
    monto: Mapped[Decimal] = mapped_column(Soles)
    momento: Mapped[datetime] = creado()
    movimiento: Mapped[MovimientoBanco] = relationship()
    comprobante: Mapped[Comprobante] = relationship()


class Detraccion(Base):
    __tablename__ = "detracciones"
    id: Id = pk()
    comprobante_id: Mapped[int] = fk("comprobantes")
    tipo: Mapped[str] = mapped_column(String(12))  # DETRACCION, RETENCION
    monto: Mapped[Decimal] = mapped_column(Soles)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")  # PENDIENTE, REGULARIZADA
    constancia: Mapped[str | None] = mapped_column(String(40))
    fecha: Mapped[date | None] = mapped_column(Date)
    comprobante: Mapped[Comprobante] = relationship()


class Prestamo(Base):
    __tablename__ = "prestamos"
    id: Id = pk()
    entidad: Mapped[str] = mapped_column(String(80))
    cuota: Mapped[Decimal] = mapped_column(Soles)
    cuotas_total: Mapped[int]
    cuotas_pagadas: Mapped[int] = mapped_column(default=0)
    proximo_vencimiento: Mapped[date] = mapped_column(Date)


class Obligacion(Base):
    """Calendario tributario: IGV, renta, EsSalud, ONP, fraccionamiento."""

    __tablename__ = "obligaciones"
    id: Id = pk()
    nombre: Mapped[str] = mapped_column(String(120))
    periodo: Mapped[str] = mapped_column(String(7))
    vence: Mapped[date] = mapped_column(Date)
    monto: Mapped[Decimal | None] = mapped_column(Soles)
    pagado: Mapped[bool] = mapped_column(default=False)


class PlanillaPago(Base):
    __tablename__ = "planillas_pago"
    id: Id = pk()
    semana: Mapped[str] = mapped_column(String(8), unique=True)  # 2026-S51
    estado: Mapped[str] = mapped_column(String(12), default="BORRADOR")  # BORRADOR, PROPUESTA, APROBADA, PAGADA
    aprobada_por_id: Mapped[int | None] = fk("usuarios")
    aprobada_en: Mapped[datetime | None] = mapped_column(Momento)
    pagos: Mapped[list["Pago"]] = relationship(back_populates="planilla", order_by="Pago.prioridad, Pago.id")


class Pago(Base):
    __tablename__ = "pagos"
    id: Id = pk()
    planilla_id: Mapped[int] = fk("planillas_pago")
    prioridad: Mapped[int]  # 1 SUNAT, 2 planilla, 3 préstamos, 4 proveedores
    beneficiario: Mapped[str] = mapped_column(String(160))
    categoria: Mapped[str] = mapped_column(String(15), default="PROVEEDOR")
    propuesto: Mapped[Decimal] = mapped_column(Soles)
    aprobado: Mapped[Decimal | None] = mapped_column(Soles)
    cuenta_id: Mapped[int | None] = fk("cuentas_bancarias")
    operacion: Mapped[str | None] = mapped_column(String(40))
    pagado_en: Mapped[datetime | None] = mapped_column(Momento)
    auditado: Mapped[bool] = mapped_column(default=False)
    cuenta_pagar_id: Mapped[int | None] = fk("cuentas_pagar")
    obligacion_id: Mapped[int | None] = fk("obligaciones")
    prestamo_id: Mapped[int | None] = fk("prestamos")
    planilla: Mapped[PlanillaPago] = relationship(back_populates="pagos")
    cuenta: Mapped[CuentaBancaria | None] = relationship()


class CajaChica(Base):
    __tablename__ = "caja_chica"
    id: Id = pk()
    fecha: Mapped[date] = mapped_column(Date)
    concepto: Mapped[str] = mapped_column(String(160))
    categoria: Mapped[str] = mapped_column(String(15))  # FLETE_INTERNO, OTROS, REPOSICION
    monto: Mapped[Decimal] = mapped_column(Soles)  # la reposición suma, lo demás resta
    usuario_id: Mapped[int] = fk("usuarios")


class Tramite(Base):
    __tablename__ = "tramites"
    id: Id = pk()
    nombre: Mapped[str] = mapped_column(String(160))
    entidad: Mapped[str] = mapped_column(String(80))
    tipo: Mapped[str] = mapped_column(String(15))  # ALQUILER, BANCO, SERVICIO, RECLAMO, CARTA
    vence: Mapped[date | None] = mapped_column(Date)
    requiere_firma: Mapped[bool] = mapped_column(default=False)
    firmado_por_id: Mapped[int | None] = fk("usuarios")
    firmado_en: Mapped[datetime | None] = mapped_column(Momento)
    estado: Mapped[str] = mapped_column(String(12), default="ABIERTO")  # ABIERTO, CERRADO
    nota: Mapped[str | None] = mapped_column(Text)
    creado_en: Mapped[datetime] = creado()


# ---------- personal ----------
class Empleado(Base):
    __tablename__ = "empleados"
    id: Id = pk()
    documento: Mapped[str] = mapped_column(String(15), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    area: Mapped[str] = mapped_column(String(12))  # PLANTA, SUPERVISION, JEFATURA
    puesto: Mapped[str] = mapped_column(String(80))
    marcaciones_dia: Mapped[int] = mapped_column(default=5)  # planta 5, supervisión 4, jefaturas 2
    sueldo: Mapped[Decimal] = mapped_column(Soles)
    ingreso: Mapped[date] = mapped_column(Date)
    pension: Mapped[str] = mapped_column(String(4), default="ONP")  # ONP, AFP
    pension_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=13)
    telefono: Mapped[str | None] = mapped_column(String(20))
    activo: Mapped[bool] = mapped_column(default=True)


class Marcacion(Base):
    __tablename__ = "marcaciones"
    id: Id = pk()
    empleado_id: Mapped[int] = fk("empleados")
    momento: Mapped[datetime] = mapped_column(Momento, index=True)
    archivo_id: Mapped[int | None] = fk("archivos")
    empleado: Mapped[Empleado] = relationship()
    __table_args__ = (UniqueConstraint("empleado_id", "momento"),)


class Permiso(Base):
    __tablename__ = "permisos"
    id: Id = pk()
    empleado_id: Mapped[int] = fk("empleados")
    motivo: Mapped[str] = mapped_column(String(160))
    desde: Mapped[date] = mapped_column(Date)
    hasta: Mapped[date] = mapped_column(Date)
    con_goce: Mapped[bool] = mapped_column(default=True)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE")  # PENDIENTE, APROBADO, RECHAZADO
    decidido_por_id: Mapped[int | None] = fk("usuarios")
    empleado: Mapped[Empleado] = relationship()
    decidido_por: Mapped[Usuario | None] = relationship()


class AprobacionHoras(Base):
    """Horas extra aprobadas: por día para planta y supervisión, por semana (exceso de 48 h) para jefaturas."""

    __tablename__ = "aprobaciones_horas"
    id: Id = pk()
    empleado_id: Mapped[int] = fk("empleados")
    fecha: Mapped[date] = mapped_column(Date)  # el día, o el lunes de la semana en jefaturas
    horas: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    bono: Mapped[Decimal] = mapped_column(Soles, default=0)
    usuario_id: Mapped[int] = fk("usuarios")
    empleado: Mapped[Empleado] = relationship()
    __table_args__ = (UniqueConstraint("empleado_id", "fecha"),)


class Contratacion(Base):
    __tablename__ = "contrataciones"
    id: Id = pk()
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    creado_en: Mapped[datetime] = creado()
    puesto: Mapped[str] = mapped_column(String(80))
    area: Mapped[str] = mapped_column(String(12))
    fecha_ingreso: Mapped[date] = mapped_column(Date)
    sueldo: Mapped[Decimal | None] = mapped_column(Soles)
    estado: Mapped[str] = mapped_column(String(12), default="SOLICITADA")  # SOLICITADA, APROBADA, RECHAZADA, COMPLETADA
    checklist: Mapped[dict] = mapped_column(Json, default=dict)
    documento: Mapped[str | None] = mapped_column(String(15))
    nombre: Mapped[str | None] = mapped_column(String(120))
    empleado_id: Mapped[int | None] = fk("empleados")
