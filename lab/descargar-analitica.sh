#!/usr/bin/env bash
# Descarga los videos de muestra (Intel, CC BY 4.0) y el modelo de detección (YOLOX-s, Apache 2.0). Unos 51 MB.
set -euo pipefail
cd "$(dirname "$0")/analitica"
mkdir -p videos modelo
VIDEOS=https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/57978890822836f2b4743852f04f62fc511757e4
MODELO=https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0
bajar() {   # destino, URL, SHA-256
  if [ -f "$1" ] && echo "$3  $1" | shasum -a 256 -c - >/dev/null 2>&1; then echo "ya está: $1"; return; fi
  curl -fL --progress-bar -o "$1.parcial" "$2"
  echo "$3  $1.parcial" | shasum -a 256 -c - >/dev/null || { rm -f "$1.parcial"; echo "ERROR: $1 no coincide con la huella esperada"; exit 1; }
  mv "$1.parcial" "$1"; echo "listo: $1"
}
bajar videos/person-bicycle-car-detection.mp4 $VIDEOS/person-bicycle-car-detection.mp4 452b11b7e0efbd019f1d9570d0c790e90416ad4ad29eec6003872d08443140ef
bajar videos/people-detection.mp4 $VIDEOS/people-detection.mp4 18ffe8672d741e3e29c9d891d22c59d453720b086c25b35c88b393d55f92f693
bajar videos/one-by-one-person-detection.mp4 $VIDEOS/one-by-one-person-detection.mp4 a5964aa259099a482a8b360ffc2c57b5a30f84d5919236a4dad01f8e929ac07c
bajar videos/car-detection.mp4 $VIDEOS/car-detection.mp4 d31e0ebf194cc16e50eea784e7c3b0b1bb7976a4fb9b3fec26cb92a6704cca34
bajar modelo/yolox_s.onnx $MODELO/yolox_s.onnx c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063
