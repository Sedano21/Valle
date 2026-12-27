# Valle Grande · Sistema de gestión

Sistema interno de una empresa de harinas y granos andinos: pedidos, compras, planta, calidad, guías, facturación, bancos, pagos, personal y tablero gerencial en un solo lugar. Funciona en computadora y en el teléfono, y se puede instalar como aplicación desde el navegador.

> Los clientes, personas, precios y cuentas de los datos de ejemplo son ficticios. No subas a este repositorio datos reales, documentos de clientes ni claves.

## Probarlo rápido en tu computadora

Solo necesitas [Python](https://www.python.org/downloads/) 3.12 o más nuevo. No hay que instalar base de datos, Node ni Docker.

1. Descarga el código con **Code → Download ZIP** y descomprímelo.
2. Haz doble clic en `iniciar.bat`. En Mac o Linux, ejecuta `python3 iniciar.py`.

La primera vez necesita internet y tarda alrededor de un minuto. Después se abre solo en el navegador. La clave de los cinco usuarios es `valle-prueba`.

| Usuario | Perfil |
| --- | --- |
| `gerencia` | Gerencia general y comercial |
| `produccion` | Producción y calidad |
| `supervision` | Supervisión de planta |
| `administracion` | Administración y finanzas |
| `ventas` | Ventas Lima |

Para empezar a conocerlo, entra a **Flujos de trabajo**: los 22 procesos se recorren paso a paso sobre las pantallas reales.

Lo que registres se guarda en la carpeta `datos-prueba` y sigue ahí al volver a abrirlo. Para volver a los datos de ejemplo, cierra el sistema y borra esa carpeta, o ejecuta `python iniciar.py --reiniciar`.

### Recibir las mejoras solas

Si abriste la carpeta clonándola con Git (por ejemplo, desde VS Code), deja `iniciar.bat` abierto: cada 20 segundos busca mejoras en la rama que tienes abierta, las descarga, se vuelve a abrir y recarga el navegador. No toca tus datos de prueba ni los archivos que hayas editado. Con el ZIP hay que volver a descargarlo.

Al abrir una versión con tablas distintas, los datos se pasan a las nuevas y queda una copia en `datos-prueba/valle-anterior.db`.

Esta versión es para revisar: funciona en una sola computadora y no hace respaldos. Para trabajar en equipo usa la instalación en servidor.

## Desarrollarlo con PostgreSQL

Necesitas Python 3.13, Node 22 y PostgreSQL 16 o 17.

```bash
# 1. Base de datos
createuser valle --createdb --pwprompt        # usa la clave: valle
createdb -O valle valle

# 2. Pantallas
cd frontend && npm ci && npm run build && cd ..

# 3. Servidor con datos de ejemplo
cd backend
python -m venv .venv && source .venv/bin/activate   # en Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
alembic upgrade head
python -m app.seed --clave "una-clave-de-prueba"
VG_COOKIE_SEGURA=false uvicorn app.main:app --reload
```

Abre <http://localhost:8000> y entra con la clave que elegiste y uno de los cinco usuarios de arriba.

Para cambiar pantallas con recarga automática, deja el servidor corriendo y ejecuta `npm run dev` en `frontend`. Al terminar, corre `npm run build` y sube también `frontend/dist`: la usa la versión rápida.

## Ponerlo en un servidor

Necesitas un servidor Linux con Docker y un dominio que apunte a él. El certificado HTTPS se obtiene solo.

```bash
cp .env.example .env      # completa DOMINIO, POSTGRES_PASSWORD y RESPALDO_CLAVE
mkdir -p respaldos && sudo chown 1000 respaldos
docker compose up -d --build
docker compose exec web python -m app.cli crear-usuario gerencia "Nombre Apellido" --rol GERENCIA --pedir-clave
```

Luego, desde **Ajustes**, completa los datos de la empresa, las series autorizadas, las direcciones y el ubigeo de los almacenes. Los demás usuarios se crean en **Usuarios**. Clientes, proveedores, productos y stock inicial se cargan desde Excel en **Clientes**.

Para actualizar: `git pull && docker compose up -d --build`. El esquema de la base se actualiza solo.

### Respaldos

Cada día a las 2:00 se guarda en `respaldos/` una copia cifrada de la base y de los archivos, por 30 días. Copia esa carpeta también fuera del servidor, y guarda aparte `RESPALDO_CLAVE`: sin ella no se pueden abrir.

```bash
docker compose exec respaldo bash /srv/ops/respaldar.sh    # respaldar ahora
```

Para recuperar en un servidor nuevo, con la carpeta `respaldos/` y el mismo `.env`:

```bash
docker compose up -d db
docker compose build
docker compose run --rm --no-deps -v ./respaldos:/respaldos tareas bash /srv/ops/restaurar.sh /respaldos/valle-AAAAMMDD-HHMMSS.tar.gz.enc
docker compose up -d
```

### Facturación electrónica

Viene en **modo de prueba**: numera, calcula y genera los PDF, pero no envía nada a SUNAT y marca cada documento como "SIN VALOR TRIBUTARIO".

Para emitir de verdad hace falta una cuenta en un proveedor autorizado. El conector incluido es para Nubefact: pon `VG_SUNAT_PROVEEDOR=nubefact`, la ruta y el token en `.env`. **Ese conector todavía no se ha probado contra el servicio real.** Antes de usarlo, prueba factura, boleta, notas, guías y anulación en la cuenta de demostración del proveedor.

El correo y WhatsApp son opcionales. Sin sus claves, los avisos salen solo en pantalla.

## Cómo está hecho

| Carpeta | Contenido |
| --- | --- |
| `backend/app/modelos.py` | Tablas |
| `backend/app/permisos.py` | Qué puede hacer cada perfil. Es la única fuente: la aplican el servidor y las pantallas |
| `backend/app/rutas/` | La API, un archivo por área |
| `backend/app/servicios/` | Reglas compartidas: almacén, facturación, SUNAT, PDF, Excel, alertas |
| `backend/app/tareas.py` | Proceso que envía avisos, vigila fumigaciones y arma el resumen de las 8:30 |
| `backend/migraciones/` | Cambios del esquema, con Alembic |
| `frontend/src/paginas/` | Una pantalla por archivo |
| `frontend/src/flujos.ts` | Los 22 procesos y sus recorridos |
| `iniciar.py`, `backend/app/local.py` | Versión rápida en una sola computadora, con los datos en un archivo |
| `ops/` | Respaldo y restauración |

Servidor en FastAPI con SQLAlchemy y PostgreSQL. Pantallas en React con TypeScript.

### Reglas que el sistema hace cumplir

- Sin orden de compra no hay recepción, y la materia prima queda en cuarentena hasta el muestreo.
- Un lote en cuarentena, fumigación o bloqueado no se puede usar ni despachar. Siempre se propone primero el más antiguo.
- La factura se bloquea si falta la OC, el lote, la dirección o un precio que el cliente exige.
- El stock sale al emitir las guías y vuelve si se anulan.
- El plazo de pago de los clientes con portal corre desde que aprueban la factura.
- Un pago necesita la aprobación de Gerencia y un número de operación que no se repita en la cuenta.
- Producción y Administración nunca salen de vacaciones a la vez.
- El kárdex y la auditoría no se pueden editar ni borrar: lo impide la propia base de datos.

### Supuestos por confirmar

- **Planilla:** horas trabajadas = última marcación menos la primera, menos una hora de refrigerio si pasan de seis. La hora vale el sueldo entre 240. Extras al 25 % las dos primeras y 35 % el resto. ONP 13 % y EsSalud 9 %. Es una pre-planilla: la revisa el estudio contable.
- **Paquete contable:** el Excel usa columnas al estilo de los registros de SUNAT. Falta confirmarlo con el formato exacto del estudio contable.
- **Certificados:** la firma es un sello interno con usuario, fecha y código de verificación. No es una firma digital con certificado de RENIEC.

## Pruebas

```bash
cd backend
createdb -O valle valle_test
pytest -q && ruff check .
VG_TEST_DATABASE_URL=sqlite:///test.db pytest -q    # versión rápida
cd ../frontend && npm run build
```
