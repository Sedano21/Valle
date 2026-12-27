"""Proceso aparte: envía la bandeja de salida, avisa fumigaciones cumplidas y manda el resumen de las 8:30."""

import logging
import smtplib
import time
from datetime import time as Hora
from datetime import timedelta
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import ajustes
from .db import Sesion, ahora, hoy
from .modelos import Configuracion, Fumigacion, Mensaje, Usuario
from .seguridad import actor_de
from .servicios.alertas import alertas_de
from .servicios.comunes import avisar

log = logging.getLogger("tareas")
MAX_INTENTOS = 5


def _correo(m: Mensaje) -> None:
    a = ajustes()
    e = EmailMessage()
    e["Subject"], e["From"], e["To"] = m.asunto, a.smtp_remitente or a.smtp_usuario, m.destino
    e.set_content(m.cuerpo)
    with smtplib.SMTP(a.smtp_host, a.smtp_puerto, timeout=30) as s:
        s.starttls()
        if a.smtp_usuario:
            s.login(a.smtp_usuario, a.smtp_clave)
        s.send_message(e)


def _whatsapp(m: Mensaje) -> None:
    """API de WhatsApp Business. VG_WHATSAPP_URL es https://graph.facebook.com/<versión>/<id del número>/messages."""
    a = ajustes()
    numero = m.destino if len(m.destino) > 9 else f"51{m.destino}"
    r = httpx.post(
        a.whatsapp_url,
        headers={"Authorization": f"Bearer {a.whatsapp_token}"},
        timeout=30,
        json={
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": numero,
            "type": "text",
            "text": {"preview_url": False, "body": m.cuerpo[:4096]},
        },
    )
    r.raise_for_status()


def enviar_mensajes(db: Session) -> int:
    a = ajustes()
    canales = {}
    if a.smtp_host:
        canales["CORREO"] = _correo
    if a.whatsapp_url:
        canales["WHATSAPP"] = _whatsapp
    enviados = 0
    q = select(Mensaje).where(Mensaje.estado != "ENVIADO", Mensaje.intentos < MAX_INTENTOS, Mensaje.canal.in_(canales)).order_by(Mensaje.id).limit(50)
    for m in list(db.scalars(q)):
        m.intentos += 1
        try:
            canales[m.canal](m)
            m.estado, m.error = "ENVIADO", None
            enviados += 1
        except (httpx.HTTPError, smtplib.SMTPException, OSError) as e:
            m.estado, m.error = "ERROR", f"{type(e).__name__}: {e}"[:500]
        db.commit()
    return enviados


def avisar_fumigaciones(db: Session) -> None:
    q = select(Fumigacion).where(Fumigacion.destape.is_(None), ~Fumigacion.avisado, Fumigacion.fin_ventilacion <= ahora()).with_for_update(skip_locked=True)
    for f in list(db.scalars(q)):
        avisar(
            db,
            ["PRODUCCION", "SUPERVISION"],
            f"Lote {f.lote.codigo} listo para destapar",
            f"{f.lote.producto.nombre}: cumplió {f.dias} días de exposición y la ventilación.",
            "calidad",
            "ok",
        )
        f.avisado = True
    db.commit()


def resumen_diario(db: Session) -> None:
    """Una vez al día desde las 8:30: manda por correo o WhatsApp las alertas de quien eligió ese canal."""
    marca = db.get(Configuracion, "ultimo_resumen", with_for_update=True)
    if ahora().time() < Hora(8, 30) or (marca and marca.valor == hoy().isoformat()):
        db.rollback()
        return
    for u in db.scalars(select(Usuario).where(Usuario.activo, Usuario.canal_avisos != "PANTALLA")):
        destino = u.correo if u.canal_avisos == "CORREO" else u.telefono
        alertas = [a for a in alertas_de(db, actor_de(db, u)) if a["nivel"] in ("critico", "aviso")]
        if destino and alertas:
            lineas = [f"• {a['titulo']}: {a['detalle']}" for a in alertas[:12]]
            db.add(
                Mensaje(
                    canal=u.canal_avisos,
                    destino=destino,
                    asunto=f"Tu día en Valle Grande · {hoy():%d/%m}",
                    cuerpo="\n".join([f"Buenos días, {u.nombre}.", *lineas]),
                )
            )
    db.merge(Configuracion(clave="ultimo_resumen", valor=hoy().isoformat()))
    db.commit()


def limpiar(db: Session) -> None:
    db.query(Mensaje).filter(Mensaje.estado == "ENVIADO", Mensaje.momento < ahora() - timedelta(days=90)).delete()
    db.commit()


def ciclo() -> None:
    for tarea in (avisar_fumigaciones, resumen_diario, enviar_mensajes, limpiar):
        try:
            with Sesion() as db:
                tarea(db)
        except Exception:
            log.exception("Falló %s", tarea.__name__)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log.info("Tareas en marcha")
    while True:
        ciclo()
        time.sleep(60)
