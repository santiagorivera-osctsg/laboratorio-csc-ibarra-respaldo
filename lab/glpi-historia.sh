#!/usr/bin/env bash
# Historia sintética de la mesa de servicio en GLPI (60 días, coherente con la historia de Zabbix) y su gestión económica.
#   lab/glpi-historia.sh
# Crea por la API los maestros que falten (grupos, técnicos ficticios, categorías, SLA, proveedores, base de
# conocimiento) y reemplaza por SQL solo los tickets sintéticos (externalid HIST-…), sus problemas y cambios.
# Los tickets reales que abre Zabbix no se tocan. Requiere GLPI configurado (lab/glpi.sh) y el inventario de glpi-cmdb.
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_PROFILES=mesa
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
docker compose run --rm -T --no-deps glpi-cmdb python glpi_historia.py > "$tmp"
docker compose exec -T glpi-db sh -c 'mariadb -uglpi -p"$MARIADB_PASSWORD" glpi' < "$tmp"
# gestión económica (finanzas.py): información financiera, contratos, presupuestos, proyecto y costos de los tickets
docker compose run --rm -T --no-deps glpi-cmdb python glpi_finanzas.py > "$tmp"
docker compose exec -T glpi-db sh -c 'mariadb -uglpi -p"$MARIADB_PASSWORD" glpi' < "$tmp"
docker compose exec -T glpi php bin/console cache:clear >/dev/null 2>&1 || true
docker compose exec -T glpi-db sh -c 'mariadb -uglpi -p"$MARIADB_PASSWORD" glpi -N -e "
  SELECT CONCAT(\"[glpi-historia] en GLPI: \", COUNT(*), \" tickets sintéticos, \",
    SUM(status<5), \" abiertos, \", SUM(slas_id_ttr=0), \" sin SLA (terceros)\") FROM glpi_tickets WHERE externalid LIKE \"HIST-%\""'
