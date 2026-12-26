FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY src ./src
RUN pip install --no-cache-dir . && useradd --system --uid 10001 carrier && mkdir /app/data && chown carrier /app/data
USER carrier
ENV CARRIER_DB_PATH=/app/data/carrier.sqlite3
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"
CMD ["uvicorn", "carrier_sales.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
