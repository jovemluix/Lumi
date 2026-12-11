FROM python:3.12-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Modelo do recorte grátis (~1 GB), baixado uma vez na construção da imagem.
COPY scripts/baixar_modelo.sh scripts/
RUN sh scripts/baixar_modelo.sh /app/modelos

COPY app app

# Roda como usuário comum (uid 1000), que é o que o Hugging Face Spaces exige.
RUN useradd -m -u 1000 lumi && mkdir -p /dados && chown lumi /dados
USER lumi

ENV DADOS_DIR=/dados MODELO_BIREFNET=/app/modelos/birefnet-general.onnx
VOLUME /dados
EXPOSE 8000
CMD ["uvicorn", "app.web:app", "--host", "0.0.0.0", "--port", "8000"]
