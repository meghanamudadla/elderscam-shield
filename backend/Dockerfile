# Scam Shield backend image.
# Build:  docker build -t scam-shield-backend ./backend
# The GROQ_API_KEY secret is injected at runtime via the environment, never baked in.

FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock

RUN groupadd --system app && useradd --system --gid app --home-dir /app app
COPY --chown=app:app app ./app
USER app

# No --reload in production; bind 0.0.0.0 so the container is reachable.
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"]
# The backend port is internal to the Compose network; only the frontend
# reverse proxy can reach it. Trust forwarded client IPs from that proxy.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]