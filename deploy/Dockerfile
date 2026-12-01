# VaniFlow Full-Stack Dockerfile (Frontend + Backend)
# Cost-optimized for Cloud Run (--min-instances=0, --max-instances=2)
# Build from repo root: docker build -f deploy/Dockerfile -t vaniflow .

FROM node:22-slim AS frontend-builder
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app

# Install backend dependencies
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code and built frontend static files
COPY backend/app ./app
COPY backend/main.py ./main.py
COPY --from=frontend-builder /frontend/dist ./static

# Non-root user for security
RUN adduser --disabled-password --gecos "" appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/api/v1/health')"

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
