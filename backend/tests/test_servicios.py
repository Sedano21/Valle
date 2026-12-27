from datetime import date, timedelta

import httpx
import pytest

from app import tareas
from app.config import ajustes
from app.db import ahora
from app.modelos import Cliente, Comprobante, Fumigacion, Mensaje, Notificacion, Usuario
from app.servicios import sunat
from app.servicios.facturacion import vencimiento


@pytest.mark.parametrize("desde,plazo,ventanas,esperado", [
    (date(2026, 11, 3), 30, [9, 25], date(2026, 12, 9)),
    (date(2026, 11, 12), 30, [9, 25], date(2026, 12, 25)),
    (date(2026, 11, 27), 30, [9, 25], date(2027, 1, 9)),
    (date(2027, 1, 30), 0, [31], date(2027, 1, 31)),
    (date(2027, 2, 2), 0, [30], date(2027, 2, 28)),
    (date(2026, 12, 1), 15, [], date(2026, 12, 16)),
])  # fmt: skip
def test_vencimiento_en_ventanas(desde, plazo, ventanas, esperado):
    assert vencimiento(Cliente(plazo_dias=plazo, dias_pago=ventanas), desde) == esperado


@pytest.fixture
def nubefact(monkeypatch):
    monkeypatch.setattr(ajustes(), "sunat_proveedor", "nubefact")
    monkeypatch.setattr(ajustes(), "nubefact_url", "https://sunat.invalid/api")
    monkeypatch.setattr(ajustes(), "nubefact_token", "token")


def _pendiente(db):
    c = db.query(Comprobante).filter_by(tipo="FACTURA").first()
    c.estado, c.respuesta = "PENDIENTE", None
    return c


def test_si_la_red_falla_el_numero_se_conserva(db, nubefact, monkeypatch):
    def caida(*a, **k):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(httpx, "post", caida)
    c = _pendiente(db)
    numero = c.numero
    sunat.enviar(db, c)
    assert (c.estado, c.numero) == ("PENDIENTE", numero) and c.respuesta["mensaje"]


def test_reintento_consulta_antes_de_reenviar(db, nubefact, monkeypatch):
    pedidos = []

    def responder(url, **k):
        pedidos.append(k["json"]["operacion"])
        return httpx.Response(200, json={"aceptada_por_sunat": True, "enlace_del_pdf": "x"}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", responder)
    c = _pendiente(db)
    sunat.enviar(db, c, reintento=True)
    assert c.estado == "ACEPTADA" and pedidos == ["consultar_comprobante"]


def test_bandeja_de_salida(db, monkeypatch):
    monkeypatch.setattr(ajustes(), "whatsapp_url", "https://whatsapp.invalid/messages")
    vistos = []

    def responder(url, **k):
        vistos.append(k["json"]["to"])
        return httpx.Response(200 if len(vistos) == 1 else 500, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", responder)
    db.add_all(
        [Mensaje(canal="WHATSAPP", destino="900000001", asunto="a", cuerpo="b"), Mensaje(canal="WHATSAPP", destino="51900000002", asunto="a", cuerpo="b")]
    )
    db.commit()
    assert tareas.enviar_mensajes(db) == 1
    assert vistos == ["51900000001", "51900000002"]
    assert sorted(m.estado for m in db.query(Mensaje)) == ["ENVIADO", "ERROR"]


def test_aviso_de_fumigacion_una_sola_vez(db):
    f = db.query(Fumigacion).filter(Fumigacion.fin_ventilacion <= ahora()).first()
    f.avisado = False
    db.commit()
    tareas.avisar_fumigaciones(db)
    n = db.query(Notificacion).filter(Notificacion.titulo.contains(f.lote.codigo)).count()
    tareas.avisar_fumigaciones(db)
    assert n and db.query(Notificacion).filter(Notificacion.titulo.contains(f.lote.codigo)).count() == n


def test_resumen_diario_una_vez(db, monkeypatch):
    u = db.query(Usuario).filter_by(usuario="gerencia").one()
    u.canal_avisos, u.correo = "CORREO", "gerencia@ejemplo.pe"
    db.commit()
    manana = (ahora() + timedelta(days=1)).replace(hour=9)
    monkeypatch.setattr(tareas, "ahora", lambda: manana)
    monkeypatch.setattr(tareas, "hoy", manana.date)
    tareas.resumen_diario(db)
    tareas.resumen_diario(db)
    assert db.query(Mensaje).filter_by(canal="CORREO", destino="gerencia@ejemplo.pe").count() == 1
