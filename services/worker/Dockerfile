FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
RUN pip install --no-cache-dir "uv>=0.5"
COPY services/api/pyproject.toml /srv/services/api/pyproject.toml
RUN cd /srv/services/api && uv sync --no-dev
COPY services/api/app /srv/services/api/app
COPY services/worker /srv/services/worker
ENV PATH="/srv/services/api/.venv/bin:$PATH"
WORKDIR /srv
CMD ["python", "services/worker/worker.py"]
