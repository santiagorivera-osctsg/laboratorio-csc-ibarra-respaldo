#!/usr/bin/env bash
# Estado del laboratorio CSC Ibarra: clúster HA, proxies, TimescaleDB y simulador.
cd "$(dirname "$0")/.." || exit 1
echo "== Contenedores"
docker compose ps --format "table {{.Service}}\t{{.State}}\t{{.Status}}"
echo
echo "== Clúster HA de Zabbix"
for n in zabbix-server-a zabbix-server-b; do
  docker compose exec -T "$n" zabbix_server -R ha_status 2>/dev/null && break
done
echo
echo "== Proxies (vistos por la API)"
docker compose exec -T csc-sim python - <<'PY'
import os, time, zbx
a = zbx.API(os.environ["ZBX_URL"], os.environ["ZBX_USER"], os.environ["ZBX_PASSWORD"]); a.login()
for p in a.call("proxy.get", {"output": ["name", "lastaccess", "version"], "selectHosts": "count", "sortfield": "name"}):
    hace = int(time.time()) - int(p.get("lastaccess") or 0)
    estado = "EN LÍNEA" if hace < 120 else f"SIN CONTACTO hace {hace // 60} min"
    print(f"  {p['name']:10} {estado:28} hosts: {p.get('hosts')}")
PY
echo
echo "== TimescaleDB (tamaño y compresión de la historia)"
docker compose exec -T postgres psql -U zabbix -d zabbix -t -c "
SELECT format('  %-12s %8s → %8s comprimido', hypertable_name,
       pg_size_pretty(coalesce(sum(before_compression_total_bytes),0)),
       pg_size_pretty(coalesce(sum(after_compression_total_bytes),0)))
FROM timescaledb_information.hypertables h
LEFT JOIN LATERAL hypertable_compression_stats(format('%I.%I', h.hypertable_schema, h.hypertable_name)::regclass) c ON true
WHERE hypertable_name IN ('history','history_uint','trends','trends_uint')
GROUP BY hypertable_name ORDER BY 1;" 2>/dev/null || echo "  (TimescaleDB aún no inicializado)"
echo
echo "== Simulador (últimas líneas)"
docker compose logs --tail 3 csc-sim | sed 's/^/  /'
