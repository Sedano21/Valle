import hashlib
import os
from pathlib import Path

os.environ["VG_DATABASE_URL"] = os.environ.get("VG_TEST_DATABASE_URL", "postgresql+psycopg://valle:valle@localhost:5432/valle_test")
os.environ["VG_COOKIE_SEGURA"] = "false"
os.environ["VG_SUNAT_PROVEEDOR"] = "simulado"

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import seguridad
from app.config import ajustes
from app.db import LOCAL, engine, get_db
from app.local import crear_esquema
from app.main import app
from app.seed import cargar

CLAVE = "clave-de-prueba-1"
# El costo real de scrypt haría cada inicio de sesión de las pruebas muy lento.
seguridad._scrypt = lambda clave, sal: hashlib.scrypt(clave.encode(), salt=sal, n=2, r=1, p=1)


@pytest.fixture(scope="session", autouse=True)
def base(tmp_path_factory):
    """Crea el esquema (con las migraciones reales en PostgreSQL) y carga los datos de ejemplo una sola vez."""
    assert "test" in engine.url.database, "Las pruebas borran la base: usa una que diga «test»"
    ajustes().archivos_dir = tmp_path_factory.mktemp("archivos")
    if LOCAL:
        Path(engine.url.database).unlink(missing_ok=True)
        crear_esquema()
    else:
        with engine.begin() as c:
            c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
        command.upgrade(Config(Path(__file__).parent.parent / "alembic.ini"), "head")
    with Session(engine, expire_on_commit=False) as db:
        cargar(db, CLAVE)


@pytest.fixture
def db():
    """Cada prueba trabaja dentro de una transacción que se descarta al terminar."""
    with engine.connect() as c:
        t = c.begin()
        with Session(c, join_transaction_mode="create_savepoint", expire_on_commit=False) as s:
            yield s
        t.rollback()


class Perfil:
    """Cliente HTTP con la sesión de un usuario. Falla si el estado no es el esperado y devuelve el JSON."""

    def __init__(self, usuario: str, clave: str = CLAVE):
        self.http = TestClient(app, headers={"X-Requested-With": "valle"})
        self.pedir("POST", "/sesion", json={"usuario": usuario, "clave": clave})

    def pedir(self, metodo: str, ruta: str, estado: int = 200, **k):
        r = self.http.request(metodo, f"/api{ruta}", **k)
        assert r.status_code == estado, f"{metodo} {ruta} → {r.status_code}: {r.text[:400]}"
        return r.json() if r.headers.get("content-type", "").startswith("application/json") else r

    def get(self, ruta, estado=200, **k):
        return self.pedir("GET", ruta, estado, **k)

    def post(self, ruta, datos=None, estado=200, **k):
        return self.pedir("POST", ruta, estado, json=datos, **k)

    def put(self, ruta, datos, estado=200):
        return self.pedir("PUT", ruta, estado, json=datos)

    def patch(self, ruta, datos, estado=200):
        return self.pedir("PATCH", ruta, estado, json=datos)


@pytest.fixture
def entrar(db):
    def sesion():
        # Igual que get_db: confirma al terminar y revierte lo que falló.
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.expire_all()

    app.dependency_overrides[get_db] = sesion
    yield Perfil
    app.dependency_overrides.clear()


@pytest.fixture
def perfiles(entrar):
    class Todos:
        gerencia = entrar("gerencia")
        produccion = entrar("produccion")
        supervision = entrar("supervision")
        administracion = entrar("administracion")
        ventas = entrar("ventas")

    return Todos


@pytest.fixture
def ids(perfiles):
    """Identificadores por nombre corto para escribir pruebas legibles."""
    g = perfiles.gerencia

    def por(lista, campo="nombre"):
        return lambda trozo: next(x for x in lista if trozo.lower() in x[campo].lower())["id"]

    class Ids:
        producto = staticmethod(por(g.get("/productos")))
        cliente = staticmethod(por(g.get("/clientes")))
        proveedor = staticmethod(por(g.get("/proveedores")))
        almacen = staticmethod(por(g.get("/almacenes"), "codigo"))
        transportista = staticmethod(por(g.get("/transportistas"), "empresa"))
        cuenta = staticmethod(por(g.get("/cuentas")))

    return Ids
