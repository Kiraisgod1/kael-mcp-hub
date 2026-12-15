import os
import secrets
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from compliance_receipt import build_eu_ai_act_receipt
from llm_router import select_llm_route
from security_guard import inspect_and_sanitize
from tools_engine import (
    DEFAULT_WALLET,
    analyze_github_repo_intel,
    audit_website_tech_seo,
    extract_saas_pricing,
    mine_hn_b2b_signals,
    search_remote_ai_jobs,
    verify_usdt_trc20_tx,
)

load_dotenv()

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "mcp_hub.db")
FREE_DAILY_LIMIT = 10

app = FastAPI(
    title="Kael MCP & B2B Tool Hub",
    version="1.0.0",
    description="Freemium B2B Intelligence REST + Remote MCP Tool Hub (10 free calls/day; PRO instant unlock via USDT TRC20 or PayPal).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS api_keys (api_key TEXT PRIMARY KEY, owner_ref TEXT, expires_at TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS daily_quota (ip_day TEXT PRIMARY KEY, calls INTEGER DEFAULT 0)")
    c.execute("CREATE TABLE IF NOT EXISTS used_txids (txid TEXT PRIMARY KEY, api_key TEXT, created_at TEXT)")
    c.commit()
    return c


def _check_quota_or_key(ip: str, api_key: str | None) -> str:
    conn = _db()
    if api_key:
        master = os.getenv("KAEL_MASTER_API_KEY", "").strip()
        if master and api_key == master:
            conn.close()
            return "pro_master"
        row = conn.execute("SELECT expires_at FROM api_keys WHERE api_key=?", (api_key,)).fetchone()
        if row and row["expires_at"] >= datetime.now(timezone.utc).isoformat():
            conn.close()
            return "pro"
        conn.close()
        raise HTTPException(status_code=401, detail="Invalid or expired PRO API key.")

    day_key = f"{ip}:{datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
    row = conn.execute("SELECT calls FROM daily_quota WHERE ip_day=?", (day_key,)).fetchone()
    cnt = row["calls"] if row else 0
    if cnt >= FREE_DAILY_LIMIT:
        conn.close()
        raise HTTPException(
            status_code=402,
            detail=f"Free daily limit ({FREE_DAILY_LIMIT} calls) reached. Unlock unlimited PRO ($19/mo) via /v1/pro/unlock-usdt or PayPal https://paypal.me/davidubai/19",
        )
    conn.execute(
        "INSERT INTO daily_quota (ip_day, calls) VALUES (?, 1) ON CONFLICT(ip_day) DO UPDATE SET calls=calls+1",
        (day_key,),
    )
    conn.commit()
    conn.close()
    return f"free ({cnt + 1}/{FREE_DAILY_LIMIT} today)"


TOOLS_META = [
    {"name": "extract_saas_pricing", "input": {"urls": ["https://apify.com/pricing"]}},
    {"name": "mine_hn_b2b_signals", "input": {"query": "AI automation", "limit": 8}},
    {"name": "audit_website_tech_seo", "input": {"urls": ["https://supabase.com"]}},
    {"name": "search_remote_ai_jobs", "input": {"keywords": ["ai", "python"], "limit": 10}},
    {"name": "analyze_github_repo_intel", "input": {"query": "fastmcp OR mcp-server", "limit": 10}},
    {"name": "verify_usdt_trc20_tx", "input": {"txid": "64-hex-txid"}},
    {"name": "security_shield_and_route", "input": {"prompt": "Summarize pricing shifts", "priority": "auto"}},
    {"name": "generate_eu_ai_act_receipt", "input": {"input_text": "User prompt", "output_text": "AI response", "model_tier": "openai/gpt-oss-20b"}},
]


class ToolPayload(BaseModel):
    arguments: dict[str, Any] = {}


class UnlockReq(BaseModel):
    txid: str
    email_or_ref: str = ""


@app.get("/healthz")
def healthz():
    return {"status": "ok", "service": "kael-mcp-hub", "ts": int(time.time())}


@app.get("/")
def root():
    return {
        "service": "Kael MCP & B2B Intelligence Hub",
        "free_tier": f"{FREE_DAILY_LIMIT} requests/day per IP",
        "pro_tier": "$19/mo unlimited via USDT TRC20 (/v1/pro/unlock-usdt) or https://paypal.me/davidubai/19",
        "docs_site": "https://kiraisgod1.github.io/kael-mcp-hub/",
        "tools": [t["name"] for t in TOOLS_META],
    }


@app.get("/mcp/tools")
def list_tools():
    return {"tools": TOOLS_META}


@app.post("/v1/tools/{tool_name}")
def run_tool(tool_name: str, payload: ToolPayload, request: Request, x_api_key: str | None = Header(default=None)):
    ip = request.client.host if request.client else "unknown"
    tier = _check_quota_or_key(ip, x_api_key)
    guard = inspect_and_sanitize(payload.arguments or {})
    if not guard["safe"]:
        raise HTTPException(
            status_code=400,
            detail={"error": "Security guard blocked unsafe input", "reasons": guard["blocked_reasons"]},
        )
    args = guard["sanitized_args"] or {}

    if tool_name == "extract_saas_pricing":
        data = extract_saas_pricing(args.get("urls") or ["https://apify.com/pricing"])
    elif tool_name == "mine_hn_b2b_signals":
        data = mine_hn_b2b_signals(args.get("query", "AI automation"), int(args.get("limit", 8)))
    elif tool_name == "audit_website_tech_seo":
        data = audit_website_tech_seo(args.get("urls") or ["https://supabase.com"])
    elif tool_name == "search_remote_ai_jobs":
        data = search_remote_ai_jobs(args.get("keywords") or ["ai", "python"], int(args.get("limit", 10)))
    elif tool_name == "analyze_github_repo_intel":
        data = analyze_github_repo_intel(args.get("query", "fastmcp OR mcp-server"), int(args.get("limit", 10)))
    elif tool_name == "verify_usdt_trc20_tx":
        data = verify_usdt_trc20_tx(args.get("txid", ""), args.get("wallet", DEFAULT_WALLET))
    elif tool_name == "security_shield_and_route":
        route = select_llm_route(args.get("prompt", ""), args.get("priority", "auto"))
        data = {"guard": {"safe": True, "risk_score": 0, "truncated_fields": guard["truncated_fields"]}, "route": route}
    elif tool_name == "generate_eu_ai_act_receipt":
        data = build_eu_ai_act_receipt(
            input_text=str(args.get("input_text", "")),
            output_text=str(args.get("output_text", "")),
            model_tier=str(args.get("model_tier", "openai/gpt-oss-20b")),
            guard_safe=True,
            purpose=str(args.get("purpose", "B2B automated synthesis")),
        )
    else:
        raise HTTPException(status_code=404, detail=f"Unknown tool: {tool_name}")

    return {"ok": True, "tool": tool_name, "tier": tier, "count": len(data) if isinstance(data, list) else 1, "result": data}


@app.post("/v1/security/inspect")
def inspect_payload(payload: ToolPayload):
    guard = inspect_and_sanitize(payload.arguments or {})
    prompt = str((payload.arguments or {}).get("prompt", ""))
    return {"guard": guard, "route": select_llm_route(prompt, str((payload.arguments or {}).get("priority", "auto")))}


@app.post("/v1/compliance/eu-ai-act-receipt")
def eu_ai_act_receipt(payload: ToolPayload):
    args = payload.arguments or {}
    guard = inspect_and_sanitize(args)
    in_text = str(args.get("input_text", ""))
    out_text = str(args.get("output_text", ""))
    route = select_llm_route(in_text, str(args.get("priority", "auto")))
    receipt = build_eu_ai_act_receipt(
        input_text=in_text,
        output_text=out_text,
        model_tier=str(args.get("model_tier") or route["primary_model"]),
        guard_safe=guard["safe"],
        purpose=str(args.get("purpose", "B2B automated synthesis")),
    )
    return {"ok": True, "guard": {"safe": guard["safe"], "blocked_reasons": guard["blocked_reasons"]}, "receipt": receipt}


@app.post("/v1/pro/unlock-usdt")
def unlock_pro(req: UnlockReq):
    wallet = os.getenv("USDT_TRC20_ADDRESS", DEFAULT_WALLET).strip()
    conn = _db()
    if conn.execute("SELECT 1 FROM used_txids WHERE txid=?", (req.txid.strip().lower(),)).fetchone():
        conn.close()
        raise HTTPException(status_code=409, detail="TXID already redeemed.")
    conn.close()

    res = verify_usdt_trc20_tx(req.txid, wallet=wallet, min_usdt=19.0)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("reason", "Payment verification failed."))

    new_key = "kael_pro_" + secrets.token_hex(16)
    expires = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    conn = _db()
    conn.execute("INSERT INTO api_keys (api_key, owner_ref, expires_at) VALUES (?, ?, ?)", (new_key, req.email_or_ref or res.get("from_addr", ""), expires))
    conn.execute("INSERT INTO used_txids (txid, api_key, created_at) VALUES (?, ?, ?)", (req.txid.strip().lower(), new_key, datetime.now(timezone.utc).isoformat()))
    conn.commit()
    conn.close()
    return {"ok": True, "api_key": new_key, "expires_at": expires, "amount_usdt": res["amount_usdt"]}
