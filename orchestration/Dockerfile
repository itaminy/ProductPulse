FROM python:3.12.12-slim-bookworm AS dependencies
COPY requirements-runtime.lock /tmp/requirements-runtime.lock
RUN python -m venv /opt/productpulse && /opt/productpulse/bin/pip install --no-cache-dir --only-binary=:all: -r /tmp/requirements-runtime.lock && /opt/productpulse/bin/pip check

FROM apache/airflow:3.2.2-python3.12
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=dependencies /opt/productpulse /opt/productpulse
COPY alembic.ini /opt/project/alembic.ini
COPY database /opt/project/database
COPY analytics /opt/project/analytics
COPY backend /opt/project/backend
COPY pipelines /opt/project/pipelines
COPY synthetic /opt/project/synthetic
COPY scripts/audit_dataset.py /opt/project/scripts/audit_dataset.py
COPY orchestration/dags /opt/airflow/dags
RUN mkdir -p /opt/airflow/reports
