#!/bin/bash
# Recupera un respaldo en una base VACÍA: bash restaurar.sh /respaldos/valle-….tar.gz.enc
set -euo pipefail
: "${RESPALDO_CLAVE:?Falta RESPALDO_CLAVE}" "${VG_DATABASE_URL:?Falta VG_DATABASE_URL}" "${1:?Indica el archivo de respaldo}"
url=${VG_DATABASE_URL/+psycopg/}
if [ "$(psql "$url" -Atc "select count(*) from pg_tables where schemaname = 'public'")" != 0 ]; then
  echo "La base ya tiene tablas. Restaura en una base vacía para no mezclar datos." >&2
  exit 1
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:RESPALDO_CLAVE -in "$1" | tar -xzf - -C "$tmp"
pg_restore --no-owner --exit-on-error --single-transaction --dbname="$url" "$tmp/base.dump"
archivos=${VG_ARCHIVOS_DIR:-/datos/archivos}
mkdir -p "$archivos"
[ ! -d "$tmp/archivos" ] || cp -a "$tmp/archivos/." "$archivos/"
echo "Respaldo restaurado"
