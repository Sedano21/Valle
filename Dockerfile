FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql-client openssl \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 1000 --create-home valle \
 && install -d -o valle -g valle /datos/archivos /respaldos
WORKDIR /srv/backend
COPY backend/requirements.txt backend/requirements-local.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
COPY ops/*.sh /srv/ops/
COPY --from=web /web/dist /srv/frontend/dist
ENV VG_ARCHIVOS_DIR=/datos/archivos VG_FRONTEND_DIR=/srv/frontend/dist PYTHONUNBUFFERED=1 TZ=America/Lima
USER valle
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
