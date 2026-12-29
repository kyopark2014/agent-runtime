FROM --platform=linux/arm64 python:3.13-slim

WORKDIR /app

RUN pip install --upgrade pip \
 && pip install --upgrade boto3 botocore \
 && pip install "mcp>=2.1.1" "PyYAML>=6.0" \
 && pip install aws-opentelemetry-distro>=0.10.0 \
 && pip install -U "youtube-transcript-api>=1.2.4"

ENV PYTHONPATH=/app

EXPOSE 8000

COPY . .

CMD ["opentelemetry-instrument", "python", "-m", "mcp_server_youtube_advisor"]
