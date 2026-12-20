FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/mateopinto56-go/git-quality-metrics"
LABEL org.opencontainers.image.licenses="MIT"
RUN apt-get update && apt-get install -y --no-install-recommends git && apt-get clean && rm -rf /var/lib/apt/lists/*
COPY bin/revert-rate /app/revert-rate
RUN useradd --system --no-create-home app && git config --system --add safe.directory /repo
USER app
# Check a repository: docker run --rm -v "$PWD:/repo:ro" IMAGE /repo
ENTRYPOINT ["python", "/app/revert-rate"]
