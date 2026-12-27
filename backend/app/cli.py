"""Preparación de una instalación nueva: `python -m app.cli iniciar` y `python -m app.cli crear-usuario`."""

import argparse
import getpass
import secrets
import sys

from sqlalchemy import select

from .db import Sesion
from .modelos import Almacen, Usuario
from .permisos import ROLES
from .seguridad import CLAVE_MINIMA, hash_clave

ALMACENES = [
    ("PLANTA_MP", "Planta · materia prima", 8000),
    ("PLANTA_PT", "Planta · producto terminado", 10000),
    ("EXTERNO", "Almacén externo", 20000),
    ("TRANSITO_LIMA", "Tránsito Lima", 3000),
]


def iniciar(db) -> None:
    """Crea los cuatro almacenes que usan las reglas del sistema. Se puede repetir sin efecto."""
    for codigo, nombre, capacidad in ALMACENES:
        if not db.scalar(select(Almacen).where(Almacen.codigo == codigo)):
            db.add(Almacen(codigo=codigo, nombre=nombre, capacidad_kg=capacidad))
    db.commit()


def crear_usuario(db, usuario: str, nombre: str, rol: str, clave: str) -> None:
    if db.scalar(select(Usuario).where(Usuario.usuario == usuario)):
        sys.exit("Ese usuario ya existe")
    db.add(Usuario(usuario=usuario, nombre=nombre, rol=rol, clave_hash=hash_clave(clave), debe_cambiar_clave=True))
    db.commit()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="orden", required=True)
    sub.add_parser("iniciar", help="crea los almacenes base")
    u = sub.add_parser("crear-usuario", help="crea una persona con clave temporal")
    u.add_argument("usuario")
    u.add_argument("nombre")
    u.add_argument("--rol", choices=list(ROLES), default="GERENCIA")
    u.add_argument("--pedir-clave", action="store_true", help="escribe la clave en lugar de generarla")
    a = p.parse_args()
    with Sesion() as db:
        if a.orden == "iniciar":
            iniciar(db)
            print("Almacenes listos")
            return
        clave = getpass.getpass("Clave temporal: ") if a.pedir_clave else secrets.token_urlsafe(9)
        if len(clave) < CLAVE_MINIMA:
            sys.exit(f"La clave necesita al menos {CLAVE_MINIMA} caracteres")
        crear_usuario(db, a.usuario.lower(), a.nombre, a.rol, clave)
        print(f"Usuario {a.usuario.lower()} creado." + ("" if a.pedir_clave else f" Clave temporal: {clave}"))


if __name__ == "__main__":
    main()
