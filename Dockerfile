# syntax=docker/dockerfile:1
# 前端构建
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 后端运行时
FROM python:3.14-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=prod \
    WEB_ALLOWED_HOSTS=localhost,127.0.0.1

COPY requirements-web-lock.txt ./
RUN pip install --no-cache-dir -r requirements-web-lock.txt

COPY . .
COPY --from=web /web/dist ./frontend/dist

EXPOSE 8000
CMD ["uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
