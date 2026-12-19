# AI Social Video Editor - server version (web app + REST API)
#   docker run -d -p 8765:8765 -v aisve:/data ghcr.io/adamu3k/ai-social-video-editor:latest
# The admin password and first API key are printed in the log on the first start:
#   docker logs <container>
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg git ca-certificates tini \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt

# the code is a git checkout, so the app's Update button can "git pull" new versions
COPY . /app
RUN git config --global --add safe.directory /app \
    && (git -C /app rev-parse --git-dir >/dev/null 2>&1 || \
        (git -C /app init -q && git -C /app remote add origin https://github.com/adamu3k/ai-social-video-editor.git)) \
    && rm -rf /app/build /app/dist /app/release /app/.venv
# which release this is (shown in the app; the Update button keeps it current)
ARG AISVE_VERSION=dev
RUN echo "$AISVE_VERSION" > /app/.release-version

# models, settings, uploads and projects all live in /data (keep it on a volume)
ENV AISVE_DATA=/data AISVE_HOST=0.0.0.0 AISVE_PORT=8765 HOME=/data \
    XDG_CACHE_HOME=/data/cache HF_HOME=/data/cache/huggingface \
    AISVE_SUPERVISED=1 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/v1/health', timeout=4)"
ENTRYPOINT ["tini", "--", "sh", "/app/server-deploy/docker-start.sh"]
