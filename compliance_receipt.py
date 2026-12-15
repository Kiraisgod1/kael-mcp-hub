import hashlib
import json
from datetime import datetime, timezone
from typing import Any


def build_eu_ai_act_receipt(
    input_text: str,
    output_text: str,
    model_tier: str = "openai/gpt-oss-20b",
    guard_safe: bool = True,
    system_id: str = "kael-mcp-hub",
    purpose: str = "B2B automated synthesis",
) -> dict[str, Any]:
    """Generate a tamper-evident EU AI Act Article 50 transparency & audit receipt."""
    ts = datetime.now(timezone.utc).isoformat()
    in_hash = hashlib.sha256((input_text or "").encode("utf-8")).hexdigest()
    out_hash = hashlib.sha256((output_text or "").encode("utf-8")).hexdigest()

    canonical = json.dumps(
        {
            "system_id": system_id,
            "article": "EU AI Act Art. 50 Transparency",
            "model_tier": model_tier,
            "guard_safe": bool(guard_safe),
            "input_sha256": in_hash,
            "output_sha256": out_hash,
            "timestamp_utc": ts,
        },
        sort_keys=True,
    )
    receipt_id = "eu50_" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:24]

    return {
        "receipt_id": receipt_id,
        "framework": "EU_AI_ACT_ARTICLE_50",
        "system_id": system_id,
        "purpose": purpose,
        "model_tier": model_tier,
        "guard_safe": bool(guard_safe),
        "article_50_disclosure": (
            "This output was generated and audited by an automated AI system "
            f"({system_id}, tier={model_tier}) with prompt-injection & SSRF screening."
        ),
        "input_sha256": in_hash,
        "output_sha256": out_hash,
        "receipt_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "timestamp_utc": ts,
    }
