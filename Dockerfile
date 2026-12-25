# syntax=docker/dockerfile:1

# ---- Stage 1: build the React/Vite SPA ----
FROM node:22-alpine AS frontend
WORKDIR /build/frontend
COPY source/frontend/package.json source/frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY source/frontend/ ./
RUN npm run build

# ---- Stage 2: FastAPI backend serving the built SPA ----
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DATA_DIR=/data

WORKDIR /app/backend
COPY source/backend/pyproject.toml ./
RUN python -c "import tomllib; deps = tomllib.load(open('pyproject.toml','rb'))['project']['dependencies']; open('/tmp/requirements.txt','w').write(chr(10).join(deps))" \
    && pip install -r /tmp/requirements.txt

COPY source/backend/app ./app
# main.py serves ../../frontend/dist relative to app/, i.e. /app/frontend/dist
COPY --from=frontend /build/frontend/dist /app/frontend/dist

RUN mkdir -p /data
VOLUME ["/data"]
EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/api/health', timeout=4).status == 200 else 1)"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
