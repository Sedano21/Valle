"""Los flujos validados con cada área, de punta a punta y con el perfil que hace cada paso."""

from datetime import date, timedelta
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook
from pypdf import PdfReader

from app.db import ahora, hoy
from app.modelos import Fumigacion, PasoProduccion


def laborable(n=1) -> str:
    d = hoy() + timedelta(days=n)
    while d.weekday() > 4:
        d += timedelta(days=1)
    return d.isoformat()


def stock(p, producto_id):
    return next(x["stock"] for x in p.get("/productos") if x["id"] == producto_id)


def test_compra_cuarentena_fumigacion_y_tres_vias(perfiles, ids, db):
    g, p, s, a = perfiles.gerencia, perfiles.produccion, perfiles.supervision, perfiles.administracion
    trigo, mp = ids.producto("Trigo en grano"), ids.almacen("PLANTA_MP")
    antes = stock(g, trigo)
    oc = g.post("/ordenes-compra", {"proveedor_id": ids.proveedor("Granos"), "fecha_entrega": laborable(), "items": [
        {"producto_id": trigo, "cantidad": 1000, "precio": 2.5}]})  # fmt: skip
    assert oc["alzas"], "un precio mayor avisa para revisar el costeo"
    item = oc["items"][0]["id"]
    s.post("/recepciones", {"oc_item_id": item, "almacen_id": mp, "cantidad": 1200}, 409)
    r = s.post("/recepciones", {"oc_item_id": item, "almacen_id": mp, "cantidad": 1000})
    assert r["estado"] == "CUARENTENA" and stock(g, trigo) == antes

    # sin muestreo no hay pago
    f = {"numero": "F009-1", "fecha": hoy().isoformat(), "total": 2500}
    assert "cuarentena" in a.post(f"/ordenes-compra/{oc['id']}/factura", f)["facturas"][0]["observacion"]
    a.post(f"/facturas-compra/{a.get('/ordenes-compra')[0]['facturas'][0]['id']}/aceptar", {"nota": "revisado"}, 409)

    g.post(f"/recepciones/{r['id']}/liberar", {"muestreo": {"humedad": 12, "danado": 1, "impurezas": 0.2}}, 403)
    s.post(f"/recepciones/{r['id']}/liberar", {"muestreo": {"humedad": 16, "danado": 1, "impurezas": 0.2}}, 409)
    x = s.post(f"/recepciones/{r['id']}/liberar", {"muestreo": {"humedad": 12, "danado": 1, "impurezas": 0.2}, "pastillas": 10})
    assert x["lote"].startswith("MPT") and x["lote_estado"] == "FUMIGACION" and stock(g, trigo) == antes

    fum = next(q for q in p.get("/fumigaciones") if q["lote"] == x["lote"])
    p.post(f"/fumigaciones/{fum['id']}/destapar", estado=409)
    db.get(Fumigacion, fum["id"]).fin_ventilacion = ahora() - timedelta(minutes=1)
    db.commit()
    p.post(f"/fumigaciones/{fum['id']}/destapar")
    assert stock(g, trigo) == antes + 1000
    cert = next(c for c in p.get("/certificados") if c["lote"] == x["lote"])
    assert p.post(f"/certificados/{cert['id']}/firmar")["firma"]

    fid = a.get("/ordenes-compra")[0]["facturas"][0]["id"]
    assert a.post(f"/facturas-compra/{fid}/aceptar", {"nota": "peso conforme"})["estado"] == "VALIDADA"
    assert any(c["documento"] == "F009-1" and c["saldo"] == 2500 for c in a.get("/cuentas-pagar"))


def test_factura_antes_que_la_mercaderia_no_impide_recibir(perfiles, ids):
    g, s, a = perfiles.gerencia, perfiles.supervision, perfiles.administracion
    oc = g.post("/ordenes-compra", {"proveedor_id": ids.proveedor("Granos"), "fecha_entrega": laborable(), "items": [
        {"producto_id": ids.producto("Trigo en grano"), "cantidad": 100, "precio": 2}]})  # fmt: skip
    f = {"numero": "F009-2", "fecha": hoy().isoformat(), "total": 200}
    x = a.post(f"/ordenes-compra/{oc['id']}/factura", f)
    assert x["estado"] == "EMITIDA" and "no hay ingreso" in x["facturas"][0]["observacion"]
    assert oc["id"] in [o["id"] for o in s.get("/ordenes-compra?abiertas=true")]
    s.post("/recepciones", {"oc_item_id": oc["items"][0]["id"], "almacen_id": ids.almacen("PLANTA_MP"), "cantidad": 100})
    assert next(o for o in a.get("/ordenes-compra") if o["id"] == oc["id"])["estado"] == "OBSERVADA"


def test_rechazo_devuelve_y_libera_la_orden(perfiles, ids):
    ing = next(x for x in perfiles.produccion.get("/recepciones")["ingresos"] if x["estado"] == "CUARENTENA")
    x = perfiles.produccion.post(f"/recepciones/{ing['id']}/rechazar", {"devolucion": "PROVEEDOR_RECOGE", "motivo": "Humedad alta"})
    assert x["estado"] == "DEVUELTO"
    assert all(e["lote"] != ing["lote"] for e in perfiles.gerencia.get("/existencias"))
    oc = next(o for o in perfiles.gerencia.get("/ordenes-compra") if o["codigo"] == ing["oc"])
    assert oc["estado"] == "EMITIDA"


def test_produccion_con_enfriado_y_balance(perfiles, ids, db):
    p, s = perfiles.produccion, perfiles.supervision
    harina, trigo = ids.producto("Harina de trigo"), ids.producto("Trigo en grano")
    op = p.post("/ordenes-produccion", {"linea": "HARINAS", "producto_id": harina, "cantidad": 100, "fecha": laborable(3), "horas": 6})
    assert [x["nombre"] for x in op["pasos"]][-2:] == ["Codificado de envases", "Envasado (tras 1 día de enfriado)"]
    s.post(f"/ordenes-produccion/{op['id']}/avanzar")
    assert "enfriado" in s.post(f"/ordenes-produccion/{op['id']}/avanzar", estado=409)["detail"].lower()
    for paso in db.query(PasoProduccion).filter_by(op_id=op["id"]):
        paso.espera_min = 0
    db.commit()
    for _ in range(len(op["pasos"]) - 1):
        s.post(f"/ordenes-produccion/{op['id']}/avanzar")

    lote = next(e for e in p.get("/existencias") if e["producto_id"] == trigo and e["estado"] == "DISPONIBLE" and e["almacen_codigo"] == "PLANTA_MP")
    consumo = [{"lote_id": lote["lote_id"], "almacen_id": lote["almacen_id"], "cantidad": 560}]
    s.post(f"/ordenes-produccion/{op['id']}/cerrar", {"consumos": consumo, "salidas": [{"tipo": "PRODUCTO", "cantidad": 200}]}, 409)
    antes = stock(p, harina)
    x = s.post(f"/ordenes-produccion/{op['id']}/cerrar", {"consumos": consumo, "salidas": [
        {"tipo": "PRODUCTO", "cantidad": 100}, {"tipo": "RECUPERABLE", "producto_id": ids.producto("afrecho"), "cantidad": 40},
        {"tipo": "MERMA", "cantidad": 10}]})  # fmt: skip
    assert x["aprovechable_pct"] == pytest.approx(89.3, abs=0.05)
    assert next(q["kg"] for q in x["salidas"] if q["tipo"] == "PERDIDA") == 10
    assert stock(p, harina) == antes + 100


def test_capacidad_de_linea(perfiles, ids):
    datos = {"linea": "HOJUELAS", "producto_id": ids.producto("Hojuela"), "cantidad": 10, "fecha": laborable(20), "horas": 6}
    perfiles.produccion.post("/ordenes-produccion", datos)
    assert "2 h libres" in perfiles.produccion.post("/ordenes-produccion", datos, 409)["detail"]


def test_no_usa_lotes_en_cuarentena(perfiles, ids):
    e = next(x for x in perfiles.gerencia.get("/existencias") if x["estado"] == "CUARENTENA")
    op = perfiles.produccion.post(
        "/ordenes-produccion", {"linea": "ENVASADO", "producto_id": ids.producto("mote"), "cantidad": 1, "fecha": laborable(4), "horas": 1}
    )
    perfiles.supervision.post(f"/ordenes-produccion/{op['id']}/avanzar")
    cierre = {"consumos": [{"lote_id": e["lote_id"], "almacen_id": e["almacen_id"], "cantidad": 30}], "salidas": [{"tipo": "PRODUCTO", "cantidad": 1}]}
    r = perfiles.supervision.post(f"/ordenes-produccion/{op['id']}/cerrar", cierre, 409)
    assert "cuarentena" in r["detail"]


def _despachar(perfiles, ids, cliente, cantidad=10, cita=True, **pedido):
    g, p, a = perfiles.gerencia, perfiles.produccion, perfiles.administracion
    ped = g.post("/pedidos", {"cliente_id": ids.cliente(cliente), "fecha_entrega": laborable(), "items": [
        {"producto_id": ids.producto("Harina de trigo"), "cantidad": cantidad}], **pedido})  # fmt: skip
    p.post(f"/pedidos/{ped['id']}/confirmar", {"fecha": laborable()})
    d = a.post("/despachos", {"pedidos": [ped["id"]]})
    carga = [{k: x[k] for k in ("pedido_item_id", "lote_id", "almacen_id", "cantidad")} for x in p.get(f"/despachos/{d['id']}/sugerencia")]
    p.put(f"/despachos/{d['id']}/carga", {"items": carga})
    a.post(f"/despachos/{d['id']}/validar")
    t = {"transportista_id": ids.transportista("Cordillera")}
    if cita:
        t["cita"] = f"{laborable(2)}T09:30:00-05:00"
    return ped, a.post(f"/despachos/{d['id']}/transporte", t)


def test_pedido_a_cobro_con_portal(perfiles, ids):
    a, g = perfiles.administracion, perfiles.gerencia
    harina = ids.producto("Harina de trigo")
    antes = stock(g, harina)
    ped, d = _despachar(perfiles, ids, "Comedores", 30)
    d = a.post(f"/despachos/{d['id']}/guias")
    assert [x["tipo"] for x in d["guias"]] == ["TRASLADO", "VENTA"] and stock(g, harina) == antes - 30

    # la guía sale sin OC, la factura no
    assert "OC del cliente" in a.post("/comprobantes/factura", {"despacho_id": d["id"]}, 409)["detail"]
    f = a.post("/comprobantes/factura", {"despacho_id": d["id"], "oc_cliente": "OC-9001"})
    assert f["tipo"] == "FACTURA" and f["estado"] == "ACEPTADA" and f["lotes"] and f["portal_estado"] == "POR_SUBIR"
    a.post("/comprobantes/factura", {"despacho_id": d["id"]}, 409)

    a.post(f"/comprobantes/{f['id']}/sustento", estado=409)
    pdf = a.get(f"/comprobantes/{f['id']}/pdf").content
    for tipo in ("VALIDACION", "GUIA_SELLADA", "RESUMEN", "OC"):
        a.post("/archivos", data={"entidad": "comprobante", "entidad_id": f["id"], "tipo": tipo}, files={"archivo": (f"{tipo}.pdf", pdf, "application/pdf")})
    s = a.post(f"/comprobantes/{f['id']}/sustento")
    assert len(PdfReader(BytesIO(a.get(f"/archivos/{s['id']}").content)).pages) == 5
    a.post(f"/comprobantes/{f['id']}/portal", {"estado": "SUBIDO"})
    f = a.post(f"/comprobantes/{f['id']}/portal", {"estado": "APROBADO"})
    vence = date.fromisoformat(f["vence"])
    assert vence.day in (9, 25) and (vence - hoy()).days >= 30

    # abono parcial y saldo final
    m = a.post("/movimientos", {"cuenta_id": ids.cuenta("corriente"), "fecha": hoy().isoformat(), "monto": f["total"], "descripcion": "Depósito"})
    r = a.post(f"/movimientos/{m['id']}/conciliar", {"cliente_id": f["cliente_id"], "aplicaciones": [{"comprobante_id": f["id"], "monto": 100}]})
    assert r["aplicaciones"][0]["saldo"] == pytest.approx(f["total"] - 100)
    a.post(f"/movimientos/{m['id']}/conciliar", {"cliente_id": f["cliente_id"], "aplicaciones": [{"comprobante_id": f["id"], "monto": f["total"]}]}, 409)
    a.post(
        f"/movimientos/{m['id']}/conciliar", {"cliente_id": f["cliente_id"], "aplicaciones": [{"comprobante_id": f["id"], "monto": round(f["total"] - 100, 2)}]}
    )
    assert g.get(f"/pedidos/{ped['id']}")["estado"] == "COBRADO"


def test_vehiculo_no_apto_y_cita(perfiles, ids):
    with pytest.raises(AssertionError, match="cita"):
        _despachar(perfiles, ids, "Comedores", 5, cita=False)


def test_anular_guias_repone_stock(perfiles, ids):
    a = perfiles.administracion
    harina = ids.producto("Harina de trigo")
    antes = stock(a, harina)
    _, d = _despachar(perfiles, ids, "Trigal", 12, cita=False)
    a.post(f"/despachos/{d['id']}/guias")
    assert stock(a, harina) == antes - 12
    x = a.post(f"/despachos/{d['id']}/anular-guias", {"motivo": "Cambio de chofer"})
    assert x["estado"] == "VALIDADO" and stock(a, harina) == antes


def test_nota_de_credito_por_reclamo(perfiles, ids):
    a, p = perfiles.administracion, perfiles.produccion
    rec = next(x for x in a.get("/reclamos") if x["estado"] == "ABIERTO")
    p.post(f"/reclamos/{rec['id']}/decidir", {"decision": "MERMA_ANIMAL", "descuento": 58})
    fac = next(c for c in a.get(f"/comprobantes?tipo=FACTURA&cliente_id={rec['cliente_id']}") if c["saldo"] > 100)
    nota = {"referencia_id": fac["id"], "motivo": "DEVOLUCION", "descripcion": "Bolsas rotas", "monto": 58, "reclamo_id": rec["id"]}
    n = a.post("/comprobantes/nota", nota)
    assert n["codigo"].startswith("FC01") and n["referencia"] == fac["codigo"]
    assert a.get("/cuentas-cobrar")["documentos"] and next(x for x in a.get("/comprobantes") if x["id"] == fac["id"])["saldo"] == pytest.approx(
        fac["saldo"] - n["total"]
    )
    a.post("/comprobantes/nota", nota, 409)
    a.post("/comprobantes/nota", {**nota, "reclamo_id": None, "motivo": "REBATE", "monto": 999999}, 409)
    a.post(f"/comprobantes/{n['id']}/anular", {"motivo": "Error de monto"})
    assert next(x for x in a.get("/reclamos") if x["id"] == rec["id"])["estado"] == "DECIDIDO"


def test_venta_directa_y_nota_de_pedido(perfiles, ids):
    a = perfiles.administracion
    vd = next(p for p in a.get("/pedidos?modalidad=VENTA_DIRECTA"))
    f = a.post("/comprobantes/factura", {"pedido_id": vd["id"]})
    assert f["total"] == 2600
    assert any(c["pedido_id"] == vd["id"] and c["monto"] == 2200 for c in a.get("/cuentas-pagar"))
    np = a.get("/pedidos?modalidad=NOTA_PEDIDO")[0]
    mote = ids.producto("mote")
    antes = stock(a, mote)
    perfiles.gerencia.post(f"/pedidos/{np['id']}/anular", {"motivo": "Cliente desistió"})
    assert stock(a, mote) == antes + 2


def test_planilla_de_pagos(perfiles, ids):
    a, g = perfiles.administracion, perfiles.gerencia
    p = a.get("/planillas-pago")["planillas"][0]
    assert [x["prioridad"] for x in p["pagos"]] == sorted(x["prioridad"] for x in p["pagos"])
    a.post(f"/planillas-pago/{p['id']}/aprobar", {"montos": {}}, 403)
    proveedor = next(x for x in p["pagos"] if x["cuenta_pagar_id"])
    otros = {x["id"]: 0 for x in p["pagos"] if x["id"] != proveedor["id"]}
    mitad = round(proveedor["propuesto"] / 2, 2)
    p = g.post(f"/planillas-pago/{p['id']}/aprobar", {"montos": {**otros, proveedor["id"]: mitad}})
    a.post(f"/pagos/{next(iter(otros))}/ejecutar", {"operacion": "000111"}, 409)
    p = a.post(f"/pagos/{proveedor['id']}/ejecutar", {"operacion": "000222"})
    assert p["estado"] == "PAGADA"
    a.post(f"/pagos/{proveedor['id']}/ejecutar", {"operacion": "000223"}, 409)
    cp = next(c for c in a.get("/cuentas-pagar") if c["id"] == proveedor["cuenta_pagar_id"])
    assert cp["saldo"] == pytest.approx(proveedor["propuesto"] - mitad)
    g.post(f"/pagos/{proveedor['id']}/auditar")
    assert {x["categoria"] for x in perfiles.produccion.get("/planillas-pago")["planillas"][0]["pagos"]} <= {"LABORATORIO"}


def test_huellero_horas_y_planilla(perfiles, db):
    a, p, g = perfiles.administracion, perfiles.produccion, perfiles.gerencia
    emp = {e["nombre"]: e for e in a.get("/empleados")}
    e = emp["Rosa Campos"]
    dia = (hoy() - timedelta(days=20)).isoformat()
    csv = f"DNI,Fecha,Hora\n{e['documento']},{dia},07:00\n{e['documento']},{dia},19:00\n99999999,{dia},08:00\n".encode()
    r = a.post("/huellero", files={"archivo": ("huella.csv", csv, "text/csv")})
    assert (r["creados"], r["repetidos"], r["desconocidos"]) == (2, 0, ["99999999"])
    assert a.post("/huellero", files={"archivo": ("huella.csv", csv, "text/csv")})["repetidos"] == 2
    f = next(x for x in a.get(f"/asistencia?dia={dia}")["filas"] if x["empleado_id"] == e["id"])
    assert (f["horas"], f["extras"]) == (11, 3)
    p.post("/horas", {"empleado_id": e["id"], "fecha": dia, "horas": 4}, 409)
    g.post("/horas", {"empleado_id": e["id"], "fecha": dia, "horas": 3}, 403)
    p.post("/horas", {"empleado_id": e["id"], "fecha": dia, "horas": 3})
    x = next(q for q in a.get(f"/planilla/{dia[:7]}")["filas"] if q["empleado_id"] == e["id"])
    hora = 1250 / 240
    assert x["extras"] == pytest.approx(hora * 2 * 1.25 + hora * 1.35, abs=0.01)
    assert x["neto"] == pytest.approx(x["bruto"] * 0.87, abs=0.02)
    assert a.get(f"/planilla/{dia[:7]}/boleta/{e['id']}").content.startswith(b"%PDF")


def test_jefaturas_no_salen_juntas(perfiles):
    a, g = perfiles.administracion, perfiles.gerencia
    jefes = [e["id"] for e in a.get("/empleados") if e["area"] == "JEFATURA"]
    ps = [a.post("/permisos", {"empleado_id": e, "motivo": "Vacaciones", "desde": laborable(30), "hasta": laborable(35)}) for e in jefes]
    perfiles.produccion.post(f"/permisos/{ps[0]['id']}/decidir", {"aprobar": True}, 403)
    g.post(f"/permisos/{ps[0]['id']}/decidir", {"aprobar": True})
    g.post(f"/permisos/{ps[1]['id']}/decidir", {"aprobar": True}, 409)


def test_contratacion_llega_a_planilla(perfiles):
    g, a = perfiles.gerencia, perfiles.administracion
    c = a.get("/contrataciones")
    s = c["solicitudes"][0]
    g.post(f"/contrataciones/{s['id']}/decidir", {"aprobar": True}, 409)
    g.post(f"/contrataciones/{s['id']}/decidir", {"aprobar": True, "sueldo": 1200})
    x = a.post(f"/contrataciones/{s['id']}/avanzar", {"checklist": dict.fromkeys(c["pasos"], True), "documento": "00000099", "nombre": "Persona Contratada"})
    assert x["estado"] == "COMPLETADA" and any(e["documento"] == "00000099" for e in a.get("/empleados"))


def test_conteo_y_traslado(perfiles, ids):
    p, g = perfiles.produccion, perfiles.gerencia
    c = p.get("/conteos")[0]
    p.post(f"/conteos/{c['id']}/decidir", {"aplicar": True})
    e = next(x for x in p.get("/existencias") if x["lote_id"] == c["lote_id"])
    assert e["cantidad"] == c["contado"]
    ext, mp, pt = (ids.almacen(x) for x in ("EXTERNO", "PLANTA_MP", "PLANTA_PT"))
    lote = next(x for x in g.get("/existencias") if x["almacen_id"] == ext and x["estado"] == "DISPONIBLE")
    g.post("/traslados", {"lote_id": lote["lote_id"], "desde_id": ext, "hacia_id": mp, "cantidad": 100})
    g.post("/traslados", {"lote_id": lote["lote_id"], "desde_id": mp, "hacia_id": pt, "cantidad": 100}, 409)
    assert any("almacén externo" in n["titulo"] for n in p.get("/avisos")["avisos"])


def test_importar_plantillas(perfiles):
    a = perfiles.administracion
    wb = Workbook()
    wb.active.append(["DocumentoIdentidad", "RazonSocial", "Departamento"])
    wb.active.append(["20123456781", "Cliente Importado S.A.C.", "Junín"])
    wb.active.append(["abc", "Documento malo", "Lima"])
    b = BytesIO()
    wb.save(b)
    r = a.post("/importar/clientes", files={"archivo": ("clientes.xlsx", b.getvalue(), "application/octet-stream")})
    assert r["creados"] == 1 and r["errores"][0]["fila"] == 3
    assert next(c for c in a.get("/clientes") if c["documento"] == "20123456781")["zona"] == "HUANCAYO"


def test_reportes_se_generan(perfiles):
    a, g, p = perfiles.administracion, perfiles.gerencia, perfiles.produccion
    mes = f"{hoy():%Y-%m}"
    libro = load_workbook(BytesIO(a.get(f"/cierre/{mes}/excel").content))
    assert libro["Ventas"].max_row > 1
    assert a.get(f"/cierre/{mes}/paquete").content.startswith(b"PK")
    assert a.get(f"/planilla/{mes}/excel").content.startswith(b"PK")
    assert g.get("/tablero/pdf").content.startswith(b"%PDF")
    t = g.get("/tablero")
    assert len(t["serie"]) == 6 and t["equilibrio"] and t["productos"]
    for ruta in (f"/ordenes-compra/{g.get('/ordenes-compra')[0]['id']}/pdf", f"/cotizaciones/{g.get('/cotizaciones')[0]['id']}/pdf"):
        assert g.get(ruta).content.startswith(b"%PDF")
    assert p.get(f"/certificados/{p.get('/certificados')[0]['id']}/pdf").content.startswith(b"%PDF")
    guia = next(d for d in a.get("/despachos") if d["guias"])["guias"][0]
    assert a.get(f"/guias/{guia['id']}/pdf").content.startswith(b"%PDF")


@pytest.mark.parametrize("nombre", ["gerencia", "produccion", "supervision", "administracion", "ventas"])
def test_alertas_apuntan_a_pantallas_del_perfil(perfiles, nombre):
    p = getattr(perfiles, nombre)
    assert p.get("/avisos")["alertas"]
    assert p.get("/buscar?q=ha") is not None


def test_stock_nunca_negativo(perfiles):
    p = perfiles.produccion
    e = next(x for x in p.get("/existencias") if x["estado"] == "DISPONIBLE")
    otro = next(a["id"] for a in p.get("/almacenes") if a["codigo"] == "EXTERNO" and a["id"] != e["almacen_id"])
    r = p.post("/traslados", {"lote_id": e["lote_id"], "desde_id": e["almacen_id"], "hacia_id": otro, "cantidad": e["cantidad"] + 1}, 409)
    assert "insuficiente" in r["detail"]
    assert next(x for x in p.get("/existencias") if x["lote_id"] == e["lote_id"] and x["almacen_id"] == e["almacen_id"])["cantidad"] == e["cantidad"]
