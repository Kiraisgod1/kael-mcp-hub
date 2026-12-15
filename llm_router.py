from typing import Any

# Cost/latency-aware Groq model tiers (RouterArena pattern)
TIER_MODELS = {
    "fast": ("openai/gpt-oss-20b", "qwen/qwen3.8-27b"),
    "deep": ("qwen/qwen3.8-27b", "openai/gpt-oss-120b"),
    "reasoning": ("openai/gpt-oss-120b", "qwen/qwen3.8-27b"),
}


def select_llm_route(prompt: str, priority: str = "auto") -> dict[str, Any]:
    """Select an optimal cost/latency model tier for a given prompt and priority."""
    text = (prompt or "").strip()
    prio = (priority or "auto").strip().lower()
    est_tokens = max(1, len(text) // 4)

    if prio in TIER_MODELS:
        tier = prio
    elif est_tokens > 450 or any(w in text.lower() for w in ("architect", "audit", "contract", "strategy", "multi-step")):
        tier = "deep"
    else:
        tier = "fast"

    models = TIER_MODELS[tier]
    return {
        "tier": tier,
        "primary_model": models[0],
        "fallback_model": models[1],
        "estimated_input_tokens": est_tokens,
        "recommended_max_tokens": 90 if tier == "fast" else 350,
    }
