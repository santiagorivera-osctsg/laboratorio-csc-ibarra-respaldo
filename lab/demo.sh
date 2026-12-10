#!/usr/bin/env bash
# Guion de demo del laboratorio CSC Ibarra. Uso: lab/demo.sh fibra|anillo|aglomeracion [--auto]
# Al terminar (o con Ctrl+C) deja escenarios.json y Zabbix como estaban.
cd "$(dirname "$0")/.." || exit 1
if [ -z "${1:-}" ]; then
  echo "Uso: lab/demo.sh <escenario> [--auto]"
  echo "  fibra          corte de fibra en el gabinete FDT-003: 16 cámaras caen, una sola falla en la bitácora"
  echo "  anillo         corte del enlace E01: el tráfico se reenruta por el otro lado del anillo"
  echo "  aglomeracion   la analítica avisa de una posible aglomeración en CAM-U101"
  exit 1
fi
TTY=""; [ -t 0 ] || TTY="-T"
exec docker compose exec $TTY csc-sim python demo.py "$@"
