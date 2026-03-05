"""
app.py: LangGraph 코딩 에이전트 FastAPI 서버

엔드포인트:
  GET  /api/health   - 헬스체크
  POST /api/analyze  - 에러 분석 및 patch 생성
  GET  /             - React 프론트엔드 정적 파일 서빙 (프로덕션)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# .env 자동 로드
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from graph import compile_graph, make_initial_state

app = FastAPI(
    title="LangGraph 코딩 에이전트",
    description="Python 에러 로그를 분석하고 수정 patch를 제안합니다.",
    version="1.0.0",
)

# ── CORS 설정 ────────────────────────────────────────────────────────────────
# 로컬 개발(Vite dev server) + 프로덕션(동일 오리진) 허용
_CORS_ORIGINS = [
    "http://localhost:5173",   # Vite dev
    "http://localhost:3000",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── 요청/응답 스키마 ─────────────────────────────────────────────────────────

class FileInput(BaseModel):
    path: str = Field(..., description="파일 경로 (예: app/main.py)")
    content: str = Field(..., description="파일 내용")


class AnalyzeRequest(BaseModel):
    user_request: str = Field(..., description="사용자 요청 텍스트")
    error_log: str = Field(..., description="에러 로그 / stack trace")
    files: list[FileInput] = Field(default=[], description="관련 파일 목록 (최대 3개)")
    max_retries: int = Field(default=2, ge=0, le=5, description="최대 재시도 횟수")


class SyntaxValidation(BaseModel):
    valid: Optional[bool]
    errors: list[str]


class AnalyzeResponse(BaseModel):
    root_cause: str
    patch_text: str
    syntax_validation: SyntaxValidation
    retry_count: int
    risks: list[str]
    next_steps: list[str]
    final_response: str
    error_analysis: Optional[dict] = None
    fix_plan: Optional[dict] = None


# ── 엔드포인트 ───────────────────────────────────────────────────────────────

@app.get("/api/health", tags=["system"])
def health_check():
    """서버 상태 확인."""
    return {"status": "ok", "service": "minho-agent"}


@app.post("/api/analyze", response_model=AnalyzeResponse, tags=["agent"])
def analyze(request: AnalyzeRequest):
    """
    에러 로그와 Python 파일을 분석해 수정 patch를 제안합니다.

    - OPENAI_API_KEY 환경 변수가 설정되어 있으면 실제 LLM을 사용합니다.
    - 없으면 stub 응답으로 흐름을 확인할 수 있습니다.
    """
    if not os.environ.get("OPENAI_API_KEY"):
        pass  # stub 모드로 진행

    try:
        app_graph = compile_graph()
        initial_state = make_initial_state(
            user_request=request.user_request,
            error_log=request.error_log,
            files=[{"path": f.path, "content": f.content} for f in request.files],
            max_retries=request.max_retries,
        )
        final_state = app_graph.invoke(initial_state)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"에이전트 실행 오류: {str(e)}")

    # 리스크/다음 단계 구성
    plan = final_state.get("fix_plan") or {}
    syntax_valid = final_state.get("syntax_valid")
    retry_count = final_state.get("retry_count", 0)
    max_retries = final_state.get("max_retries", 2)
    patch_text = final_state.get("patch_text", "")

    risks = _build_risks(plan, syntax_valid)
    next_steps = _build_next_steps(syntax_valid, patch_text, retry_count, max_retries)

    return AnalyzeResponse(
        root_cause=(final_state.get("error_analysis") or {}).get("probable_cause", ""),
        patch_text=patch_text,
        syntax_validation=SyntaxValidation(
            valid=syntax_valid,
            errors=final_state.get("validation_errors", []),
        ),
        retry_count=retry_count,
        risks=risks,
        next_steps=next_steps,
        final_response=final_state.get("final_response", ""),
        error_analysis=final_state.get("error_analysis"),
        fix_plan=final_state.get("fix_plan"),
    )


def _build_risks(plan: dict, syntax_valid: Optional[bool]) -> list[str]:
    risks = []
    risk_level = plan.get("risk_level", "unknown") if plan else "unknown"
    if risk_level == "high":
        risks.append("변경 범위가 크거나 영향이 큰 수정입니다. 충분한 테스트가 필요합니다.")
    elif risk_level == "medium":
        risks.append("중간 수준의 변경입니다. 관련 기능을 테스트해 주세요.")
    else:
        risks.append("변경 범위가 최소화되었습니다.")
    if syntax_valid is False:
        risks.append("문법 검증에 실패했습니다. patch를 직접 검토 후 적용해 주세요.")
    risks.append("이 patch는 제안일 뿐이며, 실제 동작은 반드시 수동으로 확인해 주세요.")
    return risks


def _build_next_steps(
    syntax_valid: Optional[bool],
    patch_text: str,
    retry_count: int,
    max_retries: int,
) -> list[str]:
    if syntax_valid is True and patch_text:
        return [
            "위 patch를 원본 파일에 수동으로 적용합니다.",
            "적용 후 관련 테스트를 실행해 동작을 확인합니다.",
            "필요하면 추가 엣지 케이스를 확인합니다.",
        ]
    elif syntax_valid is False and retry_count >= max_retries:
        return [
            "patch에 문법 오류가 있습니다. 오류 메시지를 참고해 수동으로 수정해 주세요.",
            "더 명확한 에러 정보나 전체 코드를 제공하면 재시도할 수 있습니다.",
        ]
    return ["에러 로그와 관련 파일을 더 상세히 제공하면 정확도가 높아집니다."]


# ── 정적 파일 서빙 (프로덕션) ────────────────────────────────────────────────
# React 빌드 결과물을 static/ 폴더에서 서빙
_STATIC_DIR = Path(__file__).parent / "static"

if _STATIC_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(_STATIC_DIR / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        """API 경로 외 모든 요청을 React index.html로 라우팅 (SPA)."""
        index = _STATIC_DIR / "index.html"
        if index.exists():
            return FileResponse(str(index))
        raise HTTPException(status_code=404, detail="프론트엔드 빌드 파일이 없습니다.")
