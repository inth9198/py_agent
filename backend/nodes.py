"""
nodes.py: LangGraph 코딩 에이전트의 7개 노드 함수

각 노드는 AgentState를 받아 변경된 필드만 dict로 반환합니다.
LLM 호출은 call_llm()으로 추상화되어 있어, 실제 LLM 연결 시 해당 함수만 교체하면 됩니다.
"""

from __future__ import annotations

import difflib
import json
import logging
import os
import re
import textwrap
from typing import Any, Optional

from state import AgentState
from validators import mask_secrets, validate_patched_files, extract_patched_code_from_diff

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")


# ── LLM 인터페이스 (교체 포인트) ────────────────────────────────────────────

def call_llm(prompt: str, *, system: str = "") -> str:
    """
    LLM을 호출하는 추상화 함수입니다.

    현재는 환경 변수 OPENAI_API_KEY가 있으면 실제 OpenAI API를 사용하고,
    없으면 stub 응답을 반환합니다.

    실제 LLM 연결 시 이 함수 내부만 교체하면 됩니다.
    """
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if api_key:
        return _call_openai(prompt, system=system, api_key=api_key)
    else:
        logger.warning("OPENAI_API_KEY 없음 → stub LLM 응답 사용")
        return _stub_llm_response(prompt)


def _call_openai(prompt: str, *, system: str, api_key: str) -> str:
    """OpenAI Chat API 호출 (langchain-openai 사용)."""
    try:
        from langchain_openai import ChatOpenAI
        from langchain_core.messages import HumanMessage, SystemMessage

        llm = ChatOpenAI(model="gpt-4o-mini", api_key=api_key, temperature=0)
        messages = []
        if system:
            messages.append(SystemMessage(content=system))
        messages.append(HumanMessage(content=prompt))
        response = llm.invoke(messages)
        return response.content
    except ImportError:
        logger.error("langchain-openai 미설치 → stub 응답 사용")
        return _stub_llm_response(prompt)
    except Exception as e:
        logger.error(f"OpenAI API 호출 실패: {e}")
        return _stub_llm_response(prompt)


def _stub_llm_response(prompt: str) -> str:
    """LLM 없이 동작을 확인하기 위한 stub 응답."""
    # generate_patch 노드 감지: "unified diff" 키워드로 구분
    if "unified diff" in prompt:
        return textwrap.dedent("""\
            --- a/app/main.py
            +++ b/app/main.py
            @@ -1,5 +1,10 @@
             # app/main.py
             
            +def calculate_total(items):
            +    \"\"\"아이템 목록의 총합을 계산합니다.\"\"\"
            +    return sum(item.get('price', 0) * item.get('quantity', 1) for item in items)
            +
            +
             def process_order(order):
                 items = order.get('items', [])
                 total = calculate_total(items)
        """)
    # plan_fix 노드 감지: "수정 전략을 세워" 키워드로 구분
    elif "전략을 세워" in prompt or "수정 전략" in prompt:
        return json.dumps({
            "strategy": "calculate_total 함수를 app/main.py에 추가",
            "changes": [
                {
                    "file": "app/main.py",
                    "action": "add_function",
                    "description": "calculate_total(items) 함수 정의 추가",
                    "target_lines": None
                }
            ],
            "risk_level": "low",
            "scope": "minimal"
        }, ensure_ascii=False)
    # analyze_error 노드 감지: "에러 로그" 또는 "traceback" 키워드
    elif "에러 로그" in prompt or "traceback" in prompt.lower():
        return json.dumps({
            "exception_type": "NameError",
            "message": "name 'calculate_total' is not defined",
            "traceback_summary": "app/main.py line 12 in process_order",
            "probable_cause": "calculate_total 함수가 정의되지 않았거나 import되지 않음",
            "related_files": ["app/main.py"],
            "confidence": "high"
        }, ensure_ascii=False)
    else:
        return "처리 완료 (stub 응답)"


# ── 노드 함수 ────────────────────────────────────────────────────────────────

def intake_request(state: AgentState) -> dict:
    """
    입력: user_request, error_log, files
    출력: task_type, needs_more_context, missing_context_items 업데이트

    사용자 요청과 파일을 정리하고 작업 목적을 구조화합니다.
    입력 정보가 부족하면 needs_more_context=True로 설정합니다.
    """
    logger.info("── [1/7] intake_request: 입력 정리 중...")

    missing: list[str] = []

    if not state.get("user_request", "").strip():
        missing.append("user_request: 사용자 요청 텍스트가 없습니다.")

    if not state.get("error_log", "").strip():
        missing.append("error_log: 에러 로그가 없습니다. stack trace를 포함해 주세요.")

    if not state.get("files"):
        missing.append("files: 관련 Python 파일이 없습니다. 최소 1개 이상 제공해 주세요.")

    needs_more = len(missing) > 0

    # 민감 정보 마스킹 적용
    masked_error_log = mask_secrets(state.get("error_log", ""))
    masked_files = [
        {"path": f["path"], "content": mask_secrets(f["content"])}
        for f in state.get("files", [])
    ]

    if needs_more:
        logger.warning(f"입력 정보 부족: {missing}")
    else:
        logger.info(f"입력 정리 완료: 파일 {len(masked_files)}개, error_log {len(masked_error_log)}자")

    return {
        "task_type": "bugfix",
        "error_log": masked_error_log,
        "files": masked_files,
        "needs_more_context": needs_more,
        "missing_context_items": missing,
    }


def analyze_error(state: AgentState) -> dict:
    """
    입력: error_log, files
    출력: error_analysis 업데이트

    에러 로그를 분석하고 추정 원인 및 관련 코드 위치를 도출합니다.
    """
    logger.info("── [2/7] analyze_error: 에러 분석 중...")

    error_log = state.get("error_log", "")
    files = state.get("files", [])

    file_contents_summary = "\n".join(
        f"=== {f['path']} ===\n{f['content'][:1500]}"
        for f in files[:3]
    )

    prompt = f"""다음 Python 에러 로그와 코드를 분석해 주세요.

## 에러 로그
{error_log}

## 관련 파일
{file_contents_summary}

다음 JSON 형식으로만 응답해 주세요 (다른 텍스트 없이):
{{
  "exception_type": "에러 타입 (예: NameError)",
  "message": "에러 메시지",
  "traceback_summary": "핵심 traceback 요약",
  "probable_cause": "추정 원인 설명",
  "related_files": ["관련 파일 경로"],
  "confidence": "high|medium|low"
}}"""

    system = "당신은 Python 에러를 분석하는 전문 엔지니어입니다. JSON만 출력하세요."
    raw = call_llm(prompt, system=system)

    # JSON 파싱 시도
    analysis = _safe_parse_json(raw, fallback={
        "exception_type": "Unknown",
        "message": error_log[:200],
        "traceback_summary": "",
        "probable_cause": raw[:500],
        "related_files": [f["path"] for f in files],
        "confidence": "low"
    })

    logger.info(f"에러 분석 완료: {analysis.get('exception_type')} / 신뢰도: {analysis.get('confidence')}")
    return {"error_analysis": analysis}


def plan_fix(state: AgentState) -> dict:
    """
    입력: error_analysis, files
    출력: fix_plan 업데이트

    에러 분석 결과를 바탕으로 최소 범위 수정 전략을 생성합니다.
    """
    logger.info("── [3/7] plan_fix: 수정 전략 수립 중...")

    analysis = state.get("error_analysis", {})
    files = state.get("files", [])
    user_request = state.get("user_request", "")

    file_contents = "\n".join(
        f"=== {f['path']} ===\n{f['content']}"
        for f in files[:3]
    )

    prompt = f"""다음 에러 분석 결과를 바탕으로 최소 범위 수정 전략을 세워 주세요.

## 사용자 요청
{user_request}

## 에러 분석 결과
{json.dumps(analysis, ensure_ascii=False, indent=2)}

## 관련 코드
{file_contents[:3000]}

변경 범위를 최소화하는 원칙을 지켜 다음 JSON 형식으로만 응답하세요:
{{
  "strategy": "전략 설명",
  "changes": [
    {{
      "file": "파일 경로",
      "action": "add_function|fix_bug|add_import|modify_code",
      "description": "변경 내용 설명",
      "target_lines": "변경 대상 라인 범위 (예: 10-15, 없으면 null)"
    }}
  ],
  "risk_level": "low|medium|high",
  "scope": "minimal|moderate|large"
}}"""

    system = "당신은 Python 코드 수정 전략을 세우는 전문 엔지니어입니다. 변경 범위를 최소화하세요. JSON만 출력하세요."
    raw = call_llm(prompt, system=system)

    plan = _safe_parse_json(raw, fallback={
        "strategy": raw[:500],
        "changes": [],
        "risk_level": "medium",
        "scope": "unknown"
    })

    logger.info(f"수정 전략 완료: 변경 {len(plan.get('changes', []))}개, 리스크: {plan.get('risk_level')}")
    return {"fix_plan": plan}


def generate_patch(state: AgentState) -> dict:
    """
    입력: fix_plan, files, error_analysis, retry_count
    출력: patch_text, patched_files 업데이트

    수정 전략에 따라 unified diff 형식의 patch를 생성하고
    수정된 코드를 메모리에 저장합니다.
    """
    retry = state.get("retry_count", 0)
    logger.info(f"── [4/7] generate_patch: patch 생성 중... (시도 {retry + 1}회)")

    plan = state.get("fix_plan", {})
    files = state.get("files", [])
    analysis = state.get("error_analysis", {})
    failure_type = state.get("failure_type", "")

    # 재시도 시 실패 정보를 프롬프트에 포함
    retry_hint = ""
    if retry > 0:
        validation_errors = state.get("validation_errors", [])
        retry_hint = f"""
## 이전 시도 실패 정보 (재시도 {retry}회차)
실패 유형: {failure_type}
검증 오류:
{chr(10).join(validation_errors)}

위 오류를 반드시 수정해 주세요.
"""

    file_contents = "\n".join(
        f"=== {f['path']} ===\n{f['content']}"
        for f in files[:3]
    )

    prompt = f"""다음 수정 전략과 코드를 바탕으로 unified diff 형식의 patch를 생성해 주세요.
{retry_hint}
## 수정 전략
{json.dumps(plan, ensure_ascii=False, indent=2)}

## 에러 분석
{json.dumps(analysis, ensure_ascii=False, indent=2)}

## 원본 코드
{file_contents[:3000]}

반드시 unified diff 형식으로만 출력하세요. 다른 설명 텍스트는 포함하지 마세요.
예시:
--- a/파일경로
+++ b/파일경로
@@ -시작,줄수 +시작,줄수 @@
 컨텍스트 라인
-삭제할 라인
+추가할 라인
 컨텍스트 라인"""

    system = "당신은 Python 코드 patch를 생성하는 전문 엔지니어입니다. 반드시 valid한 unified diff 형식으로만 출력하세요."
    raw_patch = call_llm(prompt, system=system)

    # patch 텍스트에서 diff 블록만 추출
    patch_text = _extract_diff_block(raw_patch)

    # 수정된 파일 생성 (메모리상)
    patched_files = _apply_patch_to_files(files, patch_text)

    logger.info(f"patch 생성 완료: {len(patch_text)}자, 수정 파일 {len(patched_files)}개")
    return {
        "patch_text": patch_text,
        "patched_files": patched_files,
    }


def validate_syntax(state: AgentState) -> dict:
    """
    입력: patched_files
    출력: syntax_valid, validation_errors 업데이트

    수정된 코드 파일들의 Python 문법을 ast.parse로 검사합니다.
    """
    logger.info("── [5/7] validate_syntax: 문법 검증 중...")

    patched_files = state.get("patched_files", [])

    if not patched_files:
        logger.warning("수정된 파일이 없어 문법 검증 생략")
        return {
            "syntax_valid": False,
            "validation_errors": ["수정된 파일이 없습니다. patch 생성에 실패했을 수 있습니다."],
        }

    is_valid, errors = validate_patched_files(patched_files)

    if is_valid:
        logger.info("문법 검증 성공")
    else:
        logger.warning(f"문법 검증 실패: {errors}")

    return {
        "syntax_valid": is_valid,
        "validation_errors": errors,
    }


def analyze_failure(state: AgentState) -> dict:
    """
    입력: validation_errors, retry_count, patched_files
    출력: failure_type, retry_count 증가

    문법 검증 실패 원인을 분석하고 재시도 횟수를 증가시킵니다.
    """
    retry = state.get("retry_count", 0)
    logger.info(f"── [6/7] analyze_failure: 실패 분석 중... (현재 재시도 {retry}회)")

    errors = state.get("validation_errors", [])
    patch_text = state.get("patch_text", "")

    # 실패 유형 분류
    failure_type = _classify_failure(errors, patch_text)

    new_retry = retry + 1
    logger.info(f"실패 유형: {failure_type}, 재시도 횟수: {retry} → {new_retry}")

    return {
        "failure_type": failure_type,
        "retry_count": new_retry,
    }


def finalize_response(state: AgentState) -> dict:
    """
    입력: 모든 상태 필드
    출력: final_response 업데이트

    최종 결과를 정리하고 사람이 읽을 수 있는 요약을 생성합니다.
    추가 정보가 필요한 경우 요청 메시지를 포함합니다.
    """
    logger.info("── [7/7] finalize_response: 최종 결과 정리 중...")

    needs_more = state.get("needs_more_context", False)
    missing = state.get("missing_context_items", [])
    syntax_valid = state.get("syntax_valid")
    retry_count = state.get("retry_count", 0)
    max_retries = state.get("max_retries", 2)
    analysis = state.get("error_analysis", {})
    plan = state.get("fix_plan", {})
    patch_text = state.get("patch_text", "")
    validation_errors = state.get("validation_errors", [])
    failure_type = state.get("failure_type", "")

    # ── 입력 부족 케이스 ──────────────────────────────────────────────────
    if needs_more:
        response = _build_missing_context_response(missing)
        logger.info("결과: 추가 정보 요청")
        return {"final_response": response}

    # ── 성공/실패 최종 응답 ───────────────────────────────────────────────
    response_parts: list[str] = []

    response_parts.append("=" * 60)
    response_parts.append("  LangGraph 코딩 에이전트 분석 결과")
    response_parts.append("=" * 60)

    # 에러 원인 분석
    response_parts.append("\n## 에러 원인 분석")
    if analysis:
        response_parts.append(f"- 에러 타입: {analysis.get('exception_type', 'Unknown')}")
        response_parts.append(f"- 메시지: {analysis.get('message', '')}")
        response_parts.append(f"- 추정 원인: {analysis.get('probable_cause', '')}")
        response_parts.append(f"- 관련 파일: {', '.join(analysis.get('related_files', []))}")
        response_parts.append(f"- 분석 신뢰도: {analysis.get('confidence', 'unknown')}")

    # 수정 전략
    response_parts.append("\n## 수정 전략")
    if plan:
        response_parts.append(f"- 전략: {plan.get('strategy', '')}")
        response_parts.append(f"- 리스크 수준: {plan.get('risk_level', 'unknown')}")
        response_parts.append(f"- 변경 범위: {plan.get('scope', 'unknown')}")
        for change in plan.get("changes", []):
            response_parts.append(f"  * [{change.get('action')}] {change.get('file')}: {change.get('description')}")

    # Patch
    response_parts.append("\n## 수정 Patch (unified diff)")
    if patch_text:
        response_parts.append("```diff")
        response_parts.append(patch_text)
        response_parts.append("```")
    else:
        response_parts.append("(patch를 생성하지 못했습니다)")

    # 문법 검증 결과
    response_parts.append("\n## 문법 검증 결과")
    if syntax_valid is True:
        response_parts.append("✓ 문법 검증 성공: 수정된 코드는 Python 문법상 유효합니다.")
    elif syntax_valid is False:
        if retry_count >= max_retries:
            response_parts.append(f"✗ 문법 검증 실패 (최대 재시도 {max_retries}회 초과)")
        else:
            response_parts.append("✗ 문법 검증 실패")
        if validation_errors:
            response_parts.append("  오류 내용:")
            for err in validation_errors:
                response_parts.append(f"    - {err}")
        if failure_type:
            response_parts.append(f"  실패 유형: {failure_type}")
    else:
        response_parts.append("- 문법 검증이 수행되지 않았습니다.")

    # 리스크 및 다음 행동
    response_parts.append("\n## 리스크 및 주의사항")
    risks = _build_risks(plan, syntax_valid)
    for risk in risks:
        response_parts.append(f"- {risk}")

    response_parts.append("\n## 다음 행동 제안")
    next_steps = _build_next_steps(syntax_valid, patch_text, retry_count, max_retries)
    for i, step in enumerate(next_steps, 1):
        response_parts.append(f"{i}. {step}")

    response_parts.append("\n" + "=" * 60)
    response_parts.append("  ※ 이 에이전트는 수정안만 제안하며, 파일을 자동으로 변경하지 않습니다.")
    response_parts.append("=" * 60)

    final = "\n".join(response_parts)
    logger.info("최종 결과 생성 완료")
    return {"final_response": final}


# ── 내부 헬퍼 함수 ──────────────────────────────────────────────────────────

def _safe_parse_json(text: str, fallback: dict) -> dict:
    """LLM 응답에서 JSON을 파싱합니다. 실패 시 fallback을 반환합니다."""
    # 코드 펜스 제거
    text = re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("`").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 중괄호 블록 추출 시도
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
    return fallback


def _extract_diff_block(text: str) -> str:
    """텍스트에서 unified diff 블록만 추출합니다."""
    # 코드 펜스 내부 추출
    fence_match = re.search(r"```(?:diff)?\s*\n(.*?)```", text, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()

    # --- / +++ 로 시작하는 블록 추출
    lines = text.splitlines()
    diff_lines: list[str] = []
    in_diff = False
    for line in lines:
        if line.startswith("--- ") or line.startswith("+++ ") or line.startswith("@@ "):
            in_diff = True
        if in_diff:
            diff_lines.append(line)

    return "\n".join(diff_lines) if diff_lines else text.strip()


def _apply_patch_to_files(
    files: list[dict],
    patch_text: str,
) -> list[dict]:
    """
    patch 텍스트를 파싱하여 대상 파일에 적용한 결과를 반환합니다.
    적용 실패 시 원본 내용을 유지합니다.
    """
    if not patch_text:
        return []

    patched: list[dict] = []

    # diff 에서 파일별 블록 분리
    file_blocks = _split_diff_by_file(patch_text)

    # 파일별 적용
    applied_paths: set[str] = set()
    for file_path, diff_block in file_blocks.items():
        original = _find_file_content(files, file_path)
        if original is None:
            # 파일이 없으면 새 파일 생성 (+ 라인만 추출)
            new_content = _extract_added_lines(diff_block)
            original = ""
        else:
            from validators import extract_patched_code_from_diff
            result = extract_patched_code_from_diff(original, diff_block)
            new_content = result if result is not None else original

        patched.append({
            "path": file_path,
            "original_content": original,
            "patched_content": new_content,
        })
        applied_paths.add(file_path)

    # patch에 명시되지 않은 파일은 변경 없이 포함 (검증 대상에서 제외하기 위해 생략 가능)
    return patched


def _split_diff_by_file(patch_text: str) -> dict[str, str]:
    """unified diff 텍스트를 파일별 블록으로 분리합니다."""
    blocks: dict[str, str] = {}
    current_file: Optional[str] = None
    current_lines: list[str] = []

    for line in patch_text.splitlines(keepends=True):
        if line.startswith("--- "):
            if current_file and current_lines:
                blocks[current_file] = "".join(current_lines)
            current_lines = [line]
        elif line.startswith("+++ ") and current_lines:
            # +++ 에서 파일명 추출 (a/, b/ 접두사 제거)
            path = line[4:].strip()
            path = re.sub(r"^[ab]/", "", path)
            current_file = path
            current_lines.append(line)
        else:
            current_lines.append(line)

    if current_file and current_lines:
        blocks[current_file] = "".join(current_lines)

    return blocks


def _find_file_content(files: list[dict], path: str) -> Optional[str]:
    """파일 목록에서 경로에 해당하는 내용을 찾습니다."""
    for f in files:
        if f["path"] == path or f["path"].endswith(path) or path.endswith(f["path"]):
            return f["content"]
    return None


def _extract_added_lines(diff_block: str) -> str:
    """diff 블록에서 추가된 라인(+)만 추출합니다."""
    lines = []
    for line in diff_block.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            lines.append(line[1:])
    return "\n".join(lines)


def _classify_failure(errors: list[str], patch_text: str) -> str:
    """검증 실패 유형을 분류합니다."""
    error_text = " ".join(errors).lower()
    if "syntaxerror" in error_text:
        return "syntax_error"
    if "indentationerror" in error_text:
        return "indentation_error"
    if "비어 있" in error_text or "empty" in error_text:
        return "empty_patch"
    if not patch_text or not patch_text.strip():
        return "empty_patch"
    return "parse_error"


def _build_missing_context_response(missing: list[str]) -> str:
    lines = [
        "=" * 60,
        "  추가 정보가 필요합니다",
        "=" * 60,
        "",
        "에이전트가 분석을 진행하려면 다음 정보가 필요합니다:",
        "",
    ]
    for item in missing:
        lines.append(f"  - {item}")
    lines += [
        "",
        "위 정보를 제공해 주시면 에러 분석 및 수정안을 생성해 드립니다.",
        "=" * 60,
    ]
    return "\n".join(lines)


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
    steps = []
    if syntax_valid is True and patch_text:
        steps.append("위 patch를 원본 파일에 수동으로 적용합니다.")
        steps.append("적용 후 관련 테스트를 실행해 동작을 확인합니다.")
        steps.append("필요하면 추가 엣지 케이스를 확인합니다.")
    elif syntax_valid is False and retry_count >= max_retries:
        steps.append("patch에 문법 오류가 있습니다. 오류 메시지를 참고해 수동으로 수정해 주세요.")
        steps.append("수정 후 `python -c \"import ast; ast.parse(open('파일').read())\"` 로 검증하세요.")
        steps.append("더 명확한 에러 정보나 전체 코드를 제공하면 재시도할 수 있습니다.")
    else:
        steps.append("에러 로그와 관련 파일을 더 상세히 제공하면 정확도가 높아집니다.")
    return steps
