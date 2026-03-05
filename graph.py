"""
graph.py: LangGraph 코딩 에이전트 그래프 조립

조건부 엣지:
- intake_request 후: needs_more_context → finalize_response (즉시 종료)
- validate_syntax 후: syntax_valid + retry_count → finalize_response / analyze_failure
"""

from __future__ import annotations

import logging
from typing import Literal

from langgraph.graph import END, START, StateGraph

from nodes import (
    analyze_error,
    analyze_failure,
    finalize_response,
    generate_patch,
    intake_request,
    plan_fix,
    validate_syntax,
)
from state import AgentState

logger = logging.getLogger(__name__)


# ── 조건부 엣지 함수 ────────────────────────────────────────────────────────

def route_after_intake(
    state: AgentState,
) -> Literal["analyze_error", "finalize_response"]:
    """
    intake_request 이후 라우팅.
    입력 정보가 부족하면 바로 finalize_response로 이동합니다.
    """
    if state.get("needs_more_context", False):
        logger.info("→ 입력 부족: finalize_response로 라우팅")
        return "finalize_response"
    logger.info("→ analyze_error로 라우팅")
    return "analyze_error"


def route_after_validation(
    state: AgentState,
) -> Literal["finalize_response", "analyze_failure"]:
    """
    validate_syntax 이후 라우팅.

    - 문법 검증 성공 → finalize_response
    - 문법 검증 실패 + 재시도 가능 → analyze_failure (→ generate_patch 재시도)
    - 문법 검증 실패 + 재시도 초과 → finalize_response (실패 사유 포함)
    """
    syntax_valid = state.get("syntax_valid")
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 2)

    if syntax_valid is True:
        logger.info("→ 문법 검증 성공: finalize_response로 라우팅")
        return "finalize_response"

    if retry_count < max_retries:
        logger.info(f"→ 문법 검증 실패 (재시도 {retry_count}/{max_retries}): analyze_failure로 라우팅")
        return "analyze_failure"

    logger.info(f"→ 최대 재시도 초과 ({retry_count}/{max_retries}): finalize_response로 라우팅")
    return "finalize_response"


# ── 그래프 조립 ─────────────────────────────────────────────────────────────

def build_graph() -> StateGraph:
    """
    코딩 에이전트 LangGraph 그래프를 조립하여 반환합니다.

    흐름:
    START
      → intake_request
        ├─ (입력 부족) → finalize_response → END
        └─ (정상) → analyze_error
                      → plan_fix
                        → generate_patch
                          → validate_syntax
                            ├─ (성공) → finalize_response → END
                            ├─ (실패 + retry 가능) → analyze_failure → generate_patch (루프)
                            └─ (실패 + retry 초과) → finalize_response → END
    """
    graph = StateGraph(AgentState)

    # ── 노드 등록 ──────────────────────────────────────────────────────────
    graph.add_node("intake_request", intake_request)
    graph.add_node("analyze_error", analyze_error)
    graph.add_node("plan_fix", plan_fix)
    graph.add_node("generate_patch", generate_patch)
    graph.add_node("validate_syntax", validate_syntax)
    graph.add_node("analyze_failure", analyze_failure)
    graph.add_node("finalize_response", finalize_response)

    # ── 엣지 연결 ──────────────────────────────────────────────────────────
    graph.add_edge(START, "intake_request")

    # intake_request → 조건 분기
    graph.add_conditional_edges(
        "intake_request",
        route_after_intake,
        {
            "analyze_error": "analyze_error",
            "finalize_response": "finalize_response",
        },
    )

    # 선형 흐름
    graph.add_edge("analyze_error", "plan_fix")
    graph.add_edge("plan_fix", "generate_patch")
    graph.add_edge("generate_patch", "validate_syntax")

    # validate_syntax → 조건 분기
    graph.add_conditional_edges(
        "validate_syntax",
        route_after_validation,
        {
            "finalize_response": "finalize_response",
            "analyze_failure": "analyze_failure",
        },
    )

    # 재시도 루프: analyze_failure → generate_patch
    graph.add_edge("analyze_failure", "generate_patch")

    # 종료
    graph.add_edge("finalize_response", END)

    return graph


def compile_graph():
    """그래프를 컴파일하여 실행 가능한 CompiledGraph를 반환합니다."""
    graph = build_graph()
    return graph.compile()


# ── 기본 초기 상태 ──────────────────────────────────────────────────────────

def make_initial_state(
    user_request: str,
    error_log: str,
    files: list[dict],
    max_retries: int = 2,
) -> AgentState:
    """에이전트 실행을 위한 초기 상태를 생성합니다."""
    return AgentState(
        user_request=user_request,
        error_log=error_log,
        files=files,
        task_type="bugfix",
        error_analysis=None,
        fix_plan=None,
        patch_text="",
        patched_files=[],
        syntax_valid=None,
        validation_errors=[],
        retry_count=0,
        max_retries=max_retries,
        failure_type=None,
        needs_more_context=False,
        missing_context_items=[],
        final_response="",
    )
