import mimetypes

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .config import ajustes
from .db import Db
from .rutas import (
    calidad,
    comercial,
    compras,
    despachos,
    facturacion,
    finanzas,
    inventario,
    maestros,
    personal,
    produccion,
    sistema,
)

app = FastAPI(title="Sistema Valle Grande", docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")

api = APIRouter(prefix="/api")
for modulo in (sistema, maestros, comercial, compras, inventario, produccion, calidad, despachos, facturacion, personal, finanzas):
    api.include_router(modulo.r)


@api.get("/salud", tags=["sistema"])
def salud(db: Db):
    db.execute(text("select 1"))
    return {"ok": True, "version": ajustes().version}


@api.api_route("/{resto:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def no_existe(resto: str):
    return JSONResponse({"detail": "Esa dirección no existe"}, 404)


app.include_router(api)


@app.exception_handler(RequestValidationError)
def datos_invalidos(_: Request, e: RequestValidationError):
    """Un solo texto legible en lugar de la lista técnica de Pydantic."""
    primero = e.errors()[0]
    campo = " › ".join(str(x) for x in primero["loc"][1:]) or "datos"
    return JSONResponse({"detail": f"Revisa el campo «{campo}»", "campos": [".".join(map(str, x["loc"][1:])) for x in e.errors()]}, 422)


@app.exception_handler(IntegrityError)
def conflicto(_: Request, e: IntegrityError):
    return JSONResponse({"detail": "Otra persona cambió estos datos o hay un registro repetido. Actualiza e inténtalo otra vez"}, 409)


@app.middleware("http")
async def cabeceras(request: Request, call_next):
    respuesta = await call_next(request)
    respuesta.headers["X-Content-Type-Options"] = "nosniff"
    respuesta.headers["X-Frame-Options"] = "SAMEORIGIN"
    respuesta.headers["Referrer-Policy"] = "same-origin"
    if request.url.path.startswith("/api"):
        respuesta.headers["Cache-Control"] = "no-store"
    else:
        respuesta.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; frame-ancestors 'self'"
        )
    return respuesta


# Windows puede tener estos tipos cambiados en su registro, y el navegador rechazaría las pantallas.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")

# En producción la misma aplicación sirve la pantalla ya compilada.
web = ajustes().frontend_dir.resolve()
if (web / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=web / "assets"), name="assets")

    @app.get("/{ruta:path}", include_in_schema=False)
    def pantalla(ruta: str):
        archivo = (web / ruta).resolve()
        if ruta and archivo.is_file() and archivo.is_relative_to(web):
            return FileResponse(archivo)
        return FileResponse(web / "index.html", headers={"Cache-Control": "no-cache"})
