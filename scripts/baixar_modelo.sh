#!/bin/sh
# Baixa o modelo BiRefNet (recorte grátis) usado pelo projeto rembg.
set -e
DESTINO="${1:-modelos}"
mkdir -p "$DESTINO"
ARQ="$DESTINO/birefnet-general.onnx"
if [ -s "$ARQ" ]; then
  echo "Modelo já existe em $ARQ"
  exit 0
fi
curl -fL --retry 3 -o "$ARQ.tmp" \
  https://github.com/danielgatis/rembg/releases/download/v0.0.0/BiRefNet-general-epoch_244.onnx
mv "$ARQ.tmp" "$ARQ"
echo "Modelo salvo em $ARQ"
