"""
main.py: LangGraph 코딩 에이전트 진입점

사용법:
  # 데모 실행 (.env 파일에 OPENAI_API_KEY 설정 후)
  python main.py --demo

  # 직접 입력
  python main.py \\
    --request "NameError 수정해줘" \\
    --error-log "NameError: name 'foo' is not defined" \\
    --file app/main.py

  # 환경 변수 직접 지정
  OPENAI_API_KEY=sk-... python main.py --demo
"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from pathlib import Path

# .env 파일 자동 로드 (python-dotenv가 없으면 조용히 건너뜀)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from graph import compile_graph, make_initial_state


# ── 데모 입력 예시 ──────────────────────────────────────────────────────────

DEMO_USER_REQUEST = "process_order 함수를 실행하면 NameError가 발생합니다. 원인을 분석하고 수정해 주세요."

DEMO_ERROR_LOG = textwrap.dedent("""\
    Traceback (most recent call last):
      File "app/main.py", line 15, in <module>
        result = process_order(sample_order)
      File "app/main.py", line 12, in process_order
        total = calculate_total(items)
    NameError: name 'calculate_total' is not defined
""")

DEMO_FILES = [
    {
        "path": "app/main.py",
        "content": textwrap.dedent("""\
            # app/main.py

            def process_order(order):
                items = order.get('items', [])
                total = calculate_total(items)
                return {
                    'order_id': order.get('id'),
                    'total': total,
                    'status': 'processed'
                }


            if __name__ == '__main__':
                sample_order = {
                    'id': 'ORD-001',
                    'items': [
                        {'name': 'apple', 'price': 1500, 'quantity': 3},
                        {'name': 'banana', 'price': 800, 'quantity': 5},
                    ]
                }
                result = process_order(sample_order)
                print(result)
        """),
    }
]


# ── 에이전트 실행 ────────────────────────────────────────────────────────────

def run_agent(
    user_request: str,
    error_log: str,
    files: list[dict],
    max_retries: int = 2,
    *,
    verbose: bool = True,
) -> dict:
    """
    코딩 에이전트를 실행하고 최종 상태를 반환합니다.

    Args:
        user_request: 사용자 요청 텍스트
        error_log: 에러 로그 (stack trace 포함)
        files: 관련 파일 목록 [{"path": str, "content": str}]
        max_retries: 문법 검증 실패 시 최대 재시도 횟수
        verbose: 중간 진행 상황 출력 여부

    Returns:
        최종 AgentState dict
    """
    app = compile_graph()
    initial_state = make_initial_state(
        user_request=user_request,
        error_log=error_log,
        files=files,
        max_retries=max_retries,
    )

    if verbose:
        print("\n" + "=" * 60)
        print("  LangGraph 코딩 에이전트 시작")
        print("=" * 60)
        print(f"  요청: {user_request[:80]}{'...' if len(user_request) > 80 else ''}")
        print(f"  파일: {[f['path'] for f in files]}")
        print(f"  최대 재시도: {max_retries}회")
        print("=" * 60 + "\n")

    final_state = app.invoke(initial_state)

    return final_state


def print_result(final_state: dict) -> None:
    """최종 상태에서 결과를 출력합니다."""
    print("\n" + final_state.get("final_response", "(결과 없음)"))

    # 구조화된 요약 (JSON)
    summary = {
        "root_cause": (final_state.get("error_analysis") or {}).get("probable_cause", ""),
        "patch_text": final_state.get("patch_text", ""),
        "syntax_validation": {
            "valid": final_state.get("syntax_valid"),
            "errors": final_state.get("validation_errors", []),
        },
        "retry_count": final_state.get("retry_count", 0),
        "risks": _extract_risks(final_state),
        "next_steps": _extract_next_steps(final_state),
    }

    print("\n" + "─" * 60)
    print("  구조화된 결과 (JSON)")
    print("─" * 60)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def _extract_risks(state: dict) -> list[str]:
    plan = state.get("fix_plan") or {}
    risks = []
    if plan.get("risk_level") == "high":
        risks.append("변경 범위가 크거나 영향이 큰 수정입니다.")
    if state.get("syntax_valid") is False:
        risks.append("문법 검증에 실패했습니다.")
    risks.append("이 patch는 제안일 뿐이며 수동으로 검토 후 적용해야 합니다.")
    return risks


def _extract_next_steps(state: dict) -> list[str]:
    if state.get("syntax_valid") is True:
        return [
            "patch를 원본 파일에 수동으로 적용하세요.",
            "적용 후 관련 테스트를 실행하세요.",
        ]
    return [
        "patch에 문법 오류가 있습니다. 수동으로 검토해 주세요.",
        "더 상세한 에러 정보를 제공하면 재시도할 수 있습니다.",
    ]


# ── CLI ─────────────────────────────────────────────────────────────────────

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="LangGraph 코딩 에이전트 - Python 에러 분석 및 수정안 제안",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            예시:
              python main.py --demo
              python main.py --request "에러 고쳐줘" --error-log "error.log" --file app/main.py
        """),
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="내장 데모 예시로 에이전트를 실행합니다",
    )
    parser.add_argument(
        "--request",
        type=str,
        default="",
        help="사용자 요청 텍스트",
    )
    parser.add_argument(
        "--error-log",
        type=str,
        default="",
        help="에러 로그 텍스트 또는 파일 경로",
    )
    parser.add_argument(
        "--file",
        action="append",
        dest="files",
        metavar="PATH",
        default=[],
        help="관련 Python 파일 경로 (여러 번 사용 가능)",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=2,
        help="문법 검증 실패 시 최대 재시도 횟수 (기본값: 2)",
    )
    parser.add_argument(
        "--json-only",
        action="store_true",
        help="최종 결과를 JSON으로만 출력합니다",
    )
    return parser


def _load_error_log(value: str) -> str:
    """값이 파일 경로이면 파일을 읽고, 아니면 문자열 그대로 반환합니다."""
    if value and Path(value).exists():
        return Path(value).read_text(encoding="utf-8")
    return value


def _load_files(paths: list[str]) -> list[dict]:
    """파일 경로 목록을 읽어 [{path, content}] 형식으로 반환합니다."""
    result = []
    for path in paths:
        p = Path(path)
        if not p.exists():
            print(f"[경고] 파일을 찾을 수 없습니다: {path}", file=sys.stderr)
            continue
        result.append({"path": str(p), "content": p.read_text(encoding="utf-8")})
    return result


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.demo:
        user_request = DEMO_USER_REQUEST
        error_log = DEMO_ERROR_LOG
        files = DEMO_FILES
    else:
        if not args.request and not args.error_log:
            parser.print_help()
            print("\n[오류] --demo 또는 --request/--error-log 옵션을 사용해 주세요.", file=sys.stderr)
            sys.exit(1)
        user_request = args.request
        error_log = _load_error_log(args.error_log)
        files = _load_files(args.files)

    final_state = run_agent(
        user_request=user_request,
        error_log=error_log,
        files=files,
        max_retries=args.max_retries,
        verbose=not args.json_only,
    )

    if args.json_only:
        summary = {
            "root_cause": (final_state.get("error_analysis") or {}).get("probable_cause", ""),
            "patch_text": final_state.get("patch_text", ""),
            "syntax_validation": {
                "valid": final_state.get("syntax_valid"),
                "errors": final_state.get("validation_errors", []),
            },
            "retry_count": final_state.get("retry_count", 0),
            "final_response": final_state.get("final_response", ""),
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print_result(final_state)


if __name__ == "__main__":
    main()
