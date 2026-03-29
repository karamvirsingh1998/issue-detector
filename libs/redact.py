import re

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|token|secret)[:=\s]+[A-Za-z0-9_\-]{16,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),  # OpenAI-like
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),  # GitHub PAT-like
    re.compile(r"(?i)bearer\s+[A-Za-z0-9\-_.=]{16,}"),
]


def redact(text: str) -> str:
    redacted = text
    for pat in SECRET_PATTERNS:
        redacted = pat.sub("[REDACTED]", redacted)
    return redacted
