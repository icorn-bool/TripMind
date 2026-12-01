# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
FROM node:24-bookworm-slim@sha256:873f586f3794f52281bd039bf02c048a0be08fde619338f9941bad1eb6b34530 AS frontend
WORKDIR /frontend
COPY source/aggentic_RAG/frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY source/aggentic_RAG/frontend/ ./
# These two values are public browser credentials. Never pass private API keys as build args.
ARG VITE_AMAP_KEY=""
ARG VITE_AMAP_SECURITY_CODE=""
ENV VITE_AMAP_KEY=$VITE_AMAP_KEY VITE_AMAP_SECURITY_CODE=$VITE_AMAP_SECURITY_CODE
RUN npm run build

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 tripmind
WORKDIR /app/main
COPY requirements/main-linux.lock /tmp/requirements.lock
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.lock
COPY --chown=tripmind:tripmind source/aggentic_RAG/ /app/main/
COPY --from=frontend --chown=tripmind:tripmind /frontend/dist/ /app/main/frontend/dist/
COPY --chown=tripmind:tripmind deploy/container_start.py /app/container_start.py
RUN mkdir -p /app/main/backend/data /app/persist/vectors /app/persist/models /app/config \
    && printf '{"mcpServers":{}}\n' > /app/config/mcp.local.json \
    && chown -R tripmind:tripmind /app/persist /app/config /app/main/backend/data
ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1 PYTHONPATH=/app/main/backend:/app/main \
    ANONYMIZED_TELEMETRY=false LANGCHAIN_TRACING_V2=false \
    MCP_CONFIG_PATH=/app/config/mcp.local.json EMBEDDING_PROVIDER=local \
    EMBEDDING_CACHE_DIR=/app/persist/models CHROMA_PERSIST_DIR=/app/persist/vectors
USER tripmind
EXPOSE 8765
CMD ["python", "/app/container_start.py"]
