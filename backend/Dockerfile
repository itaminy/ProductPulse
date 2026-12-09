FROM python:3.12.12-slim-bookworm AS dependencies
WORKDIR /app
COPY requirements-runtime.lock ./
RUN python -m venv /opt/productpulse && /opt/productpulse/bin/pip install --no-cache-dir --only-binary=:all: -r requirements-runtime.lock && /opt/productpulse/bin/pip check

FROM python:3.12.12-slim-bookworm
ENV PATH="/opt/productpulse/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=UTC
WORKDIR /app
RUN groupadd --gid 50000 productpulse && useradd --uid 50000 --gid 50000 --no-create-home productpulse
COPY --from=dependencies /opt/productpulse /opt/productpulse
COPY alembic.ini ./
COPY database database
COPY backend backend
COPY analytics analytics
COPY pipelines pipelines
COPY synthetic synthetic
COPY scripts/audit_dataset.py scripts/audit_dataset.py
USER 50000:50000
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/ready', timeout=4).close()"]
CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
