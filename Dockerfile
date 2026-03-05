# ── Stage 1: React 프론트엔드 빌드 ─────────────────────────────────────────
FROM node:20-alpine AS frontend-builder

WORKDIR /app/frontend

# 의존성 먼저 복사 (캐시 활용)
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci

# 소스 복사 후 빌드
COPY frontend/ .
RUN npm run build


# ── Stage 2: Python FastAPI 서버 ─────────────────────────────────────────────
FROM python:3.11-slim AS runtime

WORKDIR /app

# 시스템 패키지 최소화
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Python 의존성 설치
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 백엔드 소스 복사
COPY backend/ .

# React 빌드 결과물을 static/ 폴더로 복사
# app.py에서 static/ 폴더를 찾아 정적 파일을 서빙함
COPY --from=frontend-builder /app/frontend/dist ./static

# 포트 노출
EXPOSE 8000

# 프로덕션 실행
# PORT 환경 변수는 Render에서 자동으로 주입됨
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000}"]
