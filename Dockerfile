# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base
LABEL org.opencontainers.image.title="DonorNote" \
      org.opencontainers.image.description="Advancement Contact Report Assistant (synthetic data demo)"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY contact_assistant/ contact_assistant/
COPY app.py ./
COPY data/ data/
COPY results/ results/
COPY scripts/ scripts/

# Run as an unprivileged user; SQLite (if used) writes to /app/var
RUN useradd --create-home --uid 10001 appuser && mkdir -p /app/var && chown -R appuser /app/var
USER appuser

ENV DATABASE_URL=sqlite:////app/var/contact_reports.db \
    LOG_JSON=true \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8501/_stcore/health').read()==b'ok' else 1)"

CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
