"""Datos de ejemplo ficticios para probar el sistema: `python -m app.seed --clave "una clave larga"`.

Ninguna persona, empresa, precio, documento o cuenta es real. Solo corre sobre una base vacía.
"""

import argparse
import secrets
import sys
from datetime import date, datetime, time, timedelta
from decimal import Decimal as D

from sqlalchemy import select

from .cli import iniciar
from .db import LIMA, Sesion, ahora, hoy
from .modelos import (
    CajaChica,
    Cliente,
    CuentaBancaria,
    CuentaPagar,
    Empleado,
    Fumigacion,
    Lote,
    Mantenimiento,
    Marcacion,
    Obligacion,
    Prestamo,
    Producto,
    Proveedor,
    RecetaCosto,
    RecetaMezcla,
    Rendimiento,
    Tramite,
    Transportista,
    Usuario,
)
from .rutas import calidad, comercial, compras, despachos, facturacion, finanzas, inventario, personal, produccion
from .seguridad import CLAVE_MINIMA, actor_de, hash_clave
from .servicios import facturacion as fac
from .servicios.almacen import almacen, codigo_lote, mover
from .servicios.comunes import guardar_config

USUARIOS = [
    ("gerencia", "Andrea Salas", "GERENCIA"),
    ("produccion", "Marco Rivas", "PRODUCCION"),
    ("supervision", "Elena Soto", "SUPERVISION"),
    ("administracion", "Diego Torres", "ADMINISTRACION"),
    ("ventas", "Paula Núñez", "VENTAS_LIMA"),
]


def _dia(n: int) -> date:
    """Día laborable (lunes a viernes) a n días de hoy, para que las órdenes caigan en la semana de trabajo."""
    d = hoy() + timedelta(days=n)
    while d.weekday() > 4:
        d += timedelta(days=1)
    return d


def _maestros(db):
    iniciar(db)
    for cod, direccion, ubigeo in [
        ("PLANTA_MP", "Av. Ejemplo 100, Huancayo", "120101"),
        ("PLANTA_PT", "Av. Ejemplo 100, Huancayo", "120101"),
        ("EXTERNO", "Jr. Muestra 250, Huancayo", "120101"),
        ("TRANSITO_LIMA", "Calle Prueba 45, Ate", "150103"),
    ]:
        a = almacen(db, cod)
        a.direccion, a.ubigeo = direccion, ubigeo

    cl = {}
    for k, d in {
        "comedor": dict(
            documento="20999999991",
            nombre="Comedores Andinos S.A.C.",
            tipo="CORPORATIVO",
            zona="LIMA",
            plazo_dias=30,
            requiere_oc=True,
            requiere_lote=True,
            requiere_cita=True,
            doble_guia=True,
            usa_portal=True,
            dias_pago=[9, 25],
            direccion_entrega="Centro de distribución, Av. Demo 900, Ate",
            ubigeo_entrega="150103",
        ),
        "distrib": dict(documento="20999999982", nombre="Distribuidora El Trigal S.R.L.", tipo="MAYORISTA", zona="LIMA", plazo_dias=15),
        "tienda": dict(documento="20999999973", nombre="Bodega La Espiga E.I.R.L.", tipo="MINORISTA", zona="LIMA", plazo_dias=0, gestor="VENTAS_LIMA"),
        "panaderia": dict(documento="20999999964", nombre="Panificadora Mantaro S.A.C.", tipo="MAYORISTA", zona="HUANCAYO", plazo_dias=7),
        "mercado": dict(documento="10999999", nombre="Puesto 14 Mercado Modelo", tipo="MINORISTA", zona="HUANCAYO", plazo_dias=0),
    }.items():
        cl[k] = Cliente(direccion="Av. Ficticia 123", ubigeo="150101" if d["zona"] == "LIMA" else "120101", telefono="900000001", correo=f"{k}@ejemplo.pe", **d)
    pv = {}
    for k, nombre, plazo in [
        ("granos", "Granos del Valle S.A.C.", 15),
        ("cereales", "Cereales Altoandinos E.I.R.L.", 7),
        ("envases", "Envases Junín S.A.C.", 30),
        ("lab", "Laboratorio Control S.A.C.", 15),
    ]:
        pv[k] = Proveedor(
            documento=f"2088888888{len(pv)}", nombre=nombre, plazo_dias=plazo, telefono="900000002", correo=f"{k}@ejemplo.pe", direccion="Av. Ficticia 456"
        )
    pr = {}
    for k, cat, nombre, extra in [
        ("trigo", "MP", "Trigo en grano", dict(prefijo_lote="MPT", dias_fumigacion=5, ultimo_costo=D("2.10"), stock_minimo=1500)),
        ("maiz", "MP", "Maíz morado en grano", dict(prefijo_lote="MPM", dias_fumigacion=3, ultimo_costo=D("4.20"), stock_minimo=600)),
        ("avena", "MP", "Avena en grano", dict(prefijo_lote="MPA", dias_fumigacion=5, ultimo_costo=D("2.60"), stock_minimo=1000)),
        (
            "harina",
            "PT",
            "Harina de trigo integral 5 kg",
            dict(unidad="BOLSA", kg_por_unidad=5, prefijo_lote="HTI", marca="Valle Grande", precio_lista=D("21.50"), requiere_codificado=True, stock_minimo=60),
        ),
        (
            "hojuela",
            "PT",
            "Hojuela de avena 500 g",
            dict(
                unidad="BOLSA",
                kg_por_unidad=D("0.5"),
                prefijo_lote="HAV",
                marca="Valle Grande",
                precio_lista=D("3.40"),
                requiere_codificado=True,
                afecto_igv=True,
                stock_minimo=300,
            ),
        ),
        (
            "morada",
            "PT",
            "Harina de maíz morado 1 kg",
            dict(unidad="BOLSA", kg_por_unidad=1, prefijo_lote="HMM", marca="Valle Grande", precio_lista=D("9.80"), stock_minimo=150),
        ),
        ("mote", "PT", "Trigo mote 25 kg", dict(unidad="SACO", kg_por_unidad=25, prefijo_lote="TMO", marca="Valle Grande", precio_lista=D("98.00"))),
        (
            "bolsa5",
            "ENVASE",
            "Bolsa impresa 5 kg",
            dict(unidad="UND", kg_por_unidad=0, prefijo_lote="ENV", ultimo_costo=D("0.38"), stock_objetivo=5000, afecto_igv=True),
        ),
        (
            "bolsa05",
            "ENVASE",
            "Bolsa impresa 500 g",
            dict(unidad="UND", kg_por_unidad=0, prefijo_lote="ENV", ultimo_costo=D("0.12"), stock_objetivo=10000, afecto_igv=True),
        ),
        (
            "costal",
            "ENVASE",
            "Costal de polipropileno 25 kg",
            dict(unidad="UND", kg_por_unidad=0, prefijo_lote="ENV", ultimo_costo=D("0.95"), stock_objetivo=1000, afecto_igv=True),
        ),
        ("quebrado", "RECUPERABLE", "Trigo quebrado", dict(prefijo_lote="RTQ")),
        ("afrecho", "RECUPERABLE", "Afrecho", dict(prefijo_lote="RAF")),
    ]:
        pr[k] = Producto(codigo=f"{cat}-{len(pr) + 1:03d}", nombre=nombre, categoria=cat, **extra)
    tr = [
        Transportista(empresa="Transportes Cordillera S.A.C.", documento="20777777771", tonelaje=20, apto_cita=True, placa="ABC-123", telefono="900000003"),
        Transportista(
            empresa="Movilidad propia",
            tipo="PRIVADO",
            tonelaje=4,
            chofer="Luis",
            chofer_apellidos="Prado Vega",
            chofer_documento="00000001",
            licencia="Q00000001",
            placa="XYZ-789",
            carroceria="TOLDERA",
            tarifa_kg=D("0.10"),
        ),
        Transportista(empresa="Agencia Ruta Central", tipo="AGENCIA", documento="20777777772", carroceria="AGENCIA", tarifa_kg=0, adicional_zona=0),
    ]
    db.add_all([*cl.values(), *pv.values(), *pr.values(), *tr])
    db.flush()
    for k, rend, envase, kgh, mezcla in [
        ("harina", 88, "bolsa5", 45, [("trigo", 100)]),
        ("hojuela", 82, "bolsa05", 28, [("avena", 100)]),
        ("morada", 86, None, 30, [("maiz", 100)]),
        ("mote", 90, "costal", 60, [("trigo", 100)]),
    ]:
        db.add(
            RecetaCosto(
                producto_id=pr[k].id,
                rendimiento_pct=rend,
                envase_id=pr[envase].id if envase else None,
                kg_hora=kgh,
                kwh_kg=D("0.12"),
                gas_balon_kg=D("0.0015"),
                recuperable_kg=D("0.05"),
                mezcla=[RecetaMezcla(producto_id=pr[m].id, pct=p) for m, p in mezcla],
            )
        )
    return cl, pv, pr, tr


def _lote(db, prod, alm, cantidad, dias, yo, prov=None, costo=None):
    f = hoy() - timedelta(days=dias)
    lt = Lote(
        codigo=codigo_lote(db, prod, f),
        producto_id=prod.id,
        producto=prod,
        proveedor_id=prov.id if prov else None,
        fecha=f,
        costo=costo or prod.ultimo_costo,
        vence=f + timedelta(days=prod.vida_util_dias) if prod.categoria == "PT" else None,
    )
    db.add(lt)
    db.flush()
    mover(db, lt, almacen(db, alm).id, "INGRESO", D(cantidad), "Inventario inicial", yo.id)
    return lt


def _historia(db, cl, pr, yo):
    """Seis meses de facturas, abonos y un cliente con atraso, para que el tablero y las cobranzas tengan contenido."""
    bancos = [
        CuentaBancaria(nombre="Banco Uno · corriente soles", saldo_inicial=18500),
        CuentaBancaria(nombre="Banco Dos · ahorros soles", saldo_inicial=7200),
        CuentaBancaria(nombre="Banco Uno · dólares", moneda="USD", saldo_inicial=1500),
        CuentaBancaria(nombre="Banco de la Nación · detracciones", saldo_inicial=2300, es_detraccion=True),
    ]
    db.add_all(bancos)
    db.flush()
    ventas = [("comedor", "harina", 420), ("distrib", "morada", 650), ("panaderia", "mote", 95), ("tienda", "hojuela", 900)]
    for mes in range(6, 0, -1):
        for n, (c, p, cant) in enumerate(ventas):
            cliente, prod = cl[c], pr[p]
            emision = hoy() - timedelta(days=mes * 30 - n * 4)
            cantidad = D(cant + (6 - mes) * cant // 12 - (n * 7 if mes % 2 else 0))
            x = fac.crear(
                db,
                "FACTURA",
                cliente,
                [fac.linea(db, prod, prod.nombre, cantidad, prod.precio_lista, prod.afecto_igv, prod.unidad)],
                al_credito=cliente.plazo_dias > 0,
                oc_cliente=f"OC-{7000 + mes * 10}" if cliente.requiere_oc else None,
                vence=fac.vencimiento(cliente, emision),
                portal_estado="APROBADO" if cliente.usa_portal else None,
                portal_checklist=[0, 1, 2, 3] if cliente.usa_portal else [],
                portal_aprobado=emision if cliente.usa_portal else None,
            )
            x.fecha, x.estado, x.respuesta = emision, "ACEPTADA", {"simulado": True, "mensaje": "Dato de ejemplo"}
            atrasado = c == "distrib" and mes <= 2
            if (hoy() - x.vence).days >= 0 and not atrasado:
                m = finanzas._movimiento(
                    db,
                    cuenta_id=bancos[n % 2].id,
                    fecha=min(hoy(), x.vence),
                    monto=x.total,
                    descripcion=f"Abono {cliente.nombre}",
                    operacion=f"{880000 + x.numero}",
                )
                db.flush()
                finanzas.conciliar(m.id, finanzas.Conciliacion(cliente_id=cliente.id, aplicaciones=[{"comprobante_id": x.id, "monto": x.total}]), db, yo)
    finanzas._movimiento(
        db, cuenta_id=bancos[0].id, fecha=hoy() - timedelta(days=1), monto=D("3500.00"), descripcion="Depósito en ventanilla sin detalle", operacion="991204"
    )
    return bancos


def _personal(db):
    emp = {}
    for k, nombre, area, puesto, sueldo in [
        ("op1", "Rosa Campos", "PLANTA", "Operaria de selección", 1250),
        ("op2", "Nelly Ruiz", "PLANTA", "Operaria de envasado", 1250),
        ("op3", "Iván Mejía", "PLANTA", "Operario de molino", 1350),
        ("sup", "Elena Soto", "SUPERVISION", "Supervisora de planta", 1700),
        ("jp", "Marco Rivas", "JEFATURA", "Jefatura de producción", 2800),
        ("ja", "Diego Torres", "JEFATURA", "Jefatura de administración", 2600),
    ]:
        emp[k] = Empleado(
            documento=f"0000001{len(emp)}",
            nombre=nombre,
            area=area,
            puesto=puesto,
            sueldo=sueldo,
            ingreso=date(2024, 3, 1),
            marcaciones_dia=personal.MARCACIONES[area],
            telefono="900000004",
        )
    db.add_all(emp.values())
    db.flush()
    for atras in range(1, 15):
        d = hoy() - timedelta(days=atras)
        if d.weekday() == 6:
            continue
        for n, e in enumerate(emp.values()):
            fin = 17 + (1 if e.area == "JEFATURA" else 0) + (1 if atras in (2, 5) and n == 2 else 0)
            horas = {5: ["07:58", "10:30", "13:00", "14:00"], 4: ["07:58", "13:00", "14:00"], 2: ["07:40"]}[e.marcaciones_dia] + [f"{fin}:0{n}"]
            db.add_all(Marcacion(empleado_id=e.id, momento=datetime.combine(d, time.fromisoformat(h), LIMA)) for h in horas)
    return emp


def cargar(db, clave: str) -> None:
    if db.scalar(select(Usuario.id).limit(1)):
        sys.exit("La base ya tiene usuarios: los datos de ejemplo solo se cargan en una base vacía")
    us = {rol: Usuario(usuario=u, nombre=n, rol=rol, clave_hash=hash_clave(clave)) for u, n, rol in USUARIOS}
    db.add_all(us.values())
    db.flush()
    G, P, S, A, L = (actor_de(db, us[k]) for k in ("GERENCIA", "PRODUCCION", "SUPERVISION", "ADMINISTRACION", "VENTAS_LIMA"))
    cl, pv, pr, tr = _maestros(db)
    guardar_config(db, "finanzas", {"gastos_fijos_mes": 14000, "meta_ventas_mes": 42000})
    bancos = _historia(db, cl, pr, A)
    emp = _personal(db)

    # stock inicial
    trigo = _lote(db, pr["trigo"], "PLANTA_MP", 3200, 40, P, pv["granos"])
    _lote(db, pr["trigo"], "EXTERNO", 2500, 25, P, pv["cereales"], D("2.05"))
    avena = _lote(db, pr["avena"], "PLANTA_MP", 1400, 20, P, pv["cereales"])
    _lote(db, pr["maiz"], "PLANTA_MP", 420, 30, P, pv["granos"])
    for k, alm, cant, dias in [
        ("harina", "PLANTA_PT", 380, 9),
        ("harina", "PLANTA_PT", 160, 4),
        ("hojuela", "PLANTA_PT", 1100, 12),
        ("morada", "PLANTA_PT", 240, 45),
        ("mote", "PLANTA_PT", 60, 7),
        ("harina", "TRANSITO_LIMA", 60, 9),
        ("hojuela", "TRANSITO_LIMA", 180, 12),
    ]:
        _lote(db, pr[k], alm, cant, dias, P, costo=D("12.50") if k == "harina" else D("2.00"))
    for k, cant in [("bolsa5", 3900), ("bolsa05", 3100), ("costal", 620)]:
        _lote(db, pr[k], "PLANTA_MP", cant, 60, P, pv["envases"])

    # compras: una completa, una en cuarentena y una en serigrafía
    ext, mp = almacen(db, "EXTERNO"), almacen(db, "PLANTA_MP")
    oc1 = compras.crear_oc(
        compras.OCNueva(proveedor_id=pv["cereales"].id, fecha_entrega=hoy(), items=[{"producto_id": pr["avena"].id, "cantidad": 800, "precio": "2.60"}]), db, G
    )
    i1 = compras.recibir(compras.RecepcionNueva(oc_item_id=oc1["items"][0]["id"], almacen_id=mp.id, cantidad=800, sacos=16), db, S)
    compras.liberar(i1["id"], compras.Liberacion(muestreo={"humedad": 12, "danado": 1, "impurezas": "0.3"}, pastillas=12), db, P)
    compras.registrar_factura(oc1["id"], compras.FacturaNueva(numero="F001-00452", fecha=hoy(), total=2080), db, A)
    oc2 = compras.crear_oc(
        compras.OCNueva(
            proveedor_id=pv["granos"].id,
            fecha_entrega=hoy(),
            tipo_flete="PROVEEDOR",
            items=[{"producto_id": pr["trigo"].id, "cantidad": 2000, "precio": "2.18"}, {"producto_id": pr["maiz"].id, "cantidad": 500, "precio": "4.20"}],
        ),
        db,
        G,
    )
    compras.recibir(compras.RecepcionNueva(oc_item_id=oc2["items"][0]["id"], almacen_id=ext.id, cantidad=2000, sacos=40), db, G)
    oc3 = compras.crear_oc(
        compras.OCNueva(proveedor_id=pv["envases"].id, fecha_entrega=_dia(12), items=[{"producto_id": pr["bolsa05"].id, "cantidad": 8000, "precio": "0.12"}]),
        db,
        G,
    )
    compras.seguir_oc(oc3["id"], compras.Seguimiento(seguimiento="EN_SERIGRAFIA"), db, P)
    compras.crear_requerimientos([compras.RequerimientoNuevo(producto_id=pr["maiz"].id, cantidad=600, motivo="Cubrir pedidos de la quincena")], db, P)

    # una fumigación ya cumplida, lista para destapar
    lt = _lote(db, pr["trigo"], "PLANTA_MP", 900, 8, P, pv["granos"])
    lt.estado = "FUMIGACION"
    ini = ahora() - timedelta(days=6)
    db.add(
        Fumigacion(
            lote_id=lt.id,
            cantidad=900,
            dias=5,
            pastillas=14,
            inicio=ini,
            fin_exposicion=ini + timedelta(days=5),
            fin_ventilacion=ini + timedelta(days=5, hours=6),
            usuario_id=P.id,
        )
    )

    # precio vigente y pedidos
    comercial.crear_cotizacion(
        comercial.CotizacionDatos(producto_id=pr["harina"].id, costo_fijo_kg="0.60", margen_pct=28, recargo_credito_pct=4, vigencia_dias=7), db, G
    )

    def pedido(yo, cliente, items, dias, **k):
        return comercial.crear_pedido(
            comercial.PedidoNuevo(cliente_id=cl[cliente].id, fecha_entrega=_dia(dias), items=[{"producto_id": pr[p].id, "cantidad": c} for p, c in items], **k),
            yo,
            db,
        )

    p1 = pedido(G, "comedor", [("harina", 200)], 2, canal="CORREO", oc_cliente="OC-7781")
    pedido(L, "tienda", [("hojuela", 240), ("harina", 20)], 3)
    p3 = pedido(G, "distrib", [("morada", 400)], 5, canal="WHATSAPP")
    p4 = pedido(G, "panaderia", [("mote", 40)], 1, canal="LLAMADA")
    p5 = pedido(G, "comedor", [("harina", 120)], 1, canal="CORREO", oc_cliente="OC-7764")
    for p in (p1, p4, p5):
        comercial.confirmar_pedido(p["id"], comercial.Confirmacion(fecha=_dia(1)), db, P)
    comercial.crear_pedido(
        comercial.PedidoNuevo(
            modalidad="VENTA_DIRECTA",
            cliente_id=cl["panaderia"].id,
            proveedor_id=pv["granos"].id,
            fecha_entrega=hoy(),
            items=[{"producto_id": pr["trigo"].id, "cantidad": 1000, "precio": "2.60", "costo_proveedor": "2.20"}],
        ),
        A,
        db,
    )
    comercial.crear_pedido(
        comercial.PedidoNuevo(
            modalidad="NOTA_PEDIDO", cliente_id=cl["mercado"].id, fecha_entrega=hoy(), items=[{"producto_id": pr["mote"].id, "cantidad": 2, "precio": "98"}]
        ),
        G,
        db,
    )

    # producción: una orden cerrada con balance y varias programadas
    op = produccion.crear_op(produccion.OPNueva(linea="ENVASADO", producto_id=pr["mote"].id, cantidad=20, fecha=hoy(), horas=4), db, P)
    produccion.avanzar(op["id"], db, S)
    produccion.cerrar_op(
        op["id"],
        produccion.Cierre(
            consumos=[{"lote_id": trigo.id, "almacen_id": mp.id, "cantidad": 560}],
            salidas=[
                {"tipo": "PRODUCTO", "cantidad": 20},
                {"tipo": "RECUPERABLE", "producto_id": pr["quebrado"].id, "cantidad": 35},
                {"tipo": "MERMA", "cantidad": 15},
            ],
        ),
        db,
        S,
    )
    produccion.crear_op(produccion.OPNueva(linea="HARINAS", producto_id=pr["morada"].id, pedido_id=p3["id"], cantidad=400, fecha=_dia(1), horas=10), db, P)
    produccion.crear_op(produccion.OPNueva(linea="SELECCION", producto_id=pr["trigo"].id, cantidad=1200, fecha=_dia(1), horas=24), db, P)
    produccion.crear_op(produccion.OPNueva(linea="HOJUELAS", producto_id=pr["hojuela"].id, cantidad=800, fecha=_dia(2), horas=6), db, P)
    for n in range(1, 11):
        for k, kg in (("op1", 180 + n * 3), ("op2", 150 + n * 2)):
            db.add(
                Rendimiento(
                    fecha=hoy() - timedelta(days=n),
                    empleado_id=emp[k].id,
                    producto_id=pr["mote"].id,
                    lote_id=trigo.id,
                    actividad="Selección",
                    inicio="08:00",
                    fin="12:00",
                    horas=4,
                    kg=kg,
                    usuario_id=S.id,
                )
            )
    for k, malla, vel, tostado, enfriado in [
        ("harina", "Malla 40", "Velocidad 3", "20 minutos", "1 hora antes de moler, 1 día antes de envasar"),
        ("hojuela", "Rodillo 0.6 mm", "Velocidad 2", "15 minutos", "1 hora antes de envasar"),
    ]:
        produccion.crear_ficha(
            produccion.FichaDatos(
                producto_id=pr[k].id,
                malla=malla,
                velocidad=vel,
                tostado=tostado,
                enfriado=enfriado,
                cuidados="Limpiar los imanes antes de cambiar de producto.",
            ),
            P,
            db,
        )

    # despachos: uno facturado con portal y otro por cargar
    d1 = despachos.crear_despacho(despachos.DespachoNuevo(pedidos=[p5["id"]]), db, A)
    carga = [{k: x[k] for k in ("pedido_item_id", "lote_id", "almacen_id", "cantidad")} for x in despachos.sugerir_carga(d1["id"], db, P)]
    despachos.cargar(d1["id"], despachos.Carga(items=carga), db, P)
    despachos.validar(d1["id"], db, A)
    cita = datetime.combine(_dia(1), time(9, 30), LIMA)
    despachos.asignar_transporte(d1["id"], despachos.Transporte(transportista_id=tr[0].id, cita=cita), db, A)
    despachos.emitir_guias(d1["id"], db, A)
    facturacion.emitir_factura(facturacion.FacturaNueva(despacho_id=d1["id"]), db, A)
    despachos.crear_despacho(despachos.DespachoNuevo(pedidos=[p4["id"]]), db, A)

    # calidad, reclamos y mantenimiento
    lt_h = db.scalar(select(Lote).where(Lote.producto_id == pr["harina"].id).order_by(Lote.id))
    calidad.crear_certificado(calidad.CertificadoNuevo(lote_id=lt_h.id, humedad="11.8"), db, P)
    calidad.crear_reclamo(
        calidad.ReclamoNuevo(cliente_id=cl["distrib"].id, motivo="ROTO", detalle="Seis bolsas rotas al abrir la paleta", cantidad=6, descuento=58), db, A
    )
    db.add_all(
        [
            Mantenimiento(
                nombre="Calibración de balanza de 500 kg",
                tipo="CALIBRACION",
                responsable="Servicio externo",
                frecuencia_dias=180,
                proximo=hoy() + timedelta(days=4),
            ),
            Mantenimiento(
                nombre="Cambio de fajas del molino", tipo="PREVENTIVO", responsable="Mantenimiento", frecuencia_dias=90, proximo=hoy() - timedelta(days=2)
            ),
            Mantenimiento(
                nombre="Análisis microbiológico", tipo="LABORATORIO", responsable="Laboratorio", frecuencia_dias=120, proximo=hoy() + timedelta(days=30)
            ),
        ]
    )

    # finanzas
    mes = hoy().replace(day=1)
    anterior = (mes - timedelta(days=1)).strftime("%Y-%m")
    db.add_all(
        [
            Obligacion(nombre="IGV y renta", periodo=anterior, vence=hoy() + timedelta(days=2), monto=1840),
            Obligacion(nombre="EsSalud y ONP", periodo=anterior, vence=hoy() + timedelta(days=6), monto=1410),
            Obligacion(nombre="Fraccionamiento", periodo=anterior, vence=hoy() + timedelta(days=15)),
            Prestamo(entidad="Banco Uno", cuota=3200, cuotas_total=24, cuotas_pagadas=15, proximo_vencimiento=hoy() + timedelta(days=5)),
            Prestamo(entidad="Caja Dos", cuota=1450, cuotas_total=18, cuotas_pagadas=4, proximo_vencimiento=hoy() + timedelta(days=12)),
            CuentaPagar(
                proveedor_id=pv["lab"].id,
                documento="F002-00118",
                fecha=hoy() - timedelta(days=10),
                vence=hoy() + timedelta(days=5),
                monto=640,
                saldo=640,
                categoria="LABORATORIO",
            ),
            CajaChica(fecha=hoy() - timedelta(days=5), concepto="Reposición de caja", categoria="REPOSICION", monto=500, usuario_id=A.id),
            CajaChica(fecha=hoy() - timedelta(days=2), concepto="Flete interno al almacén externo", categoria="FLETE_INTERNO", monto=-60, usuario_id=A.id),
            Tramite(nombre="Renovación de alquiler del almacén", entidad="Arrendador", tipo="ALQUILER", vence=hoy() + timedelta(days=6), requiere_firma=True),
            Tramite(nombre="Reclamo por servicio de internet", entidad="Operador", tipo="RECLAMO", vence=hoy() + timedelta(days=12)),
        ]
    )
    db.flush()
    plan = finanzas.crear_planilla(db, A)
    for x in plan["pagos"]:
        finanzas.cambiar_pago(x["id"], finanzas.PagoCambio(cuenta_id=bancos[0].id), db, A)
    finanzas.proponer(plan["id"], db, A)

    # personal
    personal.crear_permiso(personal.PermisoNuevo(empleado_id=emp["op1"].id, motivo="Cita médica", desde=_dia(1), hasta=_dia(1)), db, A)
    personal.solicitar_personal(personal.ContratacionNueva(puesto="Operario de envasado", area="PLANTA", fecha_ingreso=_dia(10)), db, P)
    inventario.contar(inventario.ConteoNuevo(lote_id=avena.id, almacen_id=mp.id, contado=1392, motivo="Conteo semanal"), db, S)
    db.commit()


def main() -> None:
    p = argparse.ArgumentParser(description="Carga datos de ejemplo ficticios en una base vacía")
    p.add_argument("--clave", help="clave de los cinco usuarios; si no se indica, se genera una")
    clave = p.parse_args().clave or secrets.token_urlsafe(9)
    if len(clave) < CLAVE_MINIMA:
        sys.exit(f"La clave necesita al menos {CLAVE_MINIMA} caracteres")
    with Sesion() as db:
        cargar(db, clave)
    print(f"Datos de ejemplo listos. Usuarios: {', '.join(u for u, _, _ in USUARIOS)}. Clave: {clave}")


if __name__ == "__main__":
    main()
