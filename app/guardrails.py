import re
from typing import Tuple, Dict, Any

PII_PATTERNS = [
    re.compile(r"""\b\d{3}-\d{2}-\d{4}\b"""),
    re.compile(r"""\b\d{16}\b"""),
]

def inbound_check(payload: Dict[str, Any]) -> Tuple[bool, str | None]:
    text = ""
    if isinstance(payload, dict):
        if "messages" in payload and isinstance(payload["messages"], list):
            text = " ".join([m.get("content","") for m in payload["messages"] if isinstance(m, dict)])
        else:
            text = str(payload)
    for pat in PII_PATTERNS:
        if pat.search(text or ""):
            return False, "Inbound guardrail: PII-like pattern detected"
    return True, None

def outbound_check(text: str) -> Tuple[bool, str | None, str | None]:
    redacted = re.sub(r"""\b(\d{16})\b""", "************REDACTED", text or "")
    return True, None, redacted
