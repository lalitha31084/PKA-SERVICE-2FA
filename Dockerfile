# Stage 1: Builder
FROM python:3.11-slim AS builder
WORKDIR /app
COPY requirements.txt .
RUN python -m venv /opt/venv
# Ensure pip is run inside the venv
RUN /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# Stage 2: Runtime
FROM python:3.11-slim AS runtime
ENV TZ=UTC
WORKDIR /app

# Install system tools
RUN apt-get update && apt-get install -y \
    cron \
    tzdata \
    && rm -rf /var/lib/apt/lists/*

RUN ln -snf /usr/share/zoneinfo/$TZ /etc/localtime && echo $TZ > /etc/timezone

# Copy virtual environment
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy Application Code
COPY . .

# Create Volume Mount Points
RUN mkdir -p /data /cron && chmod 755 /data /cron

# --- FIXED CRON SETUP ---
# We write the file directly here to avoid Windows CRLF (bad minute) issues.
# Note: In a standard crontab file, we don't need the 'root' user column, 
# but since we are piping to 'crontab', this syntax is clean.
RUN printf "* * * * * /opt/venv/bin/python /app/cron/cron_script.py >> /cron/last_code.txt 2>&1\n\n" > /etc/cron.d/2fa-cron && \
    chmod 0644 /etc/cron.d/2fa-cron && \
    crontab /etc/cron.d/2fa-cron

# Expose API Port
EXPOSE 8080

# Start Command
# Using 'cron -f' at the end or 'service cron start' as a prefix works well.
CMD service cron start && uvicorn app.main:app --host 0.0.0.0 --port 8080