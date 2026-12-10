#!/usr/bin/env bash
# Modo liviano: apaga lo que más consume (analítica ~3 núcleos, APM y ClickHouse ~1 GB, video) y deja
# Zabbix, el simulador, la bitácora, el correo y los reportes funcionando.
#   lab/modo.sh liviano | completo | estado
cd "$(dirname "$0")/.." || exit 1
PESADOS="analitica apm clickhouse cam-u046 cam-u101 cam-u071 cam-u078 cam-u058 mediamtx mosaico"
case "${1:-estado}" in
  liviano)
    docker compose exec -T csc-sim python modo.py liviano
    docker compose stop $PESADOS
    echo "Modo liviano: video, analítica y APM apagados. Para volver: lab/modo.sh completo" ;;
  completo)
    docker compose up -d $PESADOS
    docker compose exec -T csc-sim python modo.py completo
    echo "Modo completo: todo encendido. La analítica tarda ~1 min en volver a contar." ;;
  estado)
    for s in $PESADOS; do printf "  %-12s %s\n" "$s" "$(docker compose ps -a --format '{{.Status}}' "$s" 2>/dev/null | head -1)"; done
    docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' | awk '{c+=$2; print}' | grep -E "analitica|clickhouse|apm|cam-" || true ;;
  *) echo "Uso: lab/modo.sh liviano | completo | estado"; exit 1 ;;
esac
