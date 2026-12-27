"""Matriz de roles y permisos. Es la única fuente: la API la aplica y la pantalla la consulta en /api/yo."""

G, P, S, A, L = "GERENCIA", "PRODUCCION", "SUPERVISION", "ADMINISTRACION", "VENTAS_LIMA"

ROLES = {
    G: "Gerencia general",
    P: "Producción y calidad",
    S: "Supervisión de planta",
    A: "Administración y finanzas",
    L: "Ventas Lima",
}

PERMISOS: dict[str, set[str]] = {
    "pedidos.ver": {G, P, S, A, L},
    "pedidos.crear": {G, L},
    "pedidos.directa": {G, A},  # venta directa y nota de pedido
    "pedidos.confirmar": {G, P},
    "pedidos.anular": {G},
    "clientes.ver": {G, A, L},
    "clientes.editar": {G, A},
    "cotizador.ver": {G, A, L},
    "cotizador.crear": {G},
    "costeo.ver": {G, P},
    "costeo.editar": {G, P},
    "compras.ver": {G, P, S, A},
    "compras.crear": {G},
    "compras.requerir": {G, P},
    "compras.validar": {G, A},
    "recepcion.ver": {G, P, S, A},
    "recepcion.crear": {G, P, S},
    "recepcion.liberar": {P, S},
    "inventario.ver": {G, P, S, A, L},
    "inventario.mover": {G, P, S},  # gerencia solo desde o hacia el almacén externo
    "inventario.contar": {P, S, A},
    "inventario.ajustar": {P},
    "productos.editar": {G, P},
    "produccion.ver": {G, P, S},
    "produccion.planificar": {P},
    "produccion.registrar": {P, S},
    "calidad.ver": {G, P, S},
    "calidad.fumigar": {P, S},
    "calidad.firmar": {P},
    "fichas.ver": {G, P, S},
    "fichas.editar": {P},
    "reclamos.ver": {G, P, A},
    "reclamos.crear": {G, P, A},
    "reclamos.decidir": {G, P},
    "mantenimiento.ver": {G, P, S},
    "mantenimiento.editar": {P},
    "despachos.ver": {G, P, A},
    "despachos.cargar": {P},
    "despachos.gestionar": {G, A},
    "transportistas.editar": {G, A},
    "facturacion.ver": {G, A, L},
    "facturacion.emitir": {G, A},
    "cobranzas.ver": {G, A},
    "cobranzas.editar": {A, G},
    "pagos.ver": {G, A, P},  # producción ve solo los pagos a laboratorios
    "pagos.proponer": {A},
    "pagos.aprobar": {G},
    "pagos.ejecutar": {A},
    "contabilidad.ver": {G, A},
    "contabilidad.editar": {A},
    "tramites.ver": {G, A},
    "tramites.editar": {A},
    "tramites.firmar": {G},
    "personal.ver": {G, A, P},
    "personal.importar": {A},
    "personal.planta": {P},  # aprueba permisos y horas de planta
    "personal.jefaturas": {G},  # aprueba permisos y horas de jefaturas
    "personal.planilla": {A, G},
    "contratacion.solicitar": {P, G},
    "contratacion.aprobar": {G},
    "contratacion.gestionar": {A},
    "tablero.ver": {G},
    "usuarios.admin": {G},
    "importar.maestros": {G, A},
}


def permisos_de(roles: set[str]) -> set[str]:
    return {p for p, quienes in PERMISOS.items() if quienes & roles}
