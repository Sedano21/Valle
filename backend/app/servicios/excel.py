import csv
from io import BytesIO, StringIO

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter


def _seguro(v):
    """Un texto que empieza con «=» se guardaría como fórmula: se antepone un apóstrofo."""
    return f"'{v}" if isinstance(v, str) and v.startswith("=") else v


def libro(hojas: list[tuple[str, list[str], list[list]]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    for nombre, columnas, filas in hojas:
        ws = wb.create_sheet(nombre[:31])
        ws.append(columnas)
        for f in filas:
            ws.append([_seguro(x) for x in f])
        for c in ws[1]:
            c.font, c.fill = Font(bold=True), PatternFill("solid", fgColor="EFE7E0")
        for i, col in enumerate(columnas, 1):
            largo = max([len(str(col))] + [len(str(f[i - 1])) for f in filas if f[i - 1] is not None])
            ws.column_dimensions[get_column_letter(i)].width = min(largo + 2, 50)
        ws.freeze_panes = "A2"
    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()


def leer_tabla(datos: bytes, nombre: str) -> list[dict]:
    """Lee la primera hoja de un Excel, o un CSV, como lista de filas {encabezado en minúsculas: valor}."""
    try:
        if nombre.lower().endswith(".xlsx"):
            ws = load_workbook(BytesIO(datos), data_only=True, read_only=True).worksheets[0]
            filas = [list(f) for f in ws.iter_rows(values_only=True)]
        else:
            try:
                texto = datos.decode("utf-8-sig")
            except UnicodeDecodeError:
                texto = datos.decode("latin-1")
            primera = texto.split("\n", 1)[0]
            separador = max(";,\t|", key=primera.count)
            filas = list(csv.reader(StringIO(texto), delimiter=separador))
    except Exception as e:
        raise HTTPException(422, "No se pudo leer el archivo. Guárdalo como .xlsx o .csv") from e
    filas = [f for f in filas if any(x not in (None, "") for x in f)]
    if not filas:
        raise HTTPException(422, "El archivo está vacío")
    cabeza = [str(x or "").strip().lower() for x in filas[0]]
    return [{k: v for k, v in zip(cabeza, f, strict=False) if k} for f in filas[1:]]


def texto(v) -> str:
    """Excel guarda los RUC y DNI como número decimal: 20123456789.0 vuelve a ser 20123456789."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v if v is not None else "").strip()
