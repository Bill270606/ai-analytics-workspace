# Production image for the AI Analytics Workspace.
#   docker build -t ai-analytics .
#   docker run -p 8501:8501 -v analytics-data:/app/storage --env-file .env ai-analytics
FROM python:3.13-slim

# Python settings: no .pyc files, logs appear immediately.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app

# Install libraries first: this layer is cached until requirements.txt changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Run as a normal user, not root. Only the storage folder is writable.
RUN useradd --create-home appuser && mkdir -p storage && chown -R appuser:appuser storage
USER appuser

# Database and uploaded files live here; mount a volume so they survive restarts.
VOLUME ["/app/storage"]

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
