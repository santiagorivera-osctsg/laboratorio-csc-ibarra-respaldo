#!/usr/bin/env bash
# Crea (si faltan) las tablas de trazas, métricas y logs que usa el módulo APM de Zabbix 8. Lo ejecuta el servicio clickhouse-esquema.
set -euo pipefail
export PATH="/esquema-bin:$PATH"
for i in $(seq 1 30); do clickhouse-client --host clickhouse --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" -q "SELECT 1" >/dev/null 2>&1 && break; sleep 2; done
/esquema/otel_all.sh -s http://clickhouse:8123 -d "$CLICKHOUSE_DB" -t 1209600     # 14 días de trazas, métricas y logs
clickhouse-client --host clickhouse --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" -q "SHOW TABLES FROM $CLICKHOUSE_DB"
