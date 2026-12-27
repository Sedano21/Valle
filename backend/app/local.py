"""Versión de prueba en una sola computadora. Se abre con `python iniciar.py` desde la carpeta principal.

No necesita servidor de base de datos: todo queda en la carpeta datos-prueba, que se puede borrar para empezar de cero.
"""

import hashlib
import json
import logging
import os
import shutil
import socket
import sqlite3
import sys
import threading
import time
import webbrowser
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "datos-prueba"
CLAVE = "valle-prueba"


def salir(texto: str) -> None:
    """Código 2: error ya explicado, que una actualización no va a resolver."""
    print(texto, flush=True)
    sys.exit(2)


def crear_esquema(destino=None) -> None:
    from sqlalchemy import text

    from . import modelos  # noqa: F401  registra las tablas
    from .db import Base, engine

    destino = destino or engine
    Base.metadata.create_all(destino)
    with destino.begin() as c:
        for tabla in ("auditoria", "kardex"):
            for accion in ("UPDATE", "DELETE"):
                c.execute(
                    text(
                        f"CREATE TRIGGER {tabla}_sin_{accion.lower()} BEFORE {accion} ON {tabla} "
                        f"BEGIN SELECT RAISE(ABORT, 'La tabla {tabla} no se puede modificar: registra un movimiento nuevo'); END"
                    )
                )


def huella_esquema() -> str:
    from sqlalchemy.dialects import sqlite
    from sqlalchemy.schema import CreateIndex, CreateTable

    from . import modelos  # noqa: F401
    from .db import Base

    partes = []
    for t in Base.metadata.sorted_tables:
        partes += [str(CreateTable(t).compile(dialect=sqlite.dialect())), *sorted(str(CreateIndex(i).compile(dialect=sqlite.dialect())) for i in t.indexes)]
    return hashlib.sha256("".join(partes).encode()).hexdigest()


def _relleno(columna):
    """Valor para una columna obligatoria que las filas anteriores no tienen."""
    d = columna.default
    if d is not None and d.is_scalar:
        valor = d.arg
    elif d is not None and d.is_callable:
        valor = d.arg(None)
    else:
        tipo = columna.type.python_type
        valor = {date: "1970-01-01", datetime: "1970-01-01 00:00:00"}.get(tipo) or tipo()
    if isinstance(valor, dict | list):
        return json.dumps(valor)
    return valor if isinstance(valor, int | float | str) else str(valor)


def migrar(archivo: Path) -> None:
    """Pasa los datos a las tablas de la versión nueva. El archivo anterior queda como valle-anterior.db."""
    from sqlalchemy import create_engine

    from .db import Base

    nuevo = archivo.with_name("valle-nuevo.db")
    nuevo.unlink(missing_ok=True)
    motor = create_engine(f"sqlite:///{nuevo.as_posix()}")
    crear_esquema(motor)
    motor.dispose()
    c = sqlite3.connect(nuevo)
    try:
        c.execute("ATTACH ? AS antes", (str(archivo),))
        with c:
            for t in Base.metadata.sorted_tables:
                viejas = {f[1] for f in c.execute(f'PRAGMA antes.table_info("{t.name}")')}
                if not viejas:
                    continue
                nombres, valores, datos = [], [], []
                for col in t.columns:
                    if col.name in viejas:
                        valor = f'"{col.name}"'
                        if not col.nullable and not col.primary_key:
                            valor = f"COALESCE({valor}, ?)"
                            datos.append(_relleno(col))
                    elif col.nullable or col.server_default is not None:
                        continue
                    else:
                        valor = "?"
                        datos.append(_relleno(col))
                    nombres.append(f'"{col.name}"')
                    valores.append(valor)
                c.execute(f'INSERT INTO main."{t.name}" ({", ".join(nombres)}) SELECT {", ".join(valores)} FROM antes."{t.name}"', datos)
        if rotas := c.execute("PRAGMA main.foreign_key_check").fetchall():
            raise RuntimeError(f"Datos sin su registro principal: {rotas[:3]}")
    finally:
        c.close()
    shutil.copy(archivo, archivo.with_name("valle-anterior.db"))
    os.replace(nuevo, archivo)


def _puerto() -> int:
    for puerto in range(8000, 8020):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", puerto)) != 0:
                return puerto
    salir("No hay un puerto libre entre 8000 y 8019. Cierra otros programas e inténtalo otra vez.")


def _tareas() -> None:
    from .tareas import ciclo

    while True:
        ciclo()
        time.sleep(60)


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    listo = DATOS / "listo"
    if "--reiniciar" in sys.argv or not listo.exists():
        # Sin la marca, la carga anterior quedó a medias.
        try:
            shutil.rmtree(DATOS)
        except FileNotFoundError:
            pass
        except PermissionError:
            salir("El sistema está abierto en otra ventana. Ciérrala e inténtalo otra vez.")
    DATOS.mkdir(exist_ok=True)
    os.environ.update(
        VG_DATABASE_URL=f"sqlite:///{(DATOS / 'valle.db').as_posix()}",
        VG_ARCHIVOS_DIR=str(DATOS / "archivos"),
        VG_FRONTEND_DIR=str(RAIZ / "frontend" / "dist"),
        VG_COOKIE_SEGURA="false",
        VG_SUNAT_PROVEEDOR="simulado",
    )

    import uvicorn

    from .db import Sesion
    from .main import app
    from .permisos import ROLES
    from .seed import USUARIOS, cargar

    if not listo.exists():
        print("Preparando los datos de ejemplo...", flush=True)
        crear_esquema()
        with Sesion() as db:
            cargar(db, CLAVE)
        listo.write_text(huella_esquema())
    elif listo.read_text() != huella_esquema():
        print("Pasando tus datos a la versión nueva...", flush=True)
        migrar(DATOS / "valle.db")
        listo.write_text(huella_esquema())

    puerto = _puerto()
    direccion = f"http://localhost:{puerto}"
    print(f"\n  Valle Grande está abierto en {direccion}\n\n  Clave para todos los usuarios: {CLAVE}")
    for usuario, _, rol in USUARIOS:
        print(f"    {usuario:<16}{ROLES[rol]}")
    print("\n  Lo que registres se guarda. Para cerrar, cierra esta ventana o presiona Ctrl+C.\n", flush=True)
    threading.Thread(target=_tareas, daemon=True).start()
    if "--sin-navegador" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, [direccion]).start()
    uvicorn.run(app, host="127.0.0.1", port=puerto, log_level="warning")


if __name__ == "__main__":
    main()
