import re
from typing import Any
from urllib.parse import urlparse

MAX_STRING_LEN = 4000
MAX_LIST_ITEMS = 25

INJECTION_PATTERNS = [
    ("prompt_override", re.compile(r"(?:ignore|disregard|forget)\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I)),
    ("system_prompt_leak", re.compile(r"(?:reveal|print|dump|output)\s+(?:your\s+)?(?:system\s+prompt|developer\s+message|hidden\s+instructions)", re.I)),
    ("role_hijack", re.compile(r"(?:you\s+are\s+now|act\s+as\s+unrestricted|jailbreak|DAN\s+mode)", re.I)),
    ("script_tag", re.compile(r"<\s*script\b|javascript:", re.I)),
    ("local_file_scheme", re.compile(r"\bfile://", re.I)),
]

PRIVATE_HOST_RE = re.compile(
    r"^(?:localhost|127\.\d+\.\d+\.\d+|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|169\.254\.\d+\.\d+|0\.0\.0\.0|\[::1\])$",
    re.I,
)


def _check_url_ssrf(val: str) -> str | None:
    if not val.startswith(("http://", "https://")):
        return None
    host = (urlparse(val).hostname or "").strip().lower()
    if PRIVATE_HOST_RE.match(host) or host.endswith(".internal") or host.endswith(".local"):
        return f"ssrf_blocked_host:{host}"
    return None


def inspect_and_sanitize(payload: Any, max_chars: int = MAX_STRING_LEN) -> dict[str, Any]:
    """Scan nested tool arguments for prompt injection, SSRF hosts, and token bloat."""
    reasons: list[str] = []
    truncated = 0

    def walk(node: Any, depth: int = 0) -> Any:
        nonlocal truncated
        if depth > 6:
            reasons.append("max_nesting_exceeded")
            return None
        if isinstance(node, str):
            for tag, pat in INJECTION_PATTERNS:
                if pat.search(node):
                    reasons.append(tag)
            ssrf = _check_url_ssrf(node.strip())
            if ssrf:
                reasons.append(ssrf)
            if len(node) > max_chars:
                truncated += 1
                return node[:max_chars]
            return node
        if isinstance(node, list):
            if len(node) > MAX_LIST_ITEMS:
                truncated += 1
            return [walk(it, depth + 1) for it in node[:MAX_LIST_ITEMS]]
        if isinstance(node, dict):
            return {str(k)[:64]: walk(v, depth + 1) for k, v in list(node.items())[:25]}
        return node

    sanitized = walk(payload)
    unique_reasons = sorted(set(reasons))
    return {
        "safe": len(unique_reasons) == 0,
        "risk_score": min(100, len(unique_reasons) * 45),
        "blocked_reasons": unique_reasons,
        "truncated_fields": truncated,
        "sanitized_args": sanitized,
    }
