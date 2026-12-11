#!/usr/bin/env bash
# Respaldo de los datos del laboratorio: base de Zabbix, fallas de la bitácora, registro de documentos verificables y,
# si corre la mesa de ayuda, la base de GLPI con su carpeta de datos (trae la llave que cifra los tokens: no compartirla).
#   lab/respaldo.sh              # deja una carpeta fechada en respaldos/ y conserva las últimas RESPALDO_CONSERVAR (7)
# Con RESPALDO_DESTINO (por ejemplo usuario@servidor:/ruta) la copia además con rsync fuera de la máquina.
# Programado cada día a las 02:30:  30 2 * * * cd /ruta/al/laboratorio && lab/respaldo.sh >> respaldos/respaldo.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] && set -a && . ./.env && set +a
CONSERVAR=${RESPALDO_CONSERVAR:-7}
dir="respaldos/auto-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$dir"
docker compose exec -T postgres sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$dir/zabbix.dump"
docker compose exec -T fallas python -c "import sqlite3,sys; s=sqlite3.connect('/datos/fallas.db'); d=sqlite3.connect('/tmp/copia.db'); s.backup(d); d.close(); sys.stdout.buffer.write(open('/tmp/copia.db','rb').read())" > "$dir/fallas.db"
cp -p csc-sim/reportes/registro.json "$dir/" 2>/dev/null || true
if [ -n "$(docker compose ps -q --status running glpi-db 2>/dev/null)" ]; then
  docker compose exec -T glpi-db sh -c 'mariadb-dump -uglpi -p"$MARIADB_PASSWORD" --single-transaction --routines glpi' | gzip > "$dir/glpi.sql.gz"
  docker compose exec -T glpi tar -C /var/glpi -czf - --exclude=files/_cache --exclude=files/_sessions --exclude=files/_tmp \
    --exclude=files/_lock --exclude=files/_themes config files > "$dir/glpi-datos.tar.gz"     # _themes viene de lab/glpi
fi
( cd "$dir" && shasum -a 256 * > SHA256SUMS 2>/dev/null || sha256sum * > SHA256SUMS )
echo "respaldo listo: $dir ($(du -sh "$dir" | cut -f1))"
ls -1d respaldos/auto-* 2>/dev/null | sort -r | tail -n +"$((CONSERVAR + 1))" | xargs rm -rf
if [ -n "${RESPALDO_DESTINO:-}" ]; then rsync -a "$dir" "$RESPALDO_DESTINO/" && echo "copiado a $RESPALDO_DESTINO"; fi
