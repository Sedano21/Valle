import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import ajustes
from .db import Db, ahora, hoy
from .modelos import Cobertura, SesionUsuario, Usuario
from .permisos import permisos_de

COOKIE = "vg_sesion"
MAX_INTENTOS = 5
BLOQUEO = timedelta(minutes=15)
CLAVE_MINIMA = 10


def hash_clave(clave: str) -> str:
    sal = secrets.token_bytes(16)
    return f"{sal.hex()}${_scrypt(clave, sal).hex()}"


def _scrypt(clave: str, sal: bytes) -> bytes:
    return hashlib.scrypt(clave.encode(), salt=sal, n=2**14, r=8, p=5)


def clave_correcta(clave: str, guardada: str) -> bool:
    sal, esperado = guardada.split("$")
    return hmac.compare_digest(_scrypt(clave, bytes.fromhex(sal)), bytes.fromhex(esperado))


_HASH_FALSO = hash_clave("usuario-inexistente")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def iniciar_sesion(db: Session, usuario: str, clave: str) -> tuple[str, Usuario]:
    u = db.scalar(select(Usuario).where(Usuario.usuario == usuario.strip().lower()).with_for_update())
    if not u or not u.activo:
        clave_correcta(clave, _HASH_FALSO)  # mismo tiempo de respuesta exista o no el usuario
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    if u.bloqueado_hasta and u.bloqueado_hasta > ahora():
        raise HTTPException(429, "Demasiados intentos. Espera 15 minutos o pide a gerencia que te restablezca la clave")
    if not clave_correcta(clave, u.clave_hash):
        u.intentos += 1
        if u.intentos >= MAX_INTENTOS:
            u.intentos, u.bloqueado_hasta = 0, ahora() + BLOQUEO
        db.commit()
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    u.intentos, u.bloqueado_hasta = 0, None
    token = secrets.token_urlsafe(32)
    db.query(SesionUsuario).filter(SesionUsuario.vence < ahora()).delete()
    db.add(SesionUsuario(token_hash=_hash_token(token), usuario_id=u.id, vence=ahora() + timedelta(hours=ajustes().sesion_horas)))
    return token, u


def cerrar_sesiones(db: Session, usuario_id: int, excepto: str | None = None) -> None:
    q = db.query(SesionUsuario).filter(SesionUsuario.usuario_id == usuario_id)
    if excepto:
        q = q.filter(SesionUsuario.token_hash != _hash_token(excepto))
    q.delete()


@dataclass
class Actor:
    """Usuario de la sesión con los permisos de su rol y los que recibe por cubrir vacaciones."""

    usuario: Usuario
    roles: set[str]
    permisos: set[str]

    @property
    def id(self) -> int:
        return self.usuario.id

    def puede(self, permiso: str) -> bool:
        return permiso in self.permisos

    def exigir(self, permiso: str) -> None:
        if not self.puede(permiso):
            raise HTTPException(403, "Tu perfil no tiene permiso para esta acción")


def actor_de(db: Session, u: Usuario) -> Actor:
    cubiertos = db.scalars(
        select(Usuario.rol)
        .join(Cobertura, Cobertura.titular_id == Usuario.id)
        .where(Cobertura.reemplazo_id == u.id, Cobertura.desde <= hoy(), Cobertura.hasta >= hoy())
    )
    roles = {u.rol, *cubiertos}
    return Actor(u, roles, permisos_de(roles))


def actor_actual(request: Request, db: Db, vg_sesion: Annotated[str | None, Cookie()] = None) -> Actor:
    # Una página ajena no puede enviar esta cabecera sin permiso CORS, que la API no concede.
    if request.method not in ("GET", "HEAD") and request.headers.get("x-requested-with") != "valle":
        raise HTTPException(403, "Solicitud no válida")
    s = db.get(SesionUsuario, _hash_token(vg_sesion)) if vg_sesion else None
    if not s or s.vence < ahora():
        raise HTTPException(401, "Inicia sesión para continuar")
    u = db.get(Usuario, s.usuario_id)
    if not u.activo:
        raise HTTPException(401, "Tu usuario está desactivado")
    if u.debe_cambiar_clave and not request.url.path.startswith("/api/yo"):
        raise HTTPException(403, "Cambia tu contraseña temporal para continuar")
    return actor_de(db, u)


Sesionado = Annotated[Actor, Depends(actor_actual)]


def con(permiso: str):
    """Dependencia que exige un permiso: `yo: Actor = con("pedidos.crear")`."""

    def verificar(actor: Sesionado) -> Actor:
        actor.exigir(permiso)
        return actor

    return Depends(verificar)
