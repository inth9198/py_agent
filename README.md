# LangGraph 코딩 에이전트

Python 에러 로그와 관련 파일을 입력받아 원인 분석 → patch 생성 → 문법 검증 → 결과 요약을 수행하는 LangGraph 기반 코딩 에이전트입니다.

> 자동 파일 수정 없이 **수정안 제안만** 수행합니다.

---

## 전체 구조

```
minho-agent/
├── backend/
│   ├── app.py           FastAPI 서버 (API + 정적 파일 서빙)
│   ├── graph.py         LangGraph 그래프 조립
│   ├── nodes.py         에이전트 노드 7개 + call_llm 추상화
│   ├── state.py         AgentState TypedDict
│   ├── validators.py    문법 검증 + secret 마스킹
│   ├── main.py          CLI 진입점 (기존 유지)
│   ├── requirements.txt
│   ├── Dockerfile.dev   로컬 개발용
│   └── .env             (직접 생성, git 제외)
│
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── api.ts
│   │   └── components/
│   │       ├── RequestForm.tsx
│   │       └── ResultPanel.tsx
│   ├── Dockerfile.dev   로컬 개발용
│   └── vite.config.ts
│
├── Dockerfile           멀티스테이지 (프로덕션/Render용)
├── docker-compose.yml   로컬 개발용
├── render.yaml          Render.com 배포 설정
└── .env                 OPENAI_API_KEY (git 제외)
```

---

## 에이전트 흐름

```
입력 (user_request + error_log + files)
  → intake_request → analyze_error → plan_fix → generate_patch
    → validate_syntax
        ├─ 성공 → finalize_response
        ├─ 실패 + 재시도 가능 → analyze_failure → generate_patch (루프)
        └─ 재시도 초과 → finalize_response (실패 요약)
```

---

## 환경변수 설정

루트에 `.env` 파일 생성:

```bash
cp .env.example .env
# .env 파일에서 OPENAI_API_KEY 입력
```

---

## 실행 방법

### 방법 1: 로컬 직접 실행 (CLI)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 데모 실행
python main.py --demo

# 직접 입력
python main.py --request "에러 고쳐줘" --error-log "..." --file app/main.py
```

### 방법 2: Docker Compose (로컬 개발 — 백엔드 + 프론트엔드)

```bash
docker compose up --build
```

- 프론트엔드: http://localhost:5173
- 백엔드 API: http://localhost:8000/api
- API 문서: http://localhost:8000/docs

코드 변경 시 백엔드는 `--reload`, 프론트엔드는 HMR로 자동 반영됩니다.

### 방법 3: 프로덕션 단일 컨테이너

```bash
docker build -t minho-agent .
docker run -p 8000:8000 -e OPENAI_API_KEY=sk-... minho-agent
```

브라우저에서 http://localhost:8000 접속

---

## Render.com 배포

1. 이 저장소를 GitHub에 push

2. [Render 대시보드](https://dashboard.render.com) → **New** → **Web Service**

3. GitHub 저장소 연결 → Render가 `render.yaml` 자동 감지

4. **Environment Variables** 섹션에서 `OPENAI_API_KEY` 입력

5. **Deploy** 클릭 → 빌드 완료 후 URL 발급

> 무료 플랜은 일정 시간 미사용 시 슬립 상태가 되어 첫 요청이 느릴 수 있습니다.

---

## API 명세

### `POST /api/analyze`

**요청:**
```json
{
  "user_request": "에러 수정해 줘",
  "error_log": "NameError: name 'foo' is not defined\n  ...",
  "files": [
    { "path": "app/main.py", "content": "def bar():\n    foo()" }
  ],
  "max_retries": 2
}
```

**응답:**
```json
{
  "root_cause": "foo 함수가 정의되지 않았거나 import되지 않음",
  "patch_text": "--- a/app/main.py\n+++ b/app/main.py\n...",
  "syntax_validation": { "valid": true, "errors": [] },
  "retry_count": 0,
  "risks": ["..."],
  "next_steps": ["..."],
  "final_response": "..."
}
```

### `GET /api/health`

```json
{ "status": "ok", "service": "minho-agent" }
```

---

## LLM 연결

`backend/nodes.py`의 `call_llm()` 함수가 교체 포인트입니다.

- `OPENAI_API_KEY` 설정 시: `gpt-4o-mini` 실제 호출
- 미설정 시: stub 응답으로 전체 흐름 확인 가능

---

## 안전 제약

- 자동 파일 쓰기 금지 (수정안만 제안)
- shell 명령 실행 금지
- API키, 토큰, 패스워드 자동 마스킹
- 변경 범위 최소화 원칙
