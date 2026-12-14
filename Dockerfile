# syntax=docker/dockerfile:1

FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Install the locked runtime dependencies into a virtualenv. Only the
# manifests are copied first so this layer is cached until they change.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev


FROM python:3.12-slim

ENV PATH="/opt/venv/bin:$PATH"

# Run as an unprivileged user. /config and /state are the mount points for the
# volumes, so they exist and belong to that user even when nothing is mounted.
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir /config /state \
    && chown app:app /config /state

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY . .

USER app

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "/app/healthcheck.py"]

# Serve with the waitress production WSGI server (not the Werkzeug dev server)
# so the app is safe to expose behind a reverse proxy. wsgi.py runs the same
# startup initialization as `python app.py`.
CMD ["waitress-serve", "--host=0.0.0.0", "--port=5030", "--threads=8", "wsgi:app"]
