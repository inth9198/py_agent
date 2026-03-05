# Memory Bank - minho-agent

## 프로젝트 개요

LangGraph 기반 Python 코딩 에이전트 (웹서비스 버전)

- 에러 로그 + Python 파일 입력 → 원인 분석 → patch 생성 → 문법 검증 → 결과 요약
- FastAPI 백엔드 + React 프론트엔드 + Docker + Render.com 배포

---

## 최종 파일 구조

```
minho-agent/
├── backend/
│   ├── app.py           FastAPI 서버 (POST /api/analyze, GET /api/health, 정적파일 서빙)
│   ├── graph.py         LangGraph 그래프 조립 + 조건부 엣지
│   ├── nodes.py         에이전트 노드 7개 + call_llm 추상화 (stub/OpenAI)
│   ├── state.py         AgentState TypedDict
│   ├── validators.py    ast.parse 문법검증 + secret 마스킹
│   ├── main.py          CLI 진입점 (기존 유지)
│   ├── requirements.txt
│   └── Dockerfile.dev   docker-compose 개발용
│
├── frontend/
│   ├── src/
│   │   ├── App.tsx      2-컬럼 레이아웃
│   │   ├── api.ts       fetch 래퍼
│   │   └── components/
│   │       ├── RequestForm.tsx   입력 폼 (요청/에러로그/파일 최대3개)
│   │       └── ResultPanel.tsx  결과 표시 (diff 색상, 검증 배지)
│   ├── Dockerfile.dev   docker-compose 개발용
│   └── vite.config.ts  /api → backend:8000 프록시
│
├── Dockerfile           멀티스테이지 (프로덕션/Render)
├── docker-compose.yml   로컬 개발 (backend:8000 + frontend:5173)
├── render.yaml          Render.com Web Service 설정
├── .env                 OPENAI_API_KEY
└── .dockerignore
```

---

## 에이전트 흐름

```
START → intake_request
  ├─ (입력 부족) → finalize_response → END
  └─ → analyze_error → plan_fix → generate_patch → validate_syntax
       ├─ (성공) → finalize_response → END
       ├─ (실패 + retry 가능) → analyze_failure → generate_patch (루프)
       └─ (재시도 초과) → finalize_response → END
```

---

## API

| 메서드 | 경로 | 설명 |
|--------|------|------|
| GET | /api/health | 헬스체크 |
| POST | /api/analyze | 에러 분석 + patch 생성 |

---

## 실행 방법

```bash
# 로컬 CLI (기존)
cd backend && python main.py --demo

# Docker Compose (개발)
docker compose up --build
# 프론트엔드: localhost:5173
# 백엔드: localhost:8000

# 프로덕션 단일 컨테이너
docker build -t minho-agent . && docker run -p 8000:8000 -e OPENAI_API_KEY=... minho-agent
# http://localhost:8000
```

---

## Render 배포

1. GitHub push
2. Render New Web Service → 저장소 연결
3. render.yaml 자동 감지 → OPENAI_API_KEY 환경변수 입력
4. Deploy

---

## LLM 교체 포인트

`backend/nodes.py`의 `call_llm()` 함수 내부만 수정하면 됨

---

## 이력

- 2026-03-05: 1차 MVP (CLI) 구현
- 2026-03-05: 웹서비스 전환 (FastAPI + React + Docker + Render)
