# AGENT GUARD — Railway deployment
# Build: python 3.12 slim, install deps, run whatsapp_agent.py

FROM python:3.12-slim

WORKDIR /app

# System deps for httpx/http2
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App code
COPY . .

# Non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Port (Railway sets $PORT)
EXPOSE 8080

# Start
CMD ["python", "whatsapp_agent.py"]