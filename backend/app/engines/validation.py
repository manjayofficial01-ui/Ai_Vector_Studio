"""Validation and safe repair engine."""

from __future__ import annotations

import re

from app.engines.synthesis import extract_svg
from app.engines.svg_security import (
    SanitizationResult,
    SVG_NS,
    SanitizationIssue,
    localname,
    sanitize_svg,
    strip_markdown,
)
from app.models.schemas import Issue, ValidationResult

VOID_TAGS = frozenset({"stop", "path", "rect", "circle", "ellipse", "line", "use", "feMergeNode"})
TAG_PATTERN = re.compile(r"</?([A-Za-z][\w:-]*)[^>]*?(/?)>")


def _escape_ampersands(text: str) -> str:
    return re.sub(
        r"&(?!#\d+;|#x[0-9a-fA-F]+;|[A-Za-z][A-Za-z0-9]*;)", "&amp;", text
    )


def _close_open_tags(text: str) -> str:
    stack: list[str] = []
    for match in TAG_PATTERN.finditer(text):
        tag = match.group(0)
        name = localname(match.group(1))
        if tag.startswith("</"):
            if stack and stack[-1] == name:
                stack.pop()
        elif not tag.endswith("/>") and name not in VOID_TAGS:
            stack.append(name)
    if not stack:
        return text
    return text + "".join(f"</{name}>" for name in reversed(stack))


def repair_svg(text: str) -> str:
    value = strip_markdown(text)
    complete = extract_svg(value)
    if complete:
        value = complete
    value = _escape_ampersands(value)
    if not re.search(r"<svg\b", value, re.IGNORECASE):
        return value
    if "</svg" not in value.lower():
        value = _close_open_tags(value)
    if "xmlns=" not in value:
        value = re.sub(r"<svg\b", f'<svg xmlns="{SVG_NS}"', value, count=1, flags=re.IGNORECASE)
    return value


def _result_from_sanitization(result: SanitizationResult, complete: bool) -> ValidationResult:
    issues = [
        Issue(
            severity=issue.severity,
            code=issue.code,
            message=issue.message,
            line=issue.line,
        )
        for issue in result.issues
    ]
    return ValidationResult(
        valid=not result.errors,
        complete=complete and not result.errors,
        sanitized_svg=result.svg if not result.errors else None,
        issues=issues,
        stats=result.stats,
    )


def validate_svg(text: str, repair: bool = False) -> ValidationResult:
    raw = strip_markdown(text)
    complete = bool(re.search(r"</svg\s*>", raw, re.IGNORECASE))
    result = sanitize_svg(raw)

    if result.errors and repair:
        repaired = repair_svg(raw)
        result = sanitize_svg(repaired)
        complete = bool(re.search(r"</svg\s*>", repaired, re.IGNORECASE))
        if not result.errors:
            result.issues.insert(
                0,
                SanitizationIssue("warning", "repaired", "Document was syntactically repaired"),
            )

    if not result.errors:
        root_count = len(re.findall(r"<svg\b", result.svg or "", re.IGNORECASE))
        if root_count != 1:
            result.issues.append(
                SanitizationIssue("error", "multiple-roots", "Expected exactly one SVG root")
            )
    return _result_from_sanitization(result, complete)
