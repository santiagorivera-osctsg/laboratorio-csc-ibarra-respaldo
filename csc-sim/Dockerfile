FROM python:3.12-alpine
WORKDIR /app
RUN apk add --no-cache tzdata && pip install --no-cache-dir requests==2.32.3 segno==1.6.1
COPY *.py camaras.csv escenarios.json ./
COPY marca ./marca
RUN mkdir -p /app/reportes
ENV PYTHONUNBUFFERED=1
CMD ["python", "-u", "main.py"]
