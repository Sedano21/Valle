#!/bin/sh
# Un respaldo cada día a las 2:00 de Lima. Si falla, lo dice en el registro y vuelve a intentar en 10 minutos.
while true; do
  ahora=$(date +%s)
  meta=$(date -d "02:00" +%s)
  [ "$meta" -gt "$ahora" ] || meta=$(date -d "tomorrow 02:00" +%s)
  sleep $((meta - ahora))
  until bash "$(dirname "$0")/respaldar.sh"; do
    echo "El respaldo falló; se reintenta en 10 minutos" >&2
    sleep 600
  done
done
