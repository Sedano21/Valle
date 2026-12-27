"""Versión de prueba en una sola computadora. Se abre con `python iniciar.py` desde la carpeta principal.

No necesita servidor de base de datos: todo queda en la carpeta datos-prueba, que se puede borrar para empezar de cero.
"""

import logging
import os
import shutil
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DATOS = RAIZ / "datos-prueba"
CLAVE = "valle-prueba"


def crear_esquema() -> None:
    from sqlalchemy import text

    from . import modelos  # noqa: F401  registra las tablas
    from .db import Base, engine

    Base.metadata.create_all(engine)
    with engine.begin() as c:
        for tabla in ("auditoria", "kardex"):
            for accion in ("UPDATE", "DELETE"):
                c.execute(
                    text(
                        f"CREATE TRIGGER {tabla}_sin_{accion.lower()} BEFORE {accion} ON {tabla} "
                        f"BEGIN SELECT RAISE(ABORT, 'La tabla {tabla} no se puede modificar: registra un movimiento nuevo'); END"
                    )
                )


def _puerto() -> int:
    for puerto in range(8000, 8020):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", puerto)) != 0:
                return puerto
    sys.exit("No hay un puerto libre entre 8000 y 8019. Cierra otros programas e inténtalo otra vez.")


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
            sys.exit("El sistema está abierto en otra ventana. Ciérrala e inténtalo otra vez.")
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
        listo.touch()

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
