# ── Stage 1: builder ──────────────────────────────────────────────────────────
# Install deps into a dedicated prefix so stage 2 can copy only the wheels,
# leaving build tools behind.
FROM python:3.11-slim AS builder

WORKDIR /install

COPY requirements.txt .
RUN pip install --upgrade pip \
 && pip install --prefix=/install/deps --no-cache-dir -r requirements.txt


# ── Stage 2: runtime ──────────────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

# Non-root user — attackers who escape the app process land as an unprivileged
# user, not root.
RUN adduser --disabled-password --gecos "" appuser

WORKDIR /app

COPY --from=builder /install/deps /usr/local

COPY app/ app/

RUN chown -R appuser /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
