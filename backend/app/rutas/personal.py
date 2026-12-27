"""Empleados, huellero, 48 horas de jefaturas, permisos, pre-planilla, boletas y contratación."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ..db import LIMA, Db, dinero, fila, hoy, num
from ..modelos import AprobacionHoras, Archivo, Contratacion, Empleado, Marcacion, Permiso
from ..seguridad import Actor, con
from ..servicios.comunes import (
    XLSX,
    auditar,
    avisar,
    bloquear,
    buscar,
    codigo,
    config,
    descarga,
    guardar_archivo,
    leer_subida,
    regla,
)
from ..servicios.excel import leer_tabla, libro, texto
from ..servicios.pdf import documento, fecha, soles

r = APIRouter(tags=["personal"])
MARCACIONES = {"PLANTA": 5, "SUPERVISION": 4, "JEFATURA": 2}
JORNADA, SEMANA = Decimal(8), Decimal(48)
REFRIGERIO = timedelta(hours=1)  # se descuenta cuando la permanencia supera 6 horas
ESSALUD = Decimal("0.09")


class EmpleadoDatos(BaseModel):
    documento: Annotated[str, StringConstraints(pattern=r"^\d{8,12}$")]
    nombre: str = Field(min_length=3, max_length=120)
    area: Literal["PLANTA", "SUPERVISION", "JEFATURA"]
    puesto: str = Field(min_length=2, max_length=80)
    sueldo: Decimal = Field(gt=0)
    ingreso: date
    pension: Literal["ONP", "AFP"] = "ONP"
    pension_pct: Decimal = Field(Decimal(13), ge=0, le=30)
    telefono: Annotated[str, StringConstraints(pattern=r"^\d{9,15}$")] | None = None
    activo: bool = True


def _ver(e: Empleado, yo: Actor) -> dict:
    return fila(e, *([] if yo.puede("personal.planilla") else ["sueldo", "pension", "pension_pct"]))


def _permiso_area(yo: Actor, area: str) -> bool:
    return yo.puede("personal.jefaturas" if area == "JEFATURA" else "personal.planta")


@r.get("/empleados")
def empleados(db: Db, yo: Actor = con("personal.ver")):
    return [_ver(e, yo) for e in db.scalars(select(Empleado).order_by(Empleado.activo.desc(), Empleado.nombre))]


@r.post("/empleados")
def crear_empleado(d: EmpleadoDatos, db: Db, yo: Actor = con("personal.planilla")):
    regla(not db.scalar(select(Empleado).where(Empleado.documento == d.documento)), "Ya existe una persona con ese documento")
    e = Empleado(**d.model_dump(), marcaciones_dia=MARCACIONES[d.area])
    db.add(e)
    db.flush()
    auditar(db, yo.id, "Registró a", "empleado", e.nombre[:60])
    return _ver(e, yo)


@r.put("/empleados/{id_}")
def editar_empleado(id_: int, d: EmpleadoDatos, db: Db, yo: Actor = con("personal.planilla")):
    e = bloquear(db, Empleado, id_, "La persona")
    otro = db.scalar(select(Empleado).where(Empleado.documento == d.documento))
    regla(not otro or otro.id == id_, "Ya existe una persona con ese documento")
    cambios = {k: str(v) for k, v in d.model_dump().items() if getattr(e, k) != v}
    for k, v in d.model_dump().items():
        setattr(e, k, v)
    e.marcaciones_dia = MARCACIONES[d.area]
    auditar(db, yo.id, "Editó a", "empleado", e.nombre[:60], **cambios)
    return _ver(e, yo)


# ---------- huellero ----------
def _momento(f: dict) -> datetime | None:
    def leer(v, formatos):
        if isinstance(v, datetime):
            return v
        for x in formatos:
            try:
                return datetime.strptime(texto(v), x)
            except ValueError:
                continue
        return None

    dias = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d")
    horas = ("%H:%M:%S", "%H:%M")
    completo = next((f[k] for k in f if "fecha" in k and "hora" in k or k in ("datetime", "time", "marcacion", "marcación")), None)
    if completo:
        return leer(completo, [f"{d} {h}" for d in dias for h in horas])
    dia, hora = next((f[k] for k in f if "fecha" in k), None), next((f[k] for k in f if "hora" in k), None)
    if dia is None or hora is None:
        return None
    d = leer(dia, dias)
    h = leer(hora, horas) if not hasattr(hora, "hour") else hora
    return datetime(d.year, d.month, d.day, h.hour, h.minute, h.second) if d and h else None


@r.post("/huellero")
def importar_huellero(archivo: UploadFile, db: Db, yo: Actor = con("personal.importar")):
    """Acepta CSV o Excel con DNI y fecha/hora. Guarda siempre el original y no duplica marcaciones."""
    datos = leer_subida(archivo, {".csv", ".txt", ".xlsx"})
    filas = leer_tabla(datos, archivo.filename)
    clave = next((k for k in (filas[0] if filas else {}) if k in ("dni", "documento", "id", "codigo", "código", "nro documento", "user id")), None)
    if not clave:
        raise HTTPException(422, "El archivo necesita una columna DNI y otra de fecha y hora")
    a = guardar_archivo(db, datos, archivo.filename, "huellero", hoy().year * 100 + hoy().month, "ORIGINAL", yo.id)
    personas = {e.documento: e.id for e in db.scalars(select(Empleado))}
    nuevas, repetidas, desconocidos, errores = 0, 0, set(), []
    for n, f in enumerate(filas, 2):
        doc = texto(f.get(clave)).zfill(8)
        m = _momento(f)
        if not m:
            errores.append({"fila": n, "error": "fecha u hora no reconocida"})
        elif doc not in personas:
            desconocidos.add(doc)
        else:
            q = insert(Marcacion).values(empleado_id=personas[doc], momento=m.replace(tzinfo=LIMA), archivo_id=a.id).on_conflict_do_nothing()
            if db.execute(q.returning(Marcacion.id)).first():
                nuevas += 1
            else:
                repetidas += 1
    auditar(db, yo.id, "Importó el huellero", "asistencia", archivo.filename[:60], nuevas=nuevas, repetidas=repetidas)
    return {"creados": nuevas, "repetidos": repetidas, "errores": errores, "desconocidos": sorted(desconocidos)}


def jornadas(db, desde: date, hasta: date) -> dict[tuple[int, date], dict]:
    q = (
        select(Marcacion)
        .where(
            Marcacion.momento >= datetime.combine(desde, datetime.min.time(), LIMA),
            Marcacion.momento < datetime.combine(hasta + timedelta(days=1), datetime.min.time(), LIMA),
        )
        .order_by(Marcacion.momento)
    )
    dias: dict[tuple[int, date], list[datetime]] = {}
    for m in db.scalars(q):
        t = m.momento.astimezone(LIMA)
        dias.setdefault((m.empleado_id, t.date()), []).append(t)
    salida = {}
    for k, marcas in dias.items():
        tramo = marcas[-1] - marcas[0]
        if tramo > timedelta(hours=6):
            tramo -= REFRIGERIO
        horas = Decimal(int(tramo.total_seconds() // 60)) / 60
        salida[k] = {
            "entrada": f"{marcas[0]:%H:%M}",
            "salida": f"{marcas[-1]:%H:%M}" if len(marcas) > 1 else None,
            "marcaciones": len(marcas),
            "horas": horas,
            "extras": max(Decimal(0), horas - JORNADA),
        }
    return salida


@r.get("/asistencia")
def asistencia(db: Db, dia: date | None = None, yo: Actor = con("personal.ver")):
    dia = dia or hoy()
    j = jornadas(db, dia, dia)
    aprobadas = {a.empleado_id: a for a in db.scalars(select(AprobacionHoras).where(AprobacionHoras.fecha == dia))}
    permisos = {p.empleado_id: p.motivo for p in db.scalars(select(Permiso).where(Permiso.estado == "APROBADO", Permiso.desde <= dia, Permiso.hasta >= dia))}
    filas = []
    for e in db.scalars(select(Empleado).where(Empleado.activo, Empleado.ingreso <= dia).order_by(Empleado.area, Empleado.nombre)):
        x = j.get((e.id, dia))
        a = aprobadas.get(e.id) if e.area != "JEFATURA" else None
        filas.append(
            {
                "empleado_id": e.id,
                "nombre": e.nombre,
                "area": e.area,
                "esperadas": e.marcaciones_dia,
                "permiso": permisos.get(e.id),
                "entrada": x["entrada"] if x else None,
                "salida": x["salida"] if x else None,
                "marcaciones": x["marcaciones"] if x else 0,
                "horas": round(float(x["horas"]), 2) if x else 0,
                "extras": round(float(x["extras"]), 2) if x and e.area != "JEFATURA" else 0,
                "extras_aprobadas": float(a.horas) if a else None,
                "puede_aprobar": _permiso_area(yo, e.area),
            }
        )
    ultimo = db.scalar(select(Archivo).where(Archivo.entidad == "huellero").order_by(Archivo.id.desc()).limit(1))
    return {"dia": dia.isoformat(), "filas": filas, "ultimo_archivo": fila(ultimo, "ruta") if ultimo else None}


@r.get("/jefaturas")
def jefaturas(db: Db, semana: date | None = None, yo: Actor = con("personal.ver")):
    """Horas de la semana (lunes a domingo) contra las 48 legales."""
    ref = semana or hoy()
    lunes = ref - timedelta(days=ref.weekday())
    j = jornadas(db, lunes, lunes + timedelta(days=6))
    aprobadas = {a.empleado_id: a for a in db.scalars(select(AprobacionHoras).where(AprobacionHoras.fecha == lunes))}
    salida = []
    for e in db.scalars(select(Empleado).where(Empleado.activo, Empleado.area == "JEFATURA").order_by(Empleado.nombre)):
        horas = sum((x["horas"] for (eid, _), x in j.items() if eid == e.id), Decimal(0))
        a = aprobadas.get(e.id)
        salida.append(
            {
                "empleado_id": e.id,
                "nombre": e.nombre,
                "horas": round(float(horas), 1),
                "exceso": round(float(max(Decimal(0), horas - SEMANA)), 1),
                "aprobado": {"horas": float(a.horas), "bono": float(a.bono)} if a else None,
            }
        )
    return {"lunes": lunes.isoformat(), "personas": salida}


class HorasAprobadas(BaseModel):
    empleado_id: int
    fecha: date
    horas: Decimal = Field(ge=0, le=60)
    bono: Decimal = Field(Decimal(0), ge=0)


@r.post("/horas")
def aprobar_horas(d: HorasAprobadas, db: Db, yo: Actor = con("personal.ver")):
    e = buscar(db, Empleado, d.empleado_id, "La persona")
    if not _permiso_area(yo, e.area):
        raise HTTPException(403, "Gerencia aprueba jefaturas y Producción aprueba planta")
    dia, hasta = d.fecha, d.fecha
    if e.area == "JEFATURA":
        dia = d.fecha - timedelta(days=d.fecha.weekday())
        hasta = dia + timedelta(days=6)
    j = [x for (eid, _), x in jornadas(db, dia, hasta).items() if eid == e.id]
    real = max(Decimal(0), sum((x["horas"] for x in j), Decimal(0)) - SEMANA) if e.area == "JEFATURA" else sum((x["extras"] for x in j), Decimal(0))
    regla(d.horas <= real + Decimal("0.01"), f"El huellero solo registra {real:.2f} horas extra")
    a = db.scalar(select(AprobacionHoras).where(AprobacionHoras.empleado_id == e.id, AprobacionHoras.fecha == dia)) or AprobacionHoras(
        empleado_id=e.id, fecha=dia
    )
    a.horas, a.bono, a.usuario_id = d.horas, d.bono, yo.id
    db.add(a)
    db.flush()
    auditar(db, yo.id, "Aprobó horas de", "empleado", e.nombre[:60], fecha=str(dia), horas=str(d.horas), bono=str(d.bono))
    return fila(a)


# ---------- permisos ----------
class PermisoNuevo(BaseModel):
    empleado_id: int
    motivo: str = Field(min_length=3, max_length=160)
    desde: date
    hasta: date
    con_goce: bool = True


@r.get("/permisos")
def permisos(db: Db, yo: Actor = con("personal.ver")):
    q = select(Permiso).order_by(Permiso.estado != "PENDIENTE", Permiso.desde.desc()).limit(100)
    return [
        fila(
            p,
            empleado=p.empleado.nombre,
            area=p.empleado.area,
            aprueba="Gerencia" if p.empleado.area == "JEFATURA" else "Producción",
            decidido_por=p.decidido_por.nombre if p.decidido_por else None,
            puede_decidir=_permiso_area(yo, p.empleado.area),
        )
        for p in db.scalars(q)
    ]


@r.post("/permisos")
def crear_permiso(d: PermisoNuevo, db: Db, yo: Actor = con("personal.ver")):
    regla(d.hasta >= d.desde, "La fecha final es anterior a la inicial")
    e = buscar(db, Empleado, d.empleado_id, "La persona")
    p = Permiso(**d.model_dump())
    db.add(p)
    db.flush()
    avisar(
        db,
        "GERENCIA" if e.area == "JEFATURA" else "PRODUCCION",
        f"Permiso por aprobar: {e.nombre}",
        f"{d.motivo} · {d.desde:%d/%m} al {d.hasta:%d/%m}",
        "personal",
        "aviso",
        excepto=yo.id,
    )
    auditar(db, yo.id, "Registró un permiso de", "empleado", e.nombre[:60], motivo=d.motivo)
    return fila(p)


class DecisionPermiso(BaseModel):
    aprobar: bool


@r.post("/permisos/{id_}/decidir")
def decidir_permiso(id_: int, d: DecisionPermiso, db: Db, yo: Actor = con("personal.ver")):
    p = bloquear(db, Permiso, id_, "El permiso")
    if not _permiso_area(yo, p.empleado.area):
        raise HTTPException(403, "Gerencia aprueba jefaturas y Producción aprueba planta")
    regla(p.estado == "PENDIENTE", "El permiso ya fue decidido")
    if d.aprobar and p.empleado.area == "JEFATURA":
        cruce = db.scalar(
            select(Permiso)
            .join(Empleado)
            .where(
                Empleado.area == "JEFATURA",
                Permiso.empleado_id != p.empleado_id,
                Permiso.estado == "APROBADO",
                Permiso.desde <= p.hasta,
                Permiso.hasta >= p.desde,
            )
            .limit(1)
        )
        regla(not cruce, "Otra jefatura ya tiene permiso en esas fechas: nunca salen juntas")
    p.estado, p.decidido_por_id = "APROBADO" if d.aprobar else "RECHAZADO", yo.id
    avisar(db, "ADMINISTRACION", f"Permiso {p.estado.lower()}: {p.empleado.nombre}", p.motivo, "personal", excepto=yo.id)
    auditar(db, yo.id, "Aprobó el permiso de" if d.aprobar else "Rechazó el permiso de", "empleado", p.empleado.nombre[:60])
    return fila(p)


# ---------- pre-planilla ----------
def calcular_planilla(db, ini: date) -> dict:
    """Sueldo proporcional al ingreso, extras aprobadas (25 % las dos primeras horas del día y 35 % el resto), bonos y descuentos."""
    fin = date(ini.year, ini.month, monthrange(ini.year, ini.month)[1])
    aprob, sin_goce = {}, {}
    for a in db.scalars(select(AprobacionHoras).where(AprobacionHoras.fecha.between(ini, fin))):
        aprob.setdefault(a.empleado_id, []).append(a)
    for p in db.scalars(select(Permiso).where(Permiso.estado == "APROBADO", ~Permiso.con_goce, Permiso.desde <= fin, Permiso.hasta >= ini)):
        sin_goce[p.empleado_id] = sin_goce.get(p.empleado_id, 0) + (min(p.hasta, fin) - max(p.desde, ini)).days + 1
    filas = []
    for e in db.scalars(select(Empleado).where(Empleado.activo, Empleado.ingreso <= fin).order_by(Empleado.area, Empleado.nombre)):
        dias = 30 if e.ingreso <= ini else max(1, 30 - (e.ingreso - ini).days)
        basico, hora = dinero(e.sueldo * dias / 30), e.sueldo / 240
        extras, bono, horas = Decimal(0), Decimal(0), Decimal(0)
        for a in aprob.get(e.id, []):
            bono += a.bono
            horas += a.horas
            if e.area != "JEFATURA":  # las jefaturas se compensan con el bono que aprueba Gerencia
                extras += hora * (min(a.horas, Decimal(2)) * Decimal("1.25") + max(Decimal(0), a.horas - 2) * Decimal("1.35"))
        falta = min(basico, dinero(e.sueldo / 30 * sin_goce.get(e.id, 0)))
        bruto = basico + dinero(extras) + bono - falta
        aporte = dinero(bruto * e.pension_pct / 100)
        filas.append(
            {
                "empleado_id": e.id,
                "documento": e.documento,
                "nombre": e.nombre,
                "area": e.area,
                "puesto": e.puesto,
                "ingreso": e.ingreso.isoformat(),
                "nuevo": e.ingreso >= ini,
                "telefono": e.telefono,
                "dias": dias,
                "basico": float(basico),
                "horas_extra": float(horas),
                "extras": float(dinero(extras)),
                "bono": float(bono),
                "faltas": float(falta),
                "bruto": float(bruto),
                "pension": e.pension,
                "aporte": float(aporte),
                "neto": float(bruto - aporte),
                "essalud": float(dinero(bruto * ESSALUD)),
            }
        )
    totales = {k: round(sum(f[k] for f in filas), 2) for k in ("basico", "extras", "bono", "faltas", "bruto", "aporte", "neto", "essalud")}
    return {"periodo": f"{ini:%Y-%m}", "filas": filas, "totales": totales}


def hoja_planilla(filas: list[dict]) -> tuple[list[str], list[list]]:
    campos = [
        ("DNI", "documento"),
        ("Nombre", "nombre"),
        ("Área", "area"),
        ("Ingreso", "ingreso"),
        ("Días", "dias"),
        ("Básico", "basico"),
        ("Horas extra", "horas_extra"),
        ("Importe extras", "extras"),
        ("Bono", "bono"),
        ("Faltas", "faltas"),
        ("Bruto", "bruto"),
        ("Pensión", "pension"),
        ("Aporte", "aporte"),
        ("Neto", "neto"),
        ("EsSalud", "essalud"),
    ]
    return [c for c, _ in campos], [[f[k] for _, k in campos] for f in filas]


def _periodo(p: str) -> date:
    try:
        return datetime.strptime(p, "%Y-%m").date()
    except ValueError as e:
        raise HTTPException(422, "El periodo debe tener la forma 2026-12") from e


@r.get("/planilla/{periodo}")
def planilla(periodo: str, db: Db, yo: Actor = con("personal.planilla")):
    return calcular_planilla(db, _periodo(periodo))


@r.get("/planilla/{periodo}/excel")
def planilla_excel(periodo: str, db: Db, yo: Actor = con("personal.planilla")):
    return descarga(libro([("Planilla", *hoja_planilla(calcular_planilla(db, _periodo(periodo))["filas"]))]), f"planilla-{periodo}.xlsx", XLSX)


@r.get("/planilla/{periodo}/boleta/{empleado_id}")
def boleta(periodo: str, empleado_id: int, db: Db, yo: Actor = con("personal.planilla")):
    f = next((x for x in calcular_planilla(db, _periodo(periodo))["filas"] if x["empleado_id"] == empleado_id), None)
    if not f:
        raise HTTPException(404, "Esa persona no está en la planilla del mes")
    conceptos = [
        ["Sueldo básico", soles(f["basico"]), ""],
        [f"Horas extra ({num(f['horas_extra'])} h)", soles(f["extras"]), ""],
        ["Bono", soles(f["bono"]), ""],
        ["Faltas y permisos sin goce", "", soles(f["faltas"])],
        [f"Aporte {f['pension']}", "", soles(f["aporte"])],
    ]
    pdf = documento(
        config(db, "empresa"),
        "Boleta de pago",
        periodo,
        [
            ("Trabajador", f["nombre"]),
            ("DNI", f["documento"]),
            ("Puesto", f["puesto"]),
            ("Ingreso", fecha(date.fromisoformat(f["ingreso"]))),
            ("Días", str(f["dias"])),
            ("EsSalud (empleador)", soles(f["essalud"])),
        ],
        [(["Concepto", "Ingresos", "Descuentos"], conceptos)],
        [("Neto a pagar", soles(f["neto"]))],
        marca="PRE-PLANILLA",
    )
    return descarga(pdf, f"boleta-{f['documento']}-{periodo}.pdf")


# ---------- contratación ----------
PASOS = {
    "contrato": "Contrato firmado",
    "documentos": "Copia de DNI y ficha de datos",
    "ruc": "RUC o suspensión, si corresponde",
    "tregistro": "Alta en SUNAT (T-Registro)",
    "pension": "Alta en AFP u ONP",
}


class ContratacionNueva(BaseModel):
    puesto: str = Field(min_length=3, max_length=80)
    area: Literal["PLANTA", "SUPERVISION", "JEFATURA"]
    fecha_ingreso: date


class DecisionContratacion(BaseModel):
    aprobar: bool
    sueldo: Decimal | None = Field(None, gt=0)
    fecha_ingreso: date | None = None


class AvanceContratacion(BaseModel):
    checklist: dict[str, bool]
    documento: Annotated[str, StringConstraints(pattern=r"^\d{8,12}$")] | None = None
    nombre: str | None = Field(None, min_length=3, max_length=120)


@r.get("/contrataciones")
def contrataciones(db: Db, yo: Actor = con("personal.ver")):
    ocultos = [] if yo.puede("personal.planilla") else ["sueldo"]
    return {"pasos": PASOS, "solicitudes": [fila(c, *ocultos) for c in db.scalars(select(Contratacion).order_by(Contratacion.id.desc()).limit(50))]}


@r.post("/contrataciones")
def solicitar_personal(d: ContratacionNueva, db: Db, yo: Actor = con("contratacion.solicitar")):
    c = Contratacion(codigo=codigo(db, "CT"), checklist={}, **d.model_dump())
    db.add(c)
    db.flush()
    avisar(db, "GERENCIA", f"Solicitud de personal {c.codigo}", f"{c.puesto} · ingreso {c.fecha_ingreso:%d/%m}", "personal", "aviso", excepto=yo.id)
    auditar(db, yo.id, "Solicitó personal", "contratacion", c.codigo, puesto=c.puesto)
    return fila(c)


@r.post("/contrataciones/{id_}/decidir")
def decidir_contratacion(id_: int, d: DecisionContratacion, db: Db, yo: Actor = con("contratacion.aprobar")):
    c = bloquear(db, Contratacion, id_, "La solicitud")
    regla(c.estado == "SOLICITADA", "La solicitud ya fue decidida")
    regla(not d.aprobar or d.sueldo, "Define el sueldo para aprobar")
    c.estado, c.sueldo, c.fecha_ingreso = "APROBADA" if d.aprobar else "RECHAZADA", d.sueldo, d.fecha_ingreso or c.fecha_ingreso
    avisar(db, ["ADMINISTRACION", "PRODUCCION"], f"{c.codigo} {c.estado.lower()}", c.puesto, "personal", "ok" if d.aprobar else "aviso", excepto=yo.id)
    auditar(db, yo.id, "Aprobó la contratación" if d.aprobar else "Rechazó la contratación", "contratacion", c.codigo)
    return fila(c)


@r.post("/contrataciones/{id_}/avanzar")
def avanzar_contratacion(id_: int, d: AvanceContratacion, db: Db, yo: Actor = con("contratacion.gestionar")):
    """Al completar la lista, la persona entra a la planilla con su fecha de ingreso."""
    c = bloquear(db, Contratacion, id_, "La solicitud")
    regla(c.estado == "APROBADA", "La solicitud no está en trámite")
    c.checklist = {k: bool(d.checklist.get(k, c.checklist.get(k))) for k in PASOS}
    c.documento, c.nombre = d.documento or c.documento, d.nombre or c.nombre
    if all(c.checklist.values()):
        regla(c.documento and c.nombre, "Completa el nombre y el documento de la persona")
        regla(not db.scalar(select(Empleado).where(Empleado.documento == c.documento)), "Ya existe una persona con ese documento")
        e = Empleado(
            documento=c.documento, nombre=c.nombre, area=c.area, puesto=c.puesto, sueldo=c.sueldo, ingreso=c.fecha_ingreso, marcaciones_dia=MARCACIONES[c.area]
        )
        db.add(e)
        db.flush()
        c.estado, c.empleado_id = "COMPLETADA", e.id
        avisar(db, ["PRODUCCION", "GERENCIA"], f"{e.nombre} ingresa el {e.ingreso:%d/%m}", e.puesto, "personal", "ok", excepto=yo.id)
    auditar(db, yo.id, "Avanzó la contratación", "contratacion", c.codigo, checklist=c.checklist)
    return fila(c)
