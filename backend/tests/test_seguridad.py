import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db import LOCAL
from app.main import app
from app.modelos import Usuario
from app.permisos import PERMISOS, ROLES

from .conftest import CLAVE


def test_sin_sesion_no_entra_a_nada(entrar):
    http = TestClient(app, headers={"X-Requested-With": "valle"})
    libres = {"/api/salud", "/api/sesion"}
    for ruta, metodos in app.openapi()["paths"].items():
        if ruta in libres:
            continue
        for metodo in metodos:
            concreta = ruta
            for p in ("{id_}", "{cuenta_id}", "{cliente_id}", "{producto_id}", "{empleado_id}"):
                concreta = concreta.replace(p, "1")
            r = http.request(metodo.upper(), concreta.replace("{periodo}", "2026-12").replace("{tipo}", "clientes").replace("{clave}", "costeo"))
            assert r.status_code == 401, f"{metodo} {ruta} respondió {r.status_code}"


def test_escribir_exige_cabecera_propia(entrar):
    p = entrar("gerencia")
    r = p.http.post("/api/avisos/leidos", headers={"X-Requested-With": ""})
    assert r.status_code == 403


def test_bloqueo_tras_cinco_intentos(entrar):
    http = TestClient(app, headers={"X-Requested-With": "valle"})
    for _ in range(5):
        assert http.post("/api/sesion", json={"usuario": "ventas", "clave": "mala"}).status_code == 401
    r = http.post("/api/sesion", json={"usuario": "ventas", "clave": CLAVE})
    assert r.status_code == 429


def test_clave_temporal_obliga_a_cambiarla(entrar):
    g = entrar("gerencia")
    g.post("/usuarios", {"usuario": "nueva", "nombre": "Persona Nueva", "rol": "SUPERVISION", "clave": "temporal-123"})
    n = entrar("nueva", "temporal-123")
    n.get("/pedidos", 403)
    n.post("/yo/clave", {"actual": "temporal-123", "nueva": "definitiva-123"})
    n.get("/pedidos")


@pytest.mark.parametrize("ruta,permiso", [
    ("/tablero", "tablero.ver"), ("/usuarios", "usuarios.admin"), ("/auditoria", "usuarios.admin"), ("/cuentas-cobrar", "cobranzas.ver"),
    ("/planilla/2026-12", "personal.planilla"), ("/costeo", "costeo.ver"), ("/ordenes-compra", "compras.ver"), ("/plan", "produccion.ver"),
    ("/despachos", "despachos.ver"), ("/tramites", "tramites.ver"), ("/reclamos", "reclamos.ver"), ("/comprobantes", "facturacion.ver"),
    ("/cierre/2026-12", "contabilidad.ver"), ("/fichas", "fichas.ver"), ("/empleados", "personal.ver"),
])  # fmt: skip
def test_matriz_de_roles(perfiles, ruta, permiso):
    for rol, nombre in zip(ROLES, ("gerencia", "produccion", "supervision", "administracion", "ventas"), strict=True):
        getattr(perfiles, nombre).get(ruta, 200 if rol in PERMISOS[permiso] else 403)


def test_ventas_lima_solo_ve_lima(perfiles, ids):
    v = perfiles.ventas
    assert {c["zona"] for c in v.get("/clientes")} == {"LIMA"}
    huancayo = ids.cliente("Panificadora")
    assert all(p["cliente_id"] != huancayo for p in v.get("/pedidos"))
    assert all(c["cliente_id"] != huancayo for c in v.get("/comprobantes"))
    ajeno = next(p["id"] for p in perfiles.gerencia.get("/pedidos") if p["cliente_id"] == huancayo)
    v.get(f"/pedidos/{ajeno}", 404)
    item = {"producto_id": ids.producto("mote"), "cantidad": 1}
    v.post("/pedidos", {"cliente_id": huancayo, "fecha_entrega": "2099-01-01", "items": [item]}, 409)


def test_no_se_filtran_sueldos_ni_claves(perfiles):
    assert all("sueldo" not in e for e in perfiles.produccion.get("/empleados"))
    assert all("clave_hash" not in u for u in perfiles.gerencia.get("/usuarios")["usuarios"])


def test_cobertura_presta_permisos_y_no_deja_salir_juntas(perfiles, entrar, db):
    us = {u["usuario"]: u["id"] for u in perfiles.gerencia.get("/usuarios")["usuarios"]}
    hoy = perfiles.gerencia.get("/yo")["hoy"]
    perfiles.supervision.get("/tramites", 403)
    perfiles.gerencia.post("/coberturas", {"titular_id": us["administracion"], "reemplazo_id": us["supervision"], "desde": hoy, "hasta": hoy})
    perfiles.supervision.get("/tramites")
    perfiles.gerencia.post("/coberturas", {"titular_id": us["produccion"], "reemplazo_id": us["gerencia"], "desde": hoy, "hasta": hoy}, 409)


@pytest.mark.parametrize("orden", ["UPDATE {} SET id = id", "DELETE FROM {}", "TRUNCATE {} CASCADE"])
@pytest.mark.parametrize("tabla", ["auditoria", "kardex"])
def test_historial_inmutable(db, orden, tabla):
    if LOCAL and orden.startswith("TRUNCATE"):
        pytest.skip("SQLite no tiene TRUNCATE")
    with pytest.raises(DBAPIError, match="no se puede modificar"):
        db.execute(text(orden.format(tabla)))


def test_archivos_disfrazados(perfiles):
    a = perfiles.administracion
    tramite = a.get("/tramites")[0]["id"]
    datos = {"entidad": "tramite", "entidad_id": tramite, "tipo": "OTRO"}
    a.post("/archivos", None, 415, data=datos, files={"archivo": ("x.pdf", b"<script>", "application/pdf")})
    a.post("/archivos", None, 415, data=datos, files={"archivo": ("x.html", b"<html>", "text/html")})
    f = a.post("/archivos", None, data=datos, files={"archivo": ("../../carta.pdf", b"%PDF-1.4 x", "application/pdf")})
    assert f["nombre"] == "carta.pdf"
    perfiles.supervision.get(f"/archivos/{f['id']}", 403)


def test_desactivar_cierra_la_sesion(perfiles, db):
    u = db.query(Usuario).filter_by(usuario="ventas").one()
    perfiles.gerencia.patch(f"/usuarios/{u.id}", {"activo": False})
    perfiles.ventas.get("/yo", 401)
