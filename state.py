"""
AgentState: LangGraph 코딩 에이전트의 전체 상태를 정의합니다.

분기 기준 필드는 bool/int/enum으로 유지해 조건부 엣지에서 명확하게 사용합니다.
"""

from __future__ import annotations

from typing import Any, Optional
from typing_extensions import TypedDict


class FileEntry(TypedDict):
    """단일 파일 정보."""
    path: str
    content: str


class PatchedFileEntry(TypedDict):
    """수정된 파일 정보 (메모리상, 디스크에 저장하지 않음)."""
    path: str
    original_content: str
    patched_content: str


class AgentState(TypedDict):
    # ── 입력 ──────────────────────────────────────────────────────────────────
    user_request: str                        # 사용자 요청 텍스트
    error_log: str                           # 에러 로그 / stack trace
    files: list[FileEntry]                   # 관련 파일 목록 [{path, content}]

    # ── 작업 메타 ─────────────────────────────────────────────────────────────
    task_type: str                           # 현재는 "bugfix" 고정

    # ── 분석 결과 ─────────────────────────────────────────────────────────────
    error_analysis: Optional[dict[str, Any]]  # 에러 원인 분석 구조체
    fix_plan: Optional[dict[str, Any]]        # 수정 전략 구조체

    # ── patch 결과 ────────────────────────────────────────────────────────────
    patch_text: str                           # unified diff 형식 patch 텍스트
    patched_files: list[PatchedFileEntry]     # 수정된 파일들 (메모리상)

    # ── 검증 결과 ─────────────────────────────────────────────────────────────
    syntax_valid: Optional[bool]              # None: 미검증, True: 성공, False: 실패
    validation_errors: list[str]              # 검증 실패 시 에러 메시지 목록

    # ── 재시도 제어 ───────────────────────────────────────────────────────────
    retry_count: int                          # 현재 재시도 횟수
    max_retries: int                          # 최대 재시도 횟수

    # ── 실패 분석 ─────────────────────────────────────────────────────────────
    failure_type: Optional[str]               # "syntax_error" | "llm_error" | "parse_error" 등

    # ── 추가 컨텍스트 필요 여부 ───────────────────────────────────────────────
    needs_more_context: bool                  # 입력 정보가 부족한지 여부
    missing_context_items: list[str]          # 부족한 정보 목록

    # ── 최종 출력 ─────────────────────────────────────────────────────────────
    final_response: str                       # 사람이 읽을 수 있는 최종 결과 요약
