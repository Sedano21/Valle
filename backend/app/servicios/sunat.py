"""Emisión electrónica. El proveedor se elige con VG_SUNAT_PROVEEDOR: `simulado` (por defecto) o `nubefact`."""

import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

import httpx
from sqlalchemy.orm import Session

from ..config import ajustes
from ..modelos import Comprobante, Guia
from .comunes import config

log = logging.getLogger(__name__)


@dataclass
class Respuesta:
    estado: str  # ACEPTADA, ENVIADA (SUNAT aún no responde), RECHAZADA
    datos: dict = field(default_factory=dict)


class ErrorEnvio(Exception):
    """El proveedor no respondió: el documento queda pendiente y se puede reintentar con el mismo número."""


class Proveedor(Protocol):
    def comprobante(self, db: Session, c: Comprobante) -> Respuesta: ...
    def guia(self, db: Session, g: Guia) -> Respuesta: ...
    def consultar(self, doc: Comprobante | Guia) -> Respuesta | None: ...
    def anular(self, c: Comprobante, motivo: str) -> Respuesta: ...


class Simulado:
    """Acepta todo sin enviar nada. Los PDF salen marcados «sin valor tributario»."""

    def _ok(self) -> Respuesta:
        return Respuesta("ACEPTADA", {"simulado": True, "mensaje": "Aceptada en modo de prueba. No se envió a SUNAT."})

    def comprobante(self, db, c):
        return self._ok()

    def guia(self, db, g):
        return self._ok()

    def consultar(self, doc):
        return self._ok()

    def anular(self, c, motivo):
        return self._ok()


TIPO_NUBEFACT = {"FACTURA": 1, "BOLETA": 2, "NC": 3, "ND": 4}
MOTIVO_NC = {"ANULACION": 1, "ERROR_RUC": 2, "ERROR_DESCRIPCION": 3, "REBATE": 4, "DESCUENTO_ITEM": 5, "DEVOLUCION_TOTAL": 6, "DEVOLUCION": 7}
UNIDADES = {"KG": "KGM"}


class Nubefact:
    FECHA = "%d-%m-%Y"

    def __init__(self, url: str, token: str):
        if not url or not token:
            raise RuntimeError("Faltan VG_NUBEFACT_URL y VG_NUBEFACT_TOKEN")
        self.url, self.token = url, token

    def _enviar(self, cuerpo: dict) -> dict:
        try:
            r = httpx.post(self.url, json=cuerpo, headers={"Authorization": f'Token token="{self.token}"'}, timeout=60)
            datos = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise ErrorEnvio(f"No hubo respuesta del proveedor de facturación ({type(e).__name__})") from e
        if r.status_code >= 500 or r.status_code in (401, 403):
            raise ErrorEnvio(f"El proveedor de facturación respondió {r.status_code}")
        return datos

    @staticmethod
    def _interpretar(d: dict) -> Respuesta:
        limpio = {k: v for k, v in d.items() if not k.endswith("_base64")}
        if d.get("errors"):
            return Respuesta("RECHAZADA", {**limpio, "mensaje": str(d["errors"])})
        if d.get("aceptada_por_sunat"):
            return Respuesta("ACEPTADA", limpio)
        if d.get("sunat_soap_error") or str(d.get("sunat_responsecode") or "0") not in ("0", ""):
            return Respuesta("RECHAZADA", {**limpio, "mensaje": d.get("sunat_description") or d.get("sunat_soap_error")})
        return Respuesta("ENVIADA", limpio)

    def comprobante(self, db, c):
        return self._interpretar(self._enviar(self.json_comprobante(db, c)))

    def json_comprobante(self, db: Session, c: Comprobante) -> dict:
        igv = Decimal(str(config(db, "igv_pct")))
        cli = c.cliente
        cuerpo = {
            "operacion": "generar_comprobante",
            "tipo_de_comprobante": TIPO_NUBEFACT[c.tipo],
            "serie": c.serie,
            "numero": c.numero,
            "sunat_transaction": 1,
            "cliente_tipo_de_documento": 6 if len(cli.documento) == 11 else 1,
            "cliente_numero_de_documento": cli.documento,
            "cliente_denominacion": cli.nombre[:100],
            "cliente_direccion": (cli.direccion or "-")[:100],
            "cliente_email": cli.correo or "",
            "fecha_de_emision": c.fecha.strftime(self.FECHA),
            "fecha_de_vencimiento": c.vence.strftime(self.FECHA) if c.vence else "",
            "moneda": 1,
            "porcentaje_de_igv": float(igv),
            "total_gravada": float(c.gravado) or "",
            "total_exonerada": float(c.exonerado) or "",
            "total_igv": float(c.igv) or "",
            "total": float(c.total),
            "observaciones": f"Lotes: {c.lotes}" if c.lotes else "",
            "orden_compra_servicio": c.oc_cliente or "",
            "enviar_automaticamente_a_la_sunat": True,
            "enviar_automaticamente_al_cliente": bool(cli.correo),
            "items": [
                {
                    "unidad_de_medida": UNIDADES.get(i.unidad, "NIU"),
                    "codigo": i.producto.codigo if i.producto else "",
                    "descripcion": i.descripcion,
                    "cantidad": float(i.cantidad),
                    "valor_unitario": float(i.precio),
                    "precio_unitario": float(i.precio * (1 + igv / 100) if i.afecto_igv else i.precio),
                    "subtotal": float(i.subtotal),
                    "tipo_de_igv": 1 if i.afecto_igv else 8,
                    "igv": float(i.igv),
                    "total": float(i.subtotal + i.igv),
                    "anticipo_regularizacion": False,
                }
                for i in c.items
            ],
        }
        if c.referencia:
            cuerpo |= {
                "documento_que_se_modifica_tipo": TIPO_NUBEFACT[c.referencia.tipo],
                "documento_que_se_modifica_serie": c.referencia.serie,
                "documento_que_se_modifica_numero": c.referencia.numero,
            }
            if c.tipo == "NC":
                cuerpo["tipo_de_nota_de_credito"] = MOTIVO_NC[c.motivo]
            else:
                cuerpo["tipo_de_nota_de_debito"] = 2  # aumento en el valor
        elif c.tipo == "FACTURA" and c.al_credito and c.vence:
            cuerpo["condiciones_de_pago"] = "CRÉDITO"
            cuerpo["venta_al_credito"] = [{"cuota": 1, "fecha_de_pago": c.vence.strftime(self.FECHA), "importe": float(c.total)}]
        return cuerpo

    def guia(self, db, g):
        return self._interpretar(self._enviar(self.json_guia(db, g)))

    def json_guia(self, db: Session, g: Guia) -> dict:
        d, t, emp = g.despacho, g.transporte, config(db, "empresa")
        destinatario = (
            {"documento": emp["ruc"], "nombre": emp["razon_social"], "direccion": emp["direccion"]}
            if g.tipo == "TRASLADO"
            else {"documento": d.cliente.documento, "nombre": d.cliente.nombre, "direccion": d.cliente.direccion or "-"}
        )
        kg = sum(i.cantidad * i.lote.producto.kg_por_unidad for i in d.items)
        cuerpo = {
            "operacion": "generar_guia",
            "tipo_de_comprobante": 7,
            "serie": g.serie,
            "numero": g.numero,
            "cliente_tipo_de_documento": 6 if len(destinatario["documento"]) == 11 else 1,
            "cliente_numero_de_documento": destinatario["documento"],
            "cliente_denominacion": destinatario["nombre"][:100],
            "cliente_direccion": destinatario["direccion"][:100],
            "fecha_de_emision": g.fecha.strftime(self.FECHA),
            "observaciones": f"Despacho {d.codigo}",
            "motivo_de_traslado": "04" if g.tipo == "TRASLADO" else "01",
            "peso_bruto_total": float(kg),
            "peso_bruto_unidad_de_medida": "KGM",
            "numero_de_bultos": max(1, round(sum(i.cantidad for i in d.items if i.lote.producto.unidad != "KG")) or 1),
            "tipo_de_transporte": "02" if t["tipo"] == "PRIVADO" else "01",
            "fecha_de_inicio_de_traslado": g.fecha.strftime(self.FECHA),
            "transportista_placa_numero": (t.get("placa") or "").replace("-", ""),
            "punto_de_partida_ubigeo": g.partida["ubigeo"],
            "punto_de_partida_direccion": g.partida["direccion"],
            "punto_de_llegada_ubigeo": g.llegada["ubigeo"],
            "punto_de_llegada_direccion": g.llegada["direccion"],
            "enviar_automaticamente_al_cliente": False,
            "items": [
                {
                    "unidad_de_medida": UNIDADES.get(i.lote.producto.unidad, "NIU"),
                    "codigo": i.lote.producto.codigo,
                    "descripcion": f"{i.lote.producto.nombre} · Lote {i.lote.codigo}",
                    "cantidad": float(i.cantidad),
                }
                for i in d.items
            ],
        }
        if t["tipo"] == "PRIVADO":
            cuerpo |= {
                "conductor_documento_tipo": 1,
                "conductor_documento_numero": t.get("chofer_documento"),
                "conductor_nombre": t.get("chofer"),
                "conductor_apellidos": t.get("chofer_apellidos"),
                "conductor_numero_licencia": t.get("licencia"),
            }
        else:
            cuerpo |= {
                "fecha_de_entrega_al_transportista": g.fecha.strftime(self.FECHA),
                "transportista_documento_tipo": 6,
                "transportista_documento_numero": t.get("documento"),
                "transportista_denominacion": t.get("empresa"),
            }
        if g.tipo == "TRASLADO":
            cuerpo |= {
                "punto_de_partida_codigo_establecimiento_sunat": "0000",
                "punto_de_llegada_codigo_establecimiento_sunat": "0000",
            }
        return cuerpo

    def consultar(self, doc):
        es_guia = isinstance(doc, Guia)
        d = self._enviar(
            {
                "operacion": "consultar_guia" if es_guia else "consultar_comprobante",
                "tipo_de_comprobante": 7 if es_guia else TIPO_NUBEFACT[doc.tipo],
                "serie": doc.serie,
                "numero": doc.numero,
            }
        )
        return None if d.get("errors") else self._interpretar(d)  # con error: el proveedor nunca recibió ese número

    def anular(self, c, motivo):
        d = self._enviar(
            {"operacion": "generar_anulacion", "tipo_de_comprobante": TIPO_NUBEFACT[c.tipo], "serie": c.serie, "numero": c.numero, "motivo": motivo[:100]}
        )
        if d.get("errors"):
            return Respuesta("RECHAZADA", {"mensaje": str(d["errors"])})
        return Respuesta("ACEPTADA", d)


def proveedor() -> Proveedor:
    a = ajustes()
    if a.sunat_proveedor == "simulado":
        return Simulado()
    if a.sunat_proveedor == "nubefact":
        return Nubefact(a.nubefact_url, a.nubefact_token)
    raise RuntimeError(f"Proveedor de facturación desconocido: {a.sunat_proveedor}")


def enviar(db: Session, doc: Comprobante | Guia, reintento: bool = False) -> None:
    """Guarda primero el documento con su número y luego lo envía: si la red falla, el número no se pierde ni se repite."""
    db.commit()
    p = proveedor()
    try:
        r = p.consultar(doc) if reintento else None
        if r is None:
            r = p.guia(db, doc) if isinstance(doc, Guia) else p.comprobante(db, doc)
    except ErrorEnvio as e:
        log.warning("Envío pendiente %s-%s: %s", doc.serie, doc.numero, e)
        doc.respuesta = {"mensaje": str(e)}
        return
    doc.estado, doc.respuesta = r.estado, r.datos
