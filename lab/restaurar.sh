#!/usr/bin/env bash
# Restaura un respaldo hecho con lab/respaldo.sh. Reemplaza la base actual de Zabbix.
#   lab/restaurar.sh respaldos/auto-20261210-023000
set -euo pipefail
cd "$(dirname "$0")/.."
dir=${1:?indique la carpeta del respaldo}
[ -f "$dir/zabbix.dump" ] || { echo "no encuentro $dir/zabbix.dump"; exit 1; }
( cd "$dir" && (shasum -a 256 -c SHA256SUMS 2>/dev/null || sha256sum -c SHA256SUMS) ) || { echo "el respaldo no coincide con su huella"; exit 1; }
read -r -p "Esto reemplaza la base de Zabbix actual por la de $dir. ¿Continuar? (escriba SI) " ok
[ "$ok" = "SI" ] || { echo "cancelado"; exit 1; }
docker compose stop csc-sim fallas zabbix-server-a zabbix-server-b zabbix-web
docker compose exec -T postgres sh -c 'pg_restore --clean --if-exists --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < "$dir/zabbix.dump" || echo "aviso: pg_restore informó advertencias (normales con TimescaleDB)"
[ -f "$dir/registro.json" ] && cp -p "$dir/registro.json" csc-sim/reportes/registro.json
docker compose start zabbix-server-a zabbix-server-b zabbix-web fallas csc-sim
echo "restaurado desde $dir"
