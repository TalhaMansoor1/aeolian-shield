FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Third-party runtime dependency: cryptography (Fernet at-rest encryption).
# Everything else is Python 3.12 standard library; Leaflet/OpenStreetMap
# and Open-Meteo are runtime service integrations, not image deps.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY aeolian_shield/ ./aeolian_shield/
COPY tests/ ./tests/
COPY benchmarks/ ./benchmarks/
COPY README.md ./

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app
USER appuser

# AEOLIAN_SECRET_KEY signs auth tokens; AEOLIAN_ENCRYPTION_KEY (Fernet key)
# encrypts sensitive persisted fields.  Inject both via the environment /
# secrets manager in real deployments; never bake them into the image.
ENV AEOLIAN_DATA_DIR=/app/data
EXPOSE 8000
VOLUME ["/app/data"]

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
    CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)" || exit 1

CMD ["python3", "-m", "aeolian_shield", "serve", "--seed", "--host", "0.0.0.0", "--port", "8000"]
