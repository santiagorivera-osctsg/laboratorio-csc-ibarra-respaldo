#!/usr/bin/env bash
# Restaura un respaldo hecho con lab/respaldo.sh. Reemplaza la base actual de Zabbix y, si el respaldo la trae, la de GLPI.
#   lab/restaurar.sh respaldos/auto-20261210-023000
set -euo pipefail
cd "$(dirname "$0")/.."
dir=${1:?indique la carpeta del respaldo}
[ -f "$dir/zabbix.dump" ] || { echo "no encuentro $dir/zabbix.dump"; exit 1; }
( cd "$dir" && (shasum -a 256 -c SHA256SUMS 2>/dev/null || sha256sum -c SHA256SUMS) ) || { echo "el respaldo no coincide con su huella"; exit 1; }
read -r -p "Esto reemplaza la base de Zabbix actual (y la de GLPI si viene en el respaldo) por la de $dir. ¿Continuar? (escriba SI) " ok
[ "$ok" = "SI" ] || { echo "cancelado"; exit 1; }
docker compose stop csc-sim fallas zabbix-server-a zabbix-server-b zabbix-web
docker compose exec -T postgres sh -c 'pg_restore --clean --if-exists --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$dir/zabbix.dump" || echo "aviso: pg_restore informó advertencias (normales con TimescaleDB)"
[ -f "$dir/registro.json" ] && cp -p "$dir/registro.json" csc-sim/reportes/registro.json
docker compose start zabbix-server-a zabbix-server-b zabbix-web fallas csc-sim
if [ -f "$dir/glpi.sql.gz" ]; then
  export COMPOSE_PROFILES=mesa
  docker compose stop glpi-cmdb >/dev/null 2>&1 || true
  docker compose up -d glpi-db glpi
  until docker compose exec -T glpi-db sh -c 'mariadb -uglpi -p"$MARIADB_PASSWORD" -e "SELECT 1"' >/dev/null 2>&1; do sleep 3; done
  gunzip -c "$dir/glpi.sql.gz" | docker compose exec -T glpi-db sh -c 'mariadb -uglpi -p"$MARIADB_PASSWORD" glpi'
  docker compose exec -T glpi tar -C /var/glpi -xzf - < "$dir/glpi-datos.tar.gz"
  docker compose restart glpi && docker compose up -d glpi-cmdb
  echo "GLPI restaurado (si .env cambió, correr lab/glpi.sh para volver a escribir los tokens)"
fi
echo "restaurado desde $dir"
