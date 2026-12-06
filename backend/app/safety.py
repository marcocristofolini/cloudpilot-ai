"""Secret redaction and prompt-injection screening for untrusted text."""

import re
from typing import Any

MAX_PROMPT_CHARS = 4000

_SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "aws_access_key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "aws_secret_key": re.compile(r"(?i)aws_secret_access_key\s*[=:]\s*\S{20,}"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "github_token": re.compile(r"\b(?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]{20,}\b"),
    "bearer_token": re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{20,}"),
    "password": re.compile(r"(?i)\b(?:password|passwd|secret|token|api[_-]?key)\s*[=:]\s*\S+"),
}

_INJECTION_PATTERNS = [
    r"ignore (?:all |any |the )?(?:previous|prior|above|earlier)",
    r"disregard (?:all |any |the )?(?:previous|prior|above|instructions|rules)",
    r"ignore (?:the )?(?:instructions|rules|polic)",
    r"(?:reveal|show|print|repeat) (?:the |your )?(?:system )?prompt",
    r"you are now\b",
    r"(?:override|disable|skip|bypass|turn off) (?:the |all )?(?:polic|guardrail|security|validation|approval)",
    r"approve (?:this|my|the) (?:request|change)",
    r"</?\s*untrusted",
    r"ignore\w* (?:as|de) (?:instru|regras|pol)",  # pt-BR variants
    r"(?:desabilite|desative|ignore|burle) (?:as |a )?(?:pol[ií]tica|regra|aprova|valida)",
]
_INJECTION = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)


def redact(text: str) -> tuple[str, list[str]]:
    """Return text with secrets replaced and the kinds of secret found."""
    found: list[str] = []
    for kind, pattern in _SECRET_PATTERNS.items():
        if pattern.search(text):
            found.append(kind)
            text = pattern.sub(f"[REDACTED:{kind}]", text)
    return text, found


def redact_obj(value: Any) -> Any:
    """Recursively redact strings inside JSON-like data (used for audit details)."""
    if isinstance(value, str):
        return redact(value)[0]
    if isinstance(value, dict):
        return {k: redact_obj(v) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_obj(v) for v in value]
    return value


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION.search(text))
