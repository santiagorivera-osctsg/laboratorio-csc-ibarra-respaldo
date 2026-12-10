#!/usr/bin/env bash
# Traceroute simulado desde la sala de monitoreo, según las fallas activas.
#   uso: lab/traceroute.sh CAM-U001
cd "$(dirname "$0")/.." || exit 1
docker compose exec -T csc-sim python diagnostico.py traceroute "$@"
