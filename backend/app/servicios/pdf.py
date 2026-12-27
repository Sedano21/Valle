from datetime import date, datetime
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as Foto
from PIL import ImageOps
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

LOGO = Path(__file__).parent.parent / "recursos" / "logo.png"
CACAO, LINEA, SUAVE = colors.HexColor("#463A33"), colors.HexColor("#D8CCC2"), colors.HexColor("#F4EFEA")
BASE = ParagraphStyle("base", fontName="Helvetica", fontSize=9, leading=12, textColor=colors.HexColor("#2B2420"))
CHICO = ParagraphStyle("chico", parent=BASE, fontSize=8, leading=10, textColor=colors.HexColor("#6E6058"))
NEGRITA = ParagraphStyle("negrita", parent=BASE, fontName="Helvetica-Bold")
TITULO = ParagraphStyle("titulo", parent=NEGRITA, fontSize=13, leading=16, alignment=1)
DERECHA = ParagraphStyle("derecha", parent=BASE, alignment=2)


def soles(n) -> str:
    return f"S/ {n:,.2f}"


def fecha(d: date | datetime | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def _p(texto, estilo=BASE) -> Paragraph:
    return Paragraph(escape(str(texto if texto is not None else "—")), estilo)


def documento(
    empresa: dict,
    titulo: str,
    numero: str,
    datos: list[tuple[str, object]],
    tablas: list[tuple[list[str], list[list]]],
    totales: list[tuple[str, str]] | None = None,
    notas: list[str] | None = None,
    marca: str | None = None,
) -> bytes:
    """Documento A4 con membrete. Sirve para OC, comprobantes, guías, certificados, boletas y resúmenes."""
    salida = BytesIO()
    doc = SimpleDocTemplate(
        salida,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title=f"{titulo} {numero}".strip(),
        author=empresa["razon_social"],
    )
    ancho = doc.width
    membrete = [_p(empresa["razon_social"], NEGRITA), _p(empresa["direccion"], CHICO)]
    if empresa.get("telefono"):
        membrete.append(_p(empresa["telefono"], CHICO))
    caja = Table([[_p(f"RUC {empresa['ruc']}", TITULO)], [_p(titulo.upper(), TITULO)], [_p(numero, TITULO)]], colWidths=[64 * mm])
    caja.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, CACAO), ("TOPPADDING", (0, 0), (-1, -1), 3)]))
    cabeza = Table([[Image(str(LOGO), 24 * mm, 21 * mm, kind="proportional"), membrete, caja]], colWidths=[28 * mm, ancho - 94 * mm, 66 * mm])
    cabeza.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    partes = [cabeza, Spacer(1, 6 * mm)]
    if datos:
        pares = [[_p(k, CHICO), _p(v)] for k, v in datos]
        filas = [pares[i] + (pares[i + 1] if i + 1 < len(pares) else ["", ""]) for i in range(0, len(pares), 2)]
        t = Table(filas, colWidths=[28 * mm, ancho / 2 - 28 * mm] * 2)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SUAVE), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        partes += [t, Spacer(1, 5 * mm)]
    for columnas, filas in tablas:
        ancha = max(range(len(columnas)), key=lambda i, f=filas: max([len(str(x[i])) for x in f] or [0]))
        otros = min(28 * mm, ancho * 0.6 / max(1, len(columnas) - 1))
        anchos = [ancho - otros * (len(columnas) - 1) if i == ancha else otros for i in range(len(columnas))]
        cuerpo = [[_p(c, NEGRITA) for c in columnas]] + [[_p(x, DERECHA if isinstance(x, str) and x.startswith("S/ ") else BASE) for x in f] for f in filas]
        t = Table(cuerpo, colWidths=anchos, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), SUAVE), ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINEA), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        partes += [t, Spacer(1, 4 * mm)]
    if totales:
        t = Table([[_p(k, CHICO), _p(v, DERECHA)] for k, v in totales], colWidths=[40 * mm, 34 * mm], hAlign="RIGHT")
        t.setStyle(TableStyle([("LINEABOVE", (0, -1), (-1, -1), 1, CACAO)]))
        partes += [t, Spacer(1, 4 * mm)]
    partes += [_p(n, CHICO) for n in notas or []]

    def fondo(c: canvas.Canvas, _):
        if marca:
            c.saveState()
            c.setFillColor(colors.HexColor("#BF5B43"), alpha=0.16)
            c.setFont("Helvetica-Bold", 34)
            c.translate(A4[0] / 2, A4[1] / 2)
            c.rotate(38)
            c.drawCentredString(0, 0, marca)
            c.restoreState()

    doc.build(partes, onFirstPage=fondo, onLaterPages=fondo)
    return salida.getvalue()


def a_pdf(ruta: Path, mime: str) -> bytes:
    """Devuelve el archivo como PDF. Las fotos se colocan en una hoja A4, derechas según su orientación EXIF."""
    if mime == "application/pdf":
        return ruta.read_bytes()
    foto = ImageOps.exif_transpose(Foto.open(ruta)).convert("RGB")
    foto.thumbnail((2000, 2000))
    salida = BytesIO()
    c = canvas.Canvas(salida, pagesize=A4)
    margen = 12 * mm
    escala = min((A4[0] - 2 * margen) / foto.width, (A4[1] - 2 * margen) / foto.height)
    w, h = foto.width * escala, foto.height * escala
    c.drawImage(ImageReader(foto), (A4[0] - w) / 2, (A4[1] - h) / 2, w, h)
    c.save()
    return salida.getvalue()


def unir(partes: list[bytes]) -> bytes:
    w = PdfWriter()
    for p in partes:
        w.append(PdfReader(BytesIO(p)))
    salida = BytesIO()
    w.write(salida)
    return salida.getvalue()
