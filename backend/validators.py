"""
validators.py: 코드 검증 유틸리티

- Python 문법 검증 (ast.parse 기반)
- 민감 정보(secret/token) 마스킹
"""

from __future__ import annotations

import ast
import re
from typing import Optional


# ── 민감 정보 패턴 ──────────────────────────────────────────────────────────

_SECRET_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r'(?i)(api[_-]?key\s*=\s*["\'])([A-Za-z0-9_\-]{10,})(["\'])'), r'\1***MASKED***\3'),
    (re.compile(r'(?i)(secret[_-]?key\s*=\s*["\'])([A-Za-z0-9_\-]{10,})(["\'])'), r'\1***MASKED***\3'),
    (re.compile(r'(?i)(token\s*=\s*["\'])([A-Za-z0-9_\-\.]{10,})(["\'])'), r'\1***MASKED***\3'),
    (re.compile(r'(?i)(password\s*=\s*["\'])([^"\']{4,})(["\'])'), r'\1***MASKED***\3'),
    # Bearer 토큰
    (re.compile(r'(Bearer\s+)([A-Za-z0-9\-._~+/]{10,}=*)'), r'\1***MASKED***'),
    # AWS 스타일 키
    (re.compile(r'\b(AKIA[0-9A-Z]{16})\b'), '***AWS_KEY_MASKED***'),
]


def mask_secrets(text: str) -> str:
    """텍스트에서 민감 정보 패턴을 마스킹 처리해 반환합니다."""
    result = text
    for pattern, replacement in _SECRET_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


# ── Python 문법 검증 ────────────────────────────────────────────────────────

def validate_python_syntax(code: str, filename: str = "<string>") -> tuple[bool, list[str]]:
    """
    Python 코드의 문법 유효성을 ast.parse로 검사합니다.

    Returns:
        (is_valid, error_messages)
        - is_valid: True이면 문법 정상
        - error_messages: 오류가 있을 경우 구조화된 메시지 목록
    """
    if not code or not code.strip():
        return False, ["코드가 비어 있습니다."]

    try:
        ast.parse(code, filename=filename)
        return True, []
    except SyntaxError as e:
        errors = [
            f"SyntaxError in '{filename}' "
            f"line {e.lineno}, col {e.offset}: {e.msg}"
        ]
        if e.text:
            errors.append(f"  문제 라인: {e.text.rstrip()}")
        return False, errors
    except ValueError as e:
        return False, [f"ValueError in '{filename}': {e}"]
    except Exception as e:
        return False, [f"예기치 않은 검증 오류 in '{filename}': {type(e).__name__}: {e}"]


def validate_patched_files(
    patched_files: list[dict],
) -> tuple[bool, list[str]]:
    """
    여러 수정 파일을 순서대로 검증합니다.

    Args:
        patched_files: [{"path": str, "patched_content": str}, ...]

    Returns:
        (all_valid, all_errors)
    """
    all_errors: list[str] = []
    all_valid = True

    for entry in patched_files:
        path = entry.get("path", "<unknown>")
        content = entry.get("patched_content", "")

        if not path.endswith(".py"):
            continue

        is_valid, errors = validate_python_syntax(content, filename=path)
        if not is_valid:
            all_valid = False
            all_errors.extend(errors)

    return all_valid, all_errors


# ── patch 텍스트에서 수정 코드 추출 헬퍼 ──────────────────────────────────

def extract_patched_code_from_diff(
    original_code: str,
    diff_text: str,
) -> Optional[str]:
    """
    unified diff 텍스트와 원본 코드를 받아 수정된 코드를 반환합니다.
    patch 적용에 실패하면 None을 반환합니다.

    Note: 간단한 라인 기반 적용. 복잡한 hunk는 difflib.restore로 보완.
    """
    try:
        lines = original_code.splitlines(keepends=True)
        diff_lines = diff_text.splitlines(keepends=True)

        result: list[str] = []
        orig_pos = 0

        i = 0
        while i < len(diff_lines):
            line = diff_lines[i]

            # hunk 헤더 파싱: @@ -a,b +c,d @@
            if line.startswith("@@"):
                hunk_match = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
                if hunk_match:
                    orig_start = int(hunk_match.group(1)) - 1
                    # 헤더 이전 원본 라인을 결과에 추가
                    while orig_pos < orig_start:
                        result.append(lines[orig_pos])
                        orig_pos += 1
                i += 1
                continue

            if line.startswith("---") or line.startswith("+++"):
                i += 1
                continue

            if line.startswith("-"):
                orig_pos += 1
            elif line.startswith("+"):
                result.append(line[1:])
            else:
                # 컨텍스트 라인
                if orig_pos < len(lines):
                    result.append(lines[orig_pos])
                    orig_pos += 1
            i += 1

        # 남은 원본 라인 추가
        while orig_pos < len(lines):
            result.append(lines[orig_pos])
            orig_pos += 1

        return "".join(result)
    except Exception:
        return None
