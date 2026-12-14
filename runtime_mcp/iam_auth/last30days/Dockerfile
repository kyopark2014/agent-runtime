FROM --platform=linux/arm64 python:3.13-slim

WORKDIR /app

# nodejs: optional bird-search X backend. yt-dlp: YouTube search/transcripts.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates nodejs npm \
 && pip install --upgrade pip \
 && pip install --upgrade boto3 botocore \
 && pip install "mcp>=2.1.1" "PyYAML>=6.0" \
 && pip install "aws-opentelemetry-distro>=0.10.0" \
 && pip install yt-dlp \
 && rm -rf /var/lib/apt/lists/*

ENV PYTHONPATH=/app
ENV HOME=/tmp
ENV XDG_CONFIG_HOME=/tmp/.config
ENV XDG_CACHE_HOME=/tmp/.cache
ENV LAST30DAYS_MEMORY_DIR=/tmp/Last30Days
ENV LAST30DAYS_MCP_TIMEOUT=300
# AgentCore Runtime image has no rust/ checkout; force Python engine (avoids rust_accel path/install).
ENV LAST30DAYS_ENGINE=python

RUN mkdir -p /tmp/Last30Days /tmp/.config/last30days /tmp/.cache

EXPOSE 8000

COPY . .

RUN if [ -f engine/lib/vendor/bird-search/package.json ]; then \
      cd engine/lib/vendor/bird-search && npm install --omit=dev || true; \
    fi

CMD ["opentelemetry-instrument", "python", "-m", "mcp_server_last30days"]
