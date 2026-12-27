"""Esquema inicial

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "almacenes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("nombre", sa.String(length=80), nullable=False),
        sa.Column("direccion", sa.String(length=200), nullable=True),
        sa.Column("ubigeo", sa.String(length=6), nullable=True),
        sa.Column("capacidad_kg", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_table(
        "clientes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("documento", sa.String(length=15), nullable=False),
        sa.Column("nombre", sa.String(length=160), nullable=False),
        sa.Column("tipo", sa.String(length=30), nullable=False),
        sa.Column("direccion", sa.String(length=200), nullable=True),
        sa.Column("ubigeo", sa.String(length=6), nullable=True),
        sa.Column("zona", sa.String(length=20), nullable=False),
        sa.Column("telefono", sa.String(length=20), nullable=True),
        sa.Column("correo", sa.String(length=120), nullable=True),
        sa.Column("plazo_dias", sa.Integer(), nullable=False),
        sa.Column("requiere_oc", sa.Boolean(), nullable=False),
        sa.Column("requiere_lote", sa.Boolean(), nullable=False),
        sa.Column("requiere_cita", sa.Boolean(), nullable=False),
        sa.Column("doble_guia", sa.Boolean(), nullable=False),
        sa.Column("usa_portal", sa.Boolean(), nullable=False),
        sa.Column("dias_pago", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("direccion_entrega", sa.String(length=200), nullable=True),
        sa.Column("ubigeo_entrega", sa.String(length=6), nullable=True),
        sa.Column("gestor", sa.String(length=20), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("documento"),
    )
    op.create_table(
        "configuracion",
        sa.Column("clave", sa.String(length=60), nullable=False),
        sa.Column("valor", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("clave"),
    )
    op.create_table(
        "correlativos",
        sa.Column("clave", sa.String(length=60), nullable=False),
        sa.Column("ultimo", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("clave"),
    )
    op.create_table(
        "cuentas_bancarias",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=80), nullable=False),
        sa.Column("moneda", sa.String(length=3), nullable=False),
        sa.Column("saldo_inicial", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("es_detraccion", sa.Boolean(), nullable=False),
        sa.Column("activa", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("nombre"),
    )
    op.create_table(
        "empleados",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("documento", sa.String(length=15), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("area", sa.String(length=12), nullable=False),
        sa.Column("puesto", sa.String(length=80), nullable=False),
        sa.Column("marcaciones_dia", sa.Integer(), nullable=False),
        sa.Column("sueldo", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("ingreso", sa.Date(), nullable=False),
        sa.Column("pension", sa.String(length=4), nullable=False),
        sa.Column("pension_pct", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("telefono", sa.String(length=20), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("documento"),
    )
    op.create_table(
        "mantenimientos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("tipo", sa.String(length=15), nullable=False),
        sa.Column("responsable", sa.String(length=80), nullable=True),
        sa.Column("frecuencia_dias", sa.Integer(), nullable=False),
        sa.Column("proximo", sa.Date(), nullable=False),
        sa.Column("ultimo", sa.Date(), nullable=True),
        sa.Column("nota", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "mensajes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("canal", sa.String(length=10), nullable=False),
        sa.Column("destino", sa.String(length=120), nullable=False),
        sa.Column("asunto", sa.String(length=200), nullable=False),
        sa.Column("cuerpo", sa.Text(), nullable=False),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("intentos", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "obligaciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("periodo", sa.String(length=7), nullable=False),
        sa.Column("vence", sa.Date(), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("pagado", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "prestamos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entidad", sa.String(length=80), nullable=False),
        sa.Column("cuota", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("cuotas_total", sa.Integer(), nullable=False),
        sa.Column("cuotas_pagadas", sa.Integer(), nullable=False),
        sa.Column("proximo_vencimiento", sa.Date(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "productos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("nombre", sa.String(length=160), nullable=False),
        sa.Column("categoria", sa.String(length=12), nullable=False),
        sa.Column("marca", sa.String(length=40), nullable=True),
        sa.Column("unidad", sa.String(length=10), nullable=False),
        sa.Column("kg_por_unidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("afecto_igv", sa.Boolean(), nullable=False),
        sa.Column("prefijo_lote", sa.String(length=6), nullable=False),
        sa.Column("dias_fumigacion", sa.Integer(), nullable=False),
        sa.Column("vida_util_dias", sa.Integer(), nullable=False),
        sa.Column("requiere_codificado", sa.Boolean(), nullable=False),
        sa.Column("stock_minimo", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("stock_objetivo", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("alerta_pct", sa.Integer(), nullable=False),
        sa.Column("ultimo_costo", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("precio_lista", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_table(
        "proveedores",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("documento", sa.String(length=15), nullable=False),
        sa.Column("nombre", sa.String(length=160), nullable=False),
        sa.Column("direccion", sa.String(length=200), nullable=True),
        sa.Column("telefono", sa.String(length=20), nullable=True),
        sa.Column("correo", sa.String(length=120), nullable=True),
        sa.Column("plazo_dias", sa.Integer(), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("documento"),
    )
    op.create_table(
        "transportistas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("documento", sa.String(length=15), nullable=True),
        sa.Column("empresa", sa.String(length=120), nullable=False),
        sa.Column("tipo", sa.String(length=10), nullable=False),
        sa.Column("chofer", sa.String(length=120), nullable=True),
        sa.Column("chofer_apellidos", sa.String(length=120), nullable=True),
        sa.Column("chofer_documento", sa.String(length=15), nullable=True),
        sa.Column("licencia", sa.String(length=12), nullable=True),
        sa.Column("telefono", sa.String(length=20), nullable=True),
        sa.Column("placa", sa.String(length=10), nullable=True),
        sa.Column("tonelaje", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("carroceria", sa.String(length=10), nullable=False),
        sa.Column("tarifa_kg", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("adicional_zona", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("apto_cita", sa.Boolean(), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "usuarios",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("usuario", sa.String(length=40), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("rol", sa.String(length=20), nullable=False),
        sa.Column("clave_hash", sa.String(length=200), nullable=False),
        sa.Column("correo", sa.String(length=120), nullable=True),
        sa.Column("telefono", sa.String(length=20), nullable=True),
        sa.Column("canal_avisos", sa.String(length=10), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.Column("debe_cambiar_clave", sa.Boolean(), nullable=False),
        sa.Column("intentos", sa.Integer(), nullable=False),
        sa.Column("bloqueado_hasta", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("usuario"),
    )
    op.create_table(
        "aprobaciones_horas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empleado_id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("horas", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("bono", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["empleado_id"],
            ["empleados.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("empleado_id", "fecha"),
    )
    op.create_index(op.f("ix_aprobaciones_horas_empleado_id"), "aprobaciones_horas", ["empleado_id"], unique=False)
    op.create_index(op.f("ix_aprobaciones_horas_usuario_id"), "aprobaciones_horas", ["usuario_id"], unique=False)
    op.create_table(
        "archivos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("entidad", sa.String(length=40), nullable=False),
        sa.Column("entidad_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=40), nullable=False),
        sa.Column("nombre", sa.String(length=200), nullable=False),
        sa.Column("mime", sa.String(length=80), nullable=False),
        sa.Column("ruta", sa.String(length=200), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_archivos_entidad", "archivos", ["entidad", "entidad_id"], unique=False)
    op.create_index(op.f("ix_archivos_usuario_id"), "archivos", ["usuario_id"], unique=False)
    op.create_table(
        "auditoria",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.Column("accion", sa.String(length=200), nullable=False),
        sa.Column("entidad", sa.String(length=40), nullable=False),
        sa.Column("referencia", sa.String(length=60), nullable=True),
        sa.Column("detalle", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_auditoria_momento"), "auditoria", ["momento"], unique=False)
    op.create_index(op.f("ix_auditoria_usuario_id"), "auditoria", ["usuario_id"], unique=False)
    op.create_table(
        "caja_chica",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("concepto", sa.String(length=160), nullable=False),
        sa.Column("categoria", sa.String(length=15), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_caja_chica_usuario_id"), "caja_chica", ["usuario_id"], unique=False)
    op.create_table(
        "coberturas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("titular_id", sa.Integer(), nullable=False),
        sa.Column("reemplazo_id", sa.Integer(), nullable=False),
        sa.Column("desde", sa.Date(), nullable=False),
        sa.Column("hasta", sa.Date(), nullable=False),
        sa.Column("nota", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["reemplazo_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["titular_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_coberturas_reemplazo_id"), "coberturas", ["reemplazo_id"], unique=False)
    op.create_index(op.f("ix_coberturas_titular_id"), "coberturas", ["titular_id"], unique=False)
    op.create_table(
        "contrataciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("puesto", sa.String(length=80), nullable=False),
        sa.Column("area", sa.String(length=12), nullable=False),
        sa.Column("fecha_ingreso", sa.Date(), nullable=False),
        sa.Column("sueldo", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("checklist", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("documento", sa.String(length=15), nullable=True),
        sa.Column("nombre", sa.String(length=120), nullable=True),
        sa.Column("empleado_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["empleado_id"],
            ["empleados.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_contrataciones_empleado_id"), "contrataciones", ["empleado_id"], unique=False)
    op.create_table(
        "cotizaciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("vence", sa.Date(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("cliente_id", sa.Integer(), nullable=True),
        sa.Column("origen", sa.String(length=10), nullable=False),
        sa.Column("costo_kg", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("costo_fijo_kg", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("margen_pct", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("recargo_credito_pct", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("flete_kg", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("precio_contado", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("precio_credito", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["cliente_id"],
            ["clientes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_cotizaciones_cliente_id"), "cotizaciones", ["cliente_id"], unique=False)
    op.create_index(op.f("ix_cotizaciones_producto_id"), "cotizaciones", ["producto_id"], unique=False)
    op.create_index(op.f("ix_cotizaciones_usuario_id"), "cotizaciones", ["usuario_id"], unique=False)
    op.create_table(
        "despachos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("cliente_id", sa.Integer(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("estado", sa.String(length=15), nullable=False),
        sa.Column("transportista_id", sa.Integer(), nullable=True),
        sa.Column("zona_lejana", sa.Boolean(), nullable=False),
        sa.Column("cita", sa.DateTime(timezone=True), nullable=True),
        sa.Column("stock_descontado", sa.Boolean(), nullable=False),
        sa.Column("entregado_en", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["cliente_id"],
            ["clientes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["transportista_id"],
            ["transportistas.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_despachos_cliente_id"), "despachos", ["cliente_id"], unique=False)
    op.create_index(op.f("ix_despachos_transportista_id"), "despachos", ["transportista_id"], unique=False)
    op.create_table(
        "fichas_maquina",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("vigente", sa.Boolean(), nullable=False),
        sa.Column("malla", sa.String(length=80), nullable=False),
        sa.Column("velocidad", sa.String(length=80), nullable=False),
        sa.Column("tostado", sa.String(length=80), nullable=False),
        sa.Column("enfriado", sa.String(length=80), nullable=False),
        sa.Column("cuidados", sa.Text(), nullable=True),
        sa.Column("firmado_por_id", sa.Integer(), nullable=True),
        sa.Column("firmado_en", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["firmado_por_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fichas_maquina_firmado_por_id"), "fichas_maquina", ["firmado_por_id"], unique=False)
    op.create_index(op.f("ix_fichas_maquina_producto_id"), "fichas_maquina", ["producto_id"], unique=False)
    op.create_table(
        "lavados",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("kg", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("motivo", sa.String(length=120), nullable=False),
        sa.Column("salida", sa.Date(), nullable=False),
        sa.Column("retorno_estimado", sa.Date(), nullable=False),
        sa.Column("retorno", sa.Date(), nullable=True),
        sa.Column("kg_retorno", sa.Numeric(precision=14, scale=3), nullable=True),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_lavados_producto_id"), "lavados", ["producto_id"], unique=False)
    op.create_table(
        "lotes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=30), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("proveedor_id", sa.Integer(), nullable=True),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("vence", sa.Date(), nullable=True),
        sa.Column("costo", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["proveedor_id"],
            ["proveedores.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_lotes_fecha"), "lotes", ["fecha"], unique=False)
    op.create_index(op.f("ix_lotes_producto_id"), "lotes", ["producto_id"], unique=False)
    op.create_index(op.f("ix_lotes_proveedor_id"), "lotes", ["proveedor_id"], unique=False)
    op.create_table(
        "movimientos_banco",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cuenta_id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("descripcion", sa.String(length=200), nullable=False),
        sa.Column("operacion", sa.String(length=40), nullable=True),
        sa.Column("por_aplicar", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("cliente_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("por_aplicar >= 0", name="ck_mov_por_aplicar"),
        sa.ForeignKeyConstraint(
            ["cliente_id"],
            ["clientes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas_bancarias.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_movimientos_banco_cliente_id"), "movimientos_banco", ["cliente_id"], unique=False)
    op.create_index(op.f("ix_movimientos_banco_cuenta_id"), "movimientos_banco", ["cuenta_id"], unique=False)
    op.create_index(op.f("ix_movimientos_banco_fecha"), "movimientos_banco", ["fecha"], unique=False)
    op.create_table(
        "notificaciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("titulo", sa.String(length=200), nullable=False),
        sa.Column("detalle", sa.Text(), nullable=True),
        sa.Column("ruta", sa.String(length=60), nullable=False),
        sa.Column("nivel", sa.String(length=10), nullable=False),
        sa.Column("leida", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_notificaciones_usuario_id"), "notificaciones", ["usuario_id"], unique=False)
    op.create_table(
        "ordenes_compra",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("proveedor_id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("fecha_entrega", sa.Date(), nullable=False),
        sa.Column("tipo_flete", sa.String(length=10), nullable=False),
        sa.Column("subtotal", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("igv", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("seguimiento", sa.String(length=20), nullable=True),
        sa.Column("seguimiento_desde", sa.Date(), nullable=True),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["proveedor_id"],
            ["proveedores.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_ordenes_compra_proveedor_id"), "ordenes_compra", ["proveedor_id"], unique=False)
    op.create_index(op.f("ix_ordenes_compra_usuario_id"), "ordenes_compra", ["usuario_id"], unique=False)
    op.create_table(
        "pedidos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("cliente_id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("modalidad", sa.String(length=15), nullable=False),
        sa.Column("canal", sa.String(length=20), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("fecha_entrega", sa.Date(), nullable=False),
        sa.Column("fecha_confirmada", sa.Date(), nullable=True),
        sa.Column("oc_cliente", sa.String(length=60), nullable=True),
        sa.Column("prioridad", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(length=15), nullable=False),
        sa.Column("proveedor_id", sa.Integer(), nullable=True),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["cliente_id"],
            ["clientes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["proveedor_id"],
            ["proveedores.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_pedidos_cliente_id"), "pedidos", ["cliente_id"], unique=False)
    op.create_index(op.f("ix_pedidos_proveedor_id"), "pedidos", ["proveedor_id"], unique=False)
    op.create_index(op.f("ix_pedidos_usuario_id"), "pedidos", ["usuario_id"], unique=False)
    op.create_table(
        "permisos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empleado_id", sa.Integer(), nullable=False),
        sa.Column("motivo", sa.String(length=160), nullable=False),
        sa.Column("desde", sa.Date(), nullable=False),
        sa.Column("hasta", sa.Date(), nullable=False),
        sa.Column("con_goce", sa.Boolean(), nullable=False),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("decidido_por_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["decidido_por_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["empleado_id"],
            ["empleados.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_permisos_decidido_por_id"), "permisos", ["decidido_por_id"], unique=False)
    op.create_index(op.f("ix_permisos_empleado_id"), "permisos", ["empleado_id"], unique=False)
    op.create_table(
        "planillas_pago",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("semana", sa.String(length=8), nullable=False),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("aprobada_por_id", sa.Integer(), nullable=True),
        sa.Column("aprobada_en", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["aprobada_por_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("semana"),
    )
    op.create_index(op.f("ix_planillas_pago_aprobada_por_id"), "planillas_pago", ["aprobada_por_id"], unique=False)
    op.create_table(
        "recetas_costo",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("rendimiento_pct", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("envase_id", sa.Integer(), nullable=True),
        sa.Column("kg_hora", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("kwh_kg", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("gas_balon_kg", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column("recuperable_kg", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.ForeignKeyConstraint(
            ["envase_id"],
            ["productos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("producto_id"),
    )
    op.create_index(op.f("ix_recetas_costo_envase_id"), "recetas_costo", ["envase_id"], unique=False)
    op.create_table(
        "requerimientos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_requerimientos_producto_id"), "requerimientos", ["producto_id"], unique=False)
    op.create_index(op.f("ix_requerimientos_usuario_id"), "requerimientos", ["usuario_id"], unique=False)
    op.create_table(
        "sesiones",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("vence", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index(op.f("ix_sesiones_usuario_id"), "sesiones", ["usuario_id"], unique=False)
    op.create_table(
        "tramites",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=160), nullable=False),
        sa.Column("entidad", sa.String(length=80), nullable=False),
        sa.Column("tipo", sa.String(length=15), nullable=False),
        sa.Column("vence", sa.Date(), nullable=True),
        sa.Column("requiere_firma", sa.Boolean(), nullable=False),
        sa.Column("firmado_por_id", sa.Integer(), nullable=True),
        sa.Column("firmado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("nota", sa.Text(), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["firmado_por_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tramites_firmado_por_id"), "tramites", ["firmado_por_id"], unique=False)
    op.create_table(
        "cambios_cita",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("despacho_id", sa.Integer(), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("cita", sa.DateTime(timezone=True), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["despacho_id"],
            ["despachos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cambios_cita_despacho_id"), "cambios_cita", ["despacho_id"], unique=False)
    op.create_index(op.f("ix_cambios_cita_usuario_id"), "cambios_cita", ["usuario_id"], unique=False)
    op.create_table(
        "certificados",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("datos", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("firmado_por_id", sa.Integer(), nullable=True),
        sa.Column("firmado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("firma", sa.String(length=64), nullable=True),
        sa.ForeignKeyConstraint(
            ["firmado_por_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_certificados_firmado_por_id"), "certificados", ["firmado_por_id"], unique=False)
    op.create_index(op.f("ix_certificados_lote_id"), "certificados", ["lote_id"], unique=False)
    op.create_table(
        "comprobantes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        sa.Column("serie", sa.String(length=4), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("cliente_id", sa.Integer(), nullable=False),
        sa.Column("despacho_id", sa.Integer(), nullable=True),
        sa.Column("pedido_id", sa.Integer(), nullable=True),
        sa.Column("referencia_id", sa.Integer(), nullable=True),
        sa.Column("motivo", sa.String(length=30), nullable=True),
        sa.Column("oc_cliente", sa.String(length=60), nullable=True),
        sa.Column("lotes", sa.String(length=200), nullable=True),
        sa.Column("al_credito", sa.Boolean(), nullable=False),
        sa.Column("gravado", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("exonerado", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("igv", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("saldo", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("vence", sa.Date(), nullable=True),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("respuesta", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("portal_estado", sa.String(length=12), nullable=True),
        sa.Column("portal_checklist", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("portal_aprobado", sa.Date(), nullable=True),
        sa.CheckConstraint("saldo >= 0", name="ck_comprobante_saldo"),
        sa.ForeignKeyConstraint(
            ["cliente_id"],
            ["clientes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["despacho_id"],
            ["despachos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["pedido_id"],
            ["pedidos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["referencia_id"],
            ["comprobantes.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tipo", "serie", "numero"),
    )
    op.create_index(op.f("ix_comprobantes_cliente_id"), "comprobantes", ["cliente_id"], unique=False)
    op.create_index(op.f("ix_comprobantes_despacho_id"), "comprobantes", ["despacho_id"], unique=False)
    op.create_index(op.f("ix_comprobantes_fecha"), "comprobantes", ["fecha"], unique=False)
    op.create_index(op.f("ix_comprobantes_pedido_id"), "comprobantes", ["pedido_id"], unique=False)
    op.create_index(op.f("ix_comprobantes_referencia_id"), "comprobantes", ["referencia_id"], unique=False)
    op.create_table(
        "conteos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=False),
        sa.Column("almacen_id", sa.Integer(), nullable=False),
        sa.Column("sistema", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("contado", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["almacen_id"],
            ["almacenes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_conteos_almacen_id"), "conteos", ["almacen_id"], unique=False)
    op.create_index(op.f("ix_conteos_lote_id"), "conteos", ["lote_id"], unique=False)
    op.create_index(op.f("ix_conteos_usuario_id"), "conteos", ["usuario_id"], unique=False)
    op.create_table(
        "cuentas_pagar",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("proveedor_id", sa.Integer(), nullable=False),
        sa.Column("documento", sa.String(length=60), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("vence", sa.Date(), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("saldo", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("categoria", sa.String(length=15), nullable=False),
        sa.Column("oc_id", sa.Integer(), nullable=True),
        sa.Column("pedido_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("saldo >= 0", name="ck_cxp_saldo"),
        sa.ForeignKeyConstraint(
            ["oc_id"],
            ["ordenes_compra.id"],
        ),
        sa.ForeignKeyConstraint(
            ["pedido_id"],
            ["pedidos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["proveedor_id"],
            ["proveedores.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cuentas_pagar_oc_id"), "cuentas_pagar", ["oc_id"], unique=False)
    op.create_index(op.f("ix_cuentas_pagar_pedido_id"), "cuentas_pagar", ["pedido_id"], unique=False)
    op.create_index(op.f("ix_cuentas_pagar_proveedor_id"), "cuentas_pagar", ["proveedor_id"], unique=False)
    op.create_table(
        "despacho_pedidos",
        sa.Column("despacho_id", sa.Integer(), nullable=False),
        sa.Column("pedido_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["despacho_id"],
            ["despachos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["pedido_id"],
            ["pedidos.id"],
        ),
        sa.PrimaryKeyConstraint("despacho_id", "pedido_id"),
    )
    op.create_table(
        "existencias",
        sa.Column("lote_id", sa.Integer(), nullable=False),
        sa.Column("almacen_id", sa.Integer(), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.CheckConstraint("cantidad >= 0", name="ck_existencia_positiva"),
        sa.ForeignKeyConstraint(
            ["almacen_id"],
            ["almacenes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.PrimaryKeyConstraint("lote_id", "almacen_id"),
    )
    op.create_table(
        "facturas_compra",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("oc_id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.String(length=30), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("base", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("igv", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("producto_facturado", sa.String(length=160), nullable=True),
        sa.Column("observacion", sa.Text(), nullable=True),
        sa.Column("validada", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["oc_id"],
            ["ordenes_compra.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("oc_id", "numero"),
    )
    op.create_index(op.f("ix_facturas_compra_oc_id"), "facturas_compra", ["oc_id"], unique=False)
    op.create_table(
        "fumigaciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("dias", sa.Integer(), nullable=False),
        sa.Column("pastillas", sa.Integer(), nullable=True),
        sa.Column("inicio", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fin_exposicion", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fin_ventilacion", sa.DateTime(timezone=True), nullable=False),
        sa.Column("destape", sa.DateTime(timezone=True), nullable=True),
        sa.Column("avisado", sa.Boolean(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_fumigaciones_lote_id"), "fumigaciones", ["lote_id"], unique=False)
    op.create_index(op.f("ix_fumigaciones_usuario_id"), "fumigaciones", ["usuario_id"], unique=False)
    op.create_table(
        "guias",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("despacho_id", sa.Integer(), nullable=False),
        sa.Column("serie", sa.String(length=4), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=10), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("partida", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("llegada", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("transporte", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("respuesta", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("motivo_anulacion", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["despacho_id"],
            ["despachos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("serie", "numero"),
    )
    op.create_index(op.f("ix_guias_despacho_id"), "guias", ["despacho_id"], unique=False)
    op.create_table(
        "kardex",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=False),
        sa.Column("almacen_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=15), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("saldo", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("referencia", sa.String(length=80), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["almacen_id"],
            ["almacenes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_kardex_almacen_id"), "kardex", ["almacen_id"], unique=False)
    op.create_index(op.f("ix_kardex_lote_id"), "kardex", ["lote_id"], unique=False)
    op.create_index(op.f("ix_kardex_momento"), "kardex", ["momento"], unique=False)
    op.create_index(op.f("ix_kardex_usuario_id"), "kardex", ["usuario_id"], unique=False)
    op.create_table(
        "marcaciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("empleado_id", sa.Integer(), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archivo_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["archivo_id"],
            ["archivos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["empleado_id"],
            ["empleados.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("empleado_id", "momento"),
    )
    op.create_index(op.f("ix_marcaciones_archivo_id"), "marcaciones", ["archivo_id"], unique=False)
    op.create_index(op.f("ix_marcaciones_empleado_id"), "marcaciones", ["empleado_id"], unique=False)
    op.create_index(op.f("ix_marcaciones_momento"), "marcaciones", ["momento"], unique=False)
    op.create_table(
        "orden_compra_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("oc_id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("precio", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("precio_anterior", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("afecto_igv", sa.Boolean(), nullable=False),
        sa.Column("recibido", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.ForeignKeyConstraint(
            ["oc_id"],
            ["ordenes_compra.id"],
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_orden_compra_items_oc_id"), "orden_compra_items", ["oc_id"], unique=False)
    op.create_index(op.f("ix_orden_compra_items_producto_id"), "orden_compra_items", ["producto_id"], unique=False)
    op.create_table(
        "ordenes_produccion",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("linea", sa.String(length=12), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("pedido_id", sa.Integer(), nullable=True),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("horas", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("notas", sa.Text(), nullable=True),
        sa.Column("kg_ingreso", sa.Numeric(precision=14, scale=3), nullable=True),
        sa.Column("cerrada_en", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["pedido_id"],
            ["pedidos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_ordenes_produccion_fecha"), "ordenes_produccion", ["fecha"], unique=False)
    op.create_index(op.f("ix_ordenes_produccion_pedido_id"), "ordenes_produccion", ["pedido_id"], unique=False)
    op.create_index(op.f("ix_ordenes_produccion_producto_id"), "ordenes_produccion", ["producto_id"], unique=False)
    op.create_table(
        "pedido_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("pedido_id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("marca", sa.String(length=40), nullable=True),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("precio", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.Column("costo_proveedor", sa.Numeric(precision=14, scale=4), nullable=True),
        sa.ForeignKeyConstraint(
            ["pedido_id"],
            ["pedidos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_pedido_items_pedido_id"), "pedido_items", ["pedido_id"], unique=False)
    op.create_index(op.f("ix_pedido_items_producto_id"), "pedido_items", ["producto_id"], unique=False)
    op.create_table(
        "receta_mezcla",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("receta_id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("pct", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["receta_id"],
            ["recetas_costo.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_receta_mezcla_producto_id"), "receta_mezcla", ["producto_id"], unique=False)
    op.create_index(op.f("ix_receta_mezcla_receta_id"), "receta_mezcla", ["receta_id"], unique=False)
    op.create_table(
        "rendimientos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("empleado_id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=True),
        sa.Column("actividad", sa.String(length=40), nullable=False),
        sa.Column("inicio", sa.String(length=5), nullable=False),
        sa.Column("fin", sa.String(length=5), nullable=False),
        sa.Column("horas", sa.Numeric(precision=6, scale=3), nullable=False),
        sa.Column("kg", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["empleado_id"],
            ["empleados.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_rendimientos_empleado_id"), "rendimientos", ["empleado_id"], unique=False)
    op.create_index(op.f("ix_rendimientos_fecha"), "rendimientos", ["fecha"], unique=False)
    op.create_index(op.f("ix_rendimientos_lote_id"), "rendimientos", ["lote_id"], unique=False)
    op.create_index(op.f("ix_rendimientos_producto_id"), "rendimientos", ["producto_id"], unique=False)
    op.create_index(op.f("ix_rendimientos_usuario_id"), "rendimientos", ["usuario_id"], unique=False)
    op.create_table(
        "aplicaciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("movimiento_id", sa.Integer(), nullable=False),
        sa.Column("comprobante_id", sa.Integer(), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["comprobante_id"],
            ["comprobantes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["movimiento_id"],
            ["movimientos_banco.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_aplicaciones_comprobante_id"), "aplicaciones", ["comprobante_id"], unique=False)
    op.create_index(op.f("ix_aplicaciones_movimiento_id"), "aplicaciones", ["movimiento_id"], unique=False)
    op.create_table(
        "comprobante_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("comprobante_id", sa.Integer(), nullable=False),
        sa.Column("producto_id", sa.Integer(), nullable=True),
        sa.Column("descripcion", sa.String(length=200), nullable=False),
        sa.Column("unidad", sa.String(length=10), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("precio", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("afecto_igv", sa.Boolean(), nullable=False),
        sa.Column("subtotal", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("igv", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("costo", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.ForeignKeyConstraint(
            ["comprobante_id"],
            ["comprobantes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["producto_id"],
            ["productos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_comprobante_items_comprobante_id"), "comprobante_items", ["comprobante_id"], unique=False)
    op.create_index(op.f("ix_comprobante_items_producto_id"), "comprobante_items", ["producto_id"], unique=False)
    op.create_table(
        "consumos_produccion",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("op_id", sa.Integer(), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=False),
        sa.Column("almacen_id", sa.Integer(), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("kg", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.ForeignKeyConstraint(
            ["almacen_id"],
            ["almacenes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["op_id"],
            ["ordenes_produccion.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_consumos_produccion_almacen_id"), "consumos_produccion", ["almacen_id"], unique=False)
    op.create_index(op.f("ix_consumos_produccion_lote_id"), "consumos_produccion", ["lote_id"], unique=False)
    op.create_index(op.f("ix_consumos_produccion_op_id"), "consumos_produccion", ["op_id"], unique=False)
    op.create_table(
        "despacho_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("despacho_id", sa.Integer(), nullable=False),
        sa.Column("pedido_item_id", sa.Integer(), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=False),
        sa.Column("almacen_id", sa.Integer(), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.ForeignKeyConstraint(
            ["almacen_id"],
            ["almacenes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["despacho_id"],
            ["despachos.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["pedido_item_id"],
            ["pedido_items.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_despacho_items_almacen_id"), "despacho_items", ["almacen_id"], unique=False)
    op.create_index(op.f("ix_despacho_items_despacho_id"), "despacho_items", ["despacho_id"], unique=False)
    op.create_index(op.f("ix_despacho_items_lote_id"), "despacho_items", ["lote_id"], unique=False)
    op.create_index(op.f("ix_despacho_items_pedido_item_id"), "despacho_items", ["pedido_item_id"], unique=False)
    op.create_table(
        "detracciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("comprobante_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("constancia", sa.String(length=40), nullable=True),
        sa.Column("fecha", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(
            ["comprobante_id"],
            ["comprobantes.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_detracciones_comprobante_id"), "detracciones", ["comprobante_id"], unique=False)
    op.create_table(
        "pagos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("planilla_id", sa.Integer(), nullable=False),
        sa.Column("prioridad", sa.Integer(), nullable=False),
        sa.Column("beneficiario", sa.String(length=160), nullable=False),
        sa.Column("categoria", sa.String(length=15), nullable=False),
        sa.Column("propuesto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("aprobado", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("cuenta_id", sa.Integer(), nullable=True),
        sa.Column("operacion", sa.String(length=40), nullable=True),
        sa.Column("pagado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("auditado", sa.Boolean(), nullable=False),
        sa.Column("cuenta_pagar_id", sa.Integer(), nullable=True),
        sa.Column("obligacion_id", sa.Integer(), nullable=True),
        sa.Column("prestamo_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["cuenta_id"],
            ["cuentas_bancarias.id"],
        ),
        sa.ForeignKeyConstraint(
            ["cuenta_pagar_id"],
            ["cuentas_pagar.id"],
        ),
        sa.ForeignKeyConstraint(
            ["obligacion_id"],
            ["obligaciones.id"],
        ),
        sa.ForeignKeyConstraint(
            ["planilla_id"],
            ["planillas_pago.id"],
        ),
        sa.ForeignKeyConstraint(
            ["prestamo_id"],
            ["prestamos.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_pagos_cuenta_id"), "pagos", ["cuenta_id"], unique=False)
    op.create_index(op.f("ix_pagos_cuenta_pagar_id"), "pagos", ["cuenta_pagar_id"], unique=False)
    op.create_index(op.f("ix_pagos_obligacion_id"), "pagos", ["obligacion_id"], unique=False)
    op.create_index(op.f("ix_pagos_planilla_id"), "pagos", ["planilla_id"], unique=False)
    op.create_index(op.f("ix_pagos_prestamo_id"), "pagos", ["prestamo_id"], unique=False)
    op.create_table(
        "pasos_produccion",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("op_id", sa.Integer(), nullable=False),
        sa.Column("orden", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=60), nullable=False),
        sa.Column("espera_min", sa.Integer(), nullable=False),
        sa.Column("hecho_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("usuario_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["op_id"],
            ["ordenes_produccion.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_pasos_produccion_op_id"), "pasos_produccion", ["op_id"], unique=False)
    op.create_index(op.f("ix_pasos_produccion_usuario_id"), "pasos_produccion", ["usuario_id"], unique=False)
    op.create_table(
        "recepciones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("momento", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("oc_item_id", sa.Integer(), nullable=False),
        sa.Column("almacen_id", sa.Integer(), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=False),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("sacos", sa.Integer(), nullable=True),
        sa.Column("precio", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("fuera_horario", sa.Boolean(), nullable=False),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.Column("muestreo", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("muestreado_por_id", sa.Integer(), nullable=True),
        sa.Column("muestreado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("devolucion", sa.String(length=20), nullable=True),
        sa.Column("observacion", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["almacen_id"],
            ["almacenes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["muestreado_por_id"],
            ["usuarios.id"],
        ),
        sa.ForeignKeyConstraint(
            ["oc_item_id"],
            ["orden_compra_items.id"],
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_recepciones_almacen_id"), "recepciones", ["almacen_id"], unique=False)
    op.create_index(op.f("ix_recepciones_lote_id"), "recepciones", ["lote_id"], unique=False)
    op.create_index(op.f("ix_recepciones_muestreado_por_id"), "recepciones", ["muestreado_por_id"], unique=False)
    op.create_index(op.f("ix_recepciones_oc_item_id"), "recepciones", ["oc_item_id"], unique=False)
    op.create_index(op.f("ix_recepciones_usuario_id"), "recepciones", ["usuario_id"], unique=False)
    op.create_table(
        "reclamos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("codigo", sa.String(length=20), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("cliente_id", sa.Integer(), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=True),
        sa.Column("comprobante_id", sa.Integer(), nullable=True),
        sa.Column("motivo", sa.String(length=20), nullable=False),
        sa.Column("detalle", sa.Text(), nullable=False),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("descuento", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=True),
        sa.Column("estado", sa.String(length=12), nullable=False),
        sa.ForeignKeyConstraint(
            ["cliente_id"],
            ["clientes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["comprobante_id"],
            ["comprobantes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codigo"),
    )
    op.create_index(op.f("ix_reclamos_cliente_id"), "reclamos", ["cliente_id"], unique=False)
    op.create_index(op.f("ix_reclamos_comprobante_id"), "reclamos", ["comprobante_id"], unique=False)
    op.create_index(op.f("ix_reclamos_lote_id"), "reclamos", ["lote_id"], unique=False)
    op.create_table(
        "salidas_produccion",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("op_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        sa.Column("lote_id", sa.Integer(), nullable=True),
        sa.Column("cantidad", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("kg", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.ForeignKeyConstraint(
            ["lote_id"],
            ["lotes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["op_id"],
            ["ordenes_produccion.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_salidas_produccion_lote_id"), "salidas_produccion", ["lote_id"], unique=False)
    op.create_index(op.f("ix_salidas_produccion_op_id"), "salidas_produccion", ["op_id"], unique=False)

    # Historial inmutable: auditoría y kárdex solo admiten filas nuevas.
    op.execute("""
        CREATE FUNCTION solo_agregar() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'La tabla % no se puede modificar: registra un movimiento nuevo', TG_TABLE_NAME;
        END $$
    """)
    for tabla in ("auditoria", "kardex"):
        op.execute(f"CREATE TRIGGER {tabla}_inmutable BEFORE UPDATE OR DELETE ON {tabla} FOR EACH ROW EXECUTE FUNCTION solo_agregar()")
        op.execute(f"CREATE TRIGGER {tabla}_sin_vaciar BEFORE TRUNCATE ON {tabla} FOR EACH STATEMENT EXECUTE FUNCTION solo_agregar()")


def downgrade() -> None:
    op.drop_index(op.f("ix_salidas_produccion_op_id"), table_name="salidas_produccion")
    op.drop_index(op.f("ix_salidas_produccion_lote_id"), table_name="salidas_produccion")
    op.drop_table("salidas_produccion")
    op.drop_index(op.f("ix_reclamos_lote_id"), table_name="reclamos")
    op.drop_index(op.f("ix_reclamos_comprobante_id"), table_name="reclamos")
    op.drop_index(op.f("ix_reclamos_cliente_id"), table_name="reclamos")
    op.drop_table("reclamos")
    op.drop_index(op.f("ix_recepciones_usuario_id"), table_name="recepciones")
    op.drop_index(op.f("ix_recepciones_oc_item_id"), table_name="recepciones")
    op.drop_index(op.f("ix_recepciones_muestreado_por_id"), table_name="recepciones")
    op.drop_index(op.f("ix_recepciones_lote_id"), table_name="recepciones")
    op.drop_index(op.f("ix_recepciones_almacen_id"), table_name="recepciones")
    op.drop_table("recepciones")
    op.drop_index(op.f("ix_pasos_produccion_usuario_id"), table_name="pasos_produccion")
    op.drop_index(op.f("ix_pasos_produccion_op_id"), table_name="pasos_produccion")
    op.drop_table("pasos_produccion")
    op.drop_index(op.f("ix_pagos_prestamo_id"), table_name="pagos")
    op.drop_index(op.f("ix_pagos_planilla_id"), table_name="pagos")
    op.drop_index(op.f("ix_pagos_obligacion_id"), table_name="pagos")
    op.drop_index(op.f("ix_pagos_cuenta_pagar_id"), table_name="pagos")
    op.drop_index(op.f("ix_pagos_cuenta_id"), table_name="pagos")
    op.drop_table("pagos")
    op.drop_index(op.f("ix_detracciones_comprobante_id"), table_name="detracciones")
    op.drop_table("detracciones")
    op.drop_index(op.f("ix_despacho_items_pedido_item_id"), table_name="despacho_items")
    op.drop_index(op.f("ix_despacho_items_lote_id"), table_name="despacho_items")
    op.drop_index(op.f("ix_despacho_items_despacho_id"), table_name="despacho_items")
    op.drop_index(op.f("ix_despacho_items_almacen_id"), table_name="despacho_items")
    op.drop_table("despacho_items")
    op.drop_index(op.f("ix_consumos_produccion_op_id"), table_name="consumos_produccion")
    op.drop_index(op.f("ix_consumos_produccion_lote_id"), table_name="consumos_produccion")
    op.drop_index(op.f("ix_consumos_produccion_almacen_id"), table_name="consumos_produccion")
    op.drop_table("consumos_produccion")
    op.drop_index(op.f("ix_comprobante_items_producto_id"), table_name="comprobante_items")
    op.drop_index(op.f("ix_comprobante_items_comprobante_id"), table_name="comprobante_items")
    op.drop_table("comprobante_items")
    op.drop_index(op.f("ix_aplicaciones_movimiento_id"), table_name="aplicaciones")
    op.drop_index(op.f("ix_aplicaciones_comprobante_id"), table_name="aplicaciones")
    op.drop_table("aplicaciones")
    op.drop_index(op.f("ix_rendimientos_usuario_id"), table_name="rendimientos")
    op.drop_index(op.f("ix_rendimientos_producto_id"), table_name="rendimientos")
    op.drop_index(op.f("ix_rendimientos_lote_id"), table_name="rendimientos")
    op.drop_index(op.f("ix_rendimientos_fecha"), table_name="rendimientos")
    op.drop_index(op.f("ix_rendimientos_empleado_id"), table_name="rendimientos")
    op.drop_table("rendimientos")
    op.drop_index(op.f("ix_receta_mezcla_receta_id"), table_name="receta_mezcla")
    op.drop_index(op.f("ix_receta_mezcla_producto_id"), table_name="receta_mezcla")
    op.drop_table("receta_mezcla")
    op.drop_index(op.f("ix_pedido_items_producto_id"), table_name="pedido_items")
    op.drop_index(op.f("ix_pedido_items_pedido_id"), table_name="pedido_items")
    op.drop_table("pedido_items")
    op.drop_index(op.f("ix_ordenes_produccion_producto_id"), table_name="ordenes_produccion")
    op.drop_index(op.f("ix_ordenes_produccion_pedido_id"), table_name="ordenes_produccion")
    op.drop_index(op.f("ix_ordenes_produccion_fecha"), table_name="ordenes_produccion")
    op.drop_table("ordenes_produccion")
    op.drop_index(op.f("ix_orden_compra_items_producto_id"), table_name="orden_compra_items")
    op.drop_index(op.f("ix_orden_compra_items_oc_id"), table_name="orden_compra_items")
    op.drop_table("orden_compra_items")
    op.drop_index(op.f("ix_marcaciones_momento"), table_name="marcaciones")
    op.drop_index(op.f("ix_marcaciones_empleado_id"), table_name="marcaciones")
    op.drop_index(op.f("ix_marcaciones_archivo_id"), table_name="marcaciones")
    op.drop_table("marcaciones")
    op.drop_index(op.f("ix_kardex_usuario_id"), table_name="kardex")
    op.drop_index(op.f("ix_kardex_momento"), table_name="kardex")
    op.drop_index(op.f("ix_kardex_lote_id"), table_name="kardex")
    op.drop_index(op.f("ix_kardex_almacen_id"), table_name="kardex")
    op.drop_table("kardex")
    op.drop_index(op.f("ix_guias_despacho_id"), table_name="guias")
    op.drop_table("guias")
    op.drop_index(op.f("ix_fumigaciones_usuario_id"), table_name="fumigaciones")
    op.drop_index(op.f("ix_fumigaciones_lote_id"), table_name="fumigaciones")
    op.drop_table("fumigaciones")
    op.drop_index(op.f("ix_facturas_compra_oc_id"), table_name="facturas_compra")
    op.drop_table("facturas_compra")
    op.drop_table("existencias")
    op.drop_table("despacho_pedidos")
    op.drop_index(op.f("ix_cuentas_pagar_proveedor_id"), table_name="cuentas_pagar")
    op.drop_index(op.f("ix_cuentas_pagar_pedido_id"), table_name="cuentas_pagar")
    op.drop_index(op.f("ix_cuentas_pagar_oc_id"), table_name="cuentas_pagar")
    op.drop_table("cuentas_pagar")
    op.drop_index(op.f("ix_conteos_usuario_id"), table_name="conteos")
    op.drop_index(op.f("ix_conteos_lote_id"), table_name="conteos")
    op.drop_index(op.f("ix_conteos_almacen_id"), table_name="conteos")
    op.drop_table("conteos")
    op.drop_index(op.f("ix_comprobantes_referencia_id"), table_name="comprobantes")
    op.drop_index(op.f("ix_comprobantes_pedido_id"), table_name="comprobantes")
    op.drop_index(op.f("ix_comprobantes_fecha"), table_name="comprobantes")
    op.drop_index(op.f("ix_comprobantes_despacho_id"), table_name="comprobantes")
    op.drop_index(op.f("ix_comprobantes_cliente_id"), table_name="comprobantes")
    op.drop_table("comprobantes")
    op.drop_index(op.f("ix_certificados_lote_id"), table_name="certificados")
    op.drop_index(op.f("ix_certificados_firmado_por_id"), table_name="certificados")
    op.drop_table("certificados")
    op.drop_index(op.f("ix_cambios_cita_usuario_id"), table_name="cambios_cita")
    op.drop_index(op.f("ix_cambios_cita_despacho_id"), table_name="cambios_cita")
    op.drop_table("cambios_cita")
    op.drop_index(op.f("ix_tramites_firmado_por_id"), table_name="tramites")
    op.drop_table("tramites")
    op.drop_index(op.f("ix_sesiones_usuario_id"), table_name="sesiones")
    op.drop_table("sesiones")
    op.drop_index(op.f("ix_requerimientos_usuario_id"), table_name="requerimientos")
    op.drop_index(op.f("ix_requerimientos_producto_id"), table_name="requerimientos")
    op.drop_table("requerimientos")
    op.drop_index(op.f("ix_recetas_costo_envase_id"), table_name="recetas_costo")
    op.drop_table("recetas_costo")
    op.drop_index(op.f("ix_planillas_pago_aprobada_por_id"), table_name="planillas_pago")
    op.drop_table("planillas_pago")
    op.drop_index(op.f("ix_permisos_empleado_id"), table_name="permisos")
    op.drop_index(op.f("ix_permisos_decidido_por_id"), table_name="permisos")
    op.drop_table("permisos")
    op.drop_index(op.f("ix_pedidos_usuario_id"), table_name="pedidos")
    op.drop_index(op.f("ix_pedidos_proveedor_id"), table_name="pedidos")
    op.drop_index(op.f("ix_pedidos_cliente_id"), table_name="pedidos")
    op.drop_table("pedidos")
    op.drop_index(op.f("ix_ordenes_compra_usuario_id"), table_name="ordenes_compra")
    op.drop_index(op.f("ix_ordenes_compra_proveedor_id"), table_name="ordenes_compra")
    op.drop_table("ordenes_compra")
    op.drop_index(op.f("ix_notificaciones_usuario_id"), table_name="notificaciones")
    op.drop_table("notificaciones")
    op.drop_index(op.f("ix_movimientos_banco_fecha"), table_name="movimientos_banco")
    op.drop_index(op.f("ix_movimientos_banco_cuenta_id"), table_name="movimientos_banco")
    op.drop_index(op.f("ix_movimientos_banco_cliente_id"), table_name="movimientos_banco")
    op.drop_table("movimientos_banco")
    op.drop_index(op.f("ix_lotes_proveedor_id"), table_name="lotes")
    op.drop_index(op.f("ix_lotes_producto_id"), table_name="lotes")
    op.drop_index(op.f("ix_lotes_fecha"), table_name="lotes")
    op.drop_table("lotes")
    op.drop_index(op.f("ix_lavados_producto_id"), table_name="lavados")
    op.drop_table("lavados")
    op.drop_index(op.f("ix_fichas_maquina_producto_id"), table_name="fichas_maquina")
    op.drop_index(op.f("ix_fichas_maquina_firmado_por_id"), table_name="fichas_maquina")
    op.drop_table("fichas_maquina")
    op.drop_index(op.f("ix_despachos_transportista_id"), table_name="despachos")
    op.drop_index(op.f("ix_despachos_cliente_id"), table_name="despachos")
    op.drop_table("despachos")
    op.drop_index(op.f("ix_cotizaciones_usuario_id"), table_name="cotizaciones")
    op.drop_index(op.f("ix_cotizaciones_producto_id"), table_name="cotizaciones")
    op.drop_index(op.f("ix_cotizaciones_cliente_id"), table_name="cotizaciones")
    op.drop_table("cotizaciones")
    op.drop_index(op.f("ix_contrataciones_empleado_id"), table_name="contrataciones")
    op.drop_table("contrataciones")
    op.drop_index(op.f("ix_coberturas_titular_id"), table_name="coberturas")
    op.drop_index(op.f("ix_coberturas_reemplazo_id"), table_name="coberturas")
    op.drop_table("coberturas")
    op.drop_index(op.f("ix_caja_chica_usuario_id"), table_name="caja_chica")
    op.drop_table("caja_chica")
    op.drop_index(op.f("ix_auditoria_usuario_id"), table_name="auditoria")
    op.drop_index(op.f("ix_auditoria_momento"), table_name="auditoria")
    op.drop_table("auditoria")
    op.drop_index(op.f("ix_archivos_usuario_id"), table_name="archivos")
    op.drop_index("ix_archivos_entidad", table_name="archivos")
    op.drop_table("archivos")
    op.drop_index(op.f("ix_aprobaciones_horas_usuario_id"), table_name="aprobaciones_horas")
    op.drop_index(op.f("ix_aprobaciones_horas_empleado_id"), table_name="aprobaciones_horas")
    op.drop_table("aprobaciones_horas")
    op.drop_table("usuarios")
    op.drop_table("transportistas")
    op.drop_table("proveedores")
    op.drop_table("productos")
    op.drop_table("prestamos")
    op.drop_table("obligaciones")
    op.drop_table("mensajes")
    op.drop_table("mantenimientos")
    op.drop_table("empleados")
    op.drop_table("cuentas_bancarias")
    op.drop_table("correlativos")
    op.drop_table("configuracion")
    op.drop_table("clientes")
    op.drop_table("almacenes")
    op.execute("DROP FUNCTION solo_agregar()")
