# syntax=docker/dockerfile:1
# 前端构建
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# PPT 渲染依赖（后端用 node 调 tools/deck/build_deck.js）
FROM node:22-slim AS deck
WORKDIR /deck
COPY tools/deck/package.json tools/deck/package-lock.json ./
RUN npm ci --omit=dev

# 后端运行时
FROM python:3.14-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=prod \
    WEB_ALLOWED_HOSTS=localhost,127.0.0.1

# 生成 PPT 需要 node；其余语音识别是纯 Python（faster-whisper）。
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-web-lock.txt ./
RUN pip install --no-cache-dir -r requirements-web-lock.txt

COPY . .
COPY --from=web /web/dist ./frontend/dist
COPY --from=deck /deck/node_modules ./tools/deck/node_modules

EXPOSE 8000
CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
