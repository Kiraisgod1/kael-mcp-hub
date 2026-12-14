import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote_plus, urlparse

from bs4 import BeautifulSoup
import httpx

try:
    from curl_cffi import requests as cf_requests
except Exception:
    cf_requests = None

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
PRICE_RE = re.compile(r"(?:(?:US)?\$|€|£)\s?\d{1,5}(?:[,\.]\d{2,3})?(?:\s*/\s*(?:mo|month|yr|year|seat))?", re.I)
USDT_TRC20_CONTRACT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
DEFAULT_WALLET = "TBmBn6v5Yr1F4VwvZQ19KpsLmtf1Vm9Lu5"
TXID_RE = re.compile(r"^[0-9a-fA-F]{64}$")

TECH_SIGS = {
    "Next.js": r"__next|_next/static",
    "React": r"react|__react",
    "Vue / Nuxt": r"__nuxt|_nuxt/",
    "Tailwind CSS": r"tailwindcss|tw-",
    "Cloudflare": r"cloudflare|cf-ray",
    "Supabase": r"supabase\.co|supabase\.com",
    "Stripe": r"js\.stripe\.com|stripe\.com",
    "Google Analytics 4": r"googletagmanager\.com|gtag\(",
    "HubSpot": r"js\.hs-scripts\.com|hubspot",
    "Intercom": r"widget\.intercom\.io|intercom",
    "Shopify": r"cdn\.shopify\.com|Shopify\.theme",
    "WordPress": r"wp-content|wp-includes",
}


def _fetch(url: str, headers: dict | None = None, timeout: int = 16) -> tuple[int, str, dict]:
    hdrs = {"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}
    if headers:
        hdrs.update(headers)
    if cf_requests is not None:
        try:
            r = cf_requests.get(url, headers=hdrs, impersonate="chrome124", timeout=timeout)
            if r.status_code < 500:
                return r.status_code, r.text, dict(r.headers)
        except Exception:
            pass
    with httpx.Client(headers=hdrs, follow_redirects=True, timeout=timeout) as c:
        r = c.get(url)
        return r.status_code, r.text, dict(r.headers)


def extract_saas_pricing(urls: list[str]) -> list[dict[str, Any]]:
    out = []
    for raw in (urls or ["https://apify.com/pricing"])[:10]:
        u = raw.strip()
        if not u.startswith(("http://", "https://")):
            u = "https://" + u
        st, body, _ = _fetch(u)
        soup = BeautifulSoup(body, "lxml")
        for t in soup(["script", "style", "noscript"]):
            t.decompose()
        txt = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
        prices = []
        for p in PRICE_RE.findall(txt[:35000]):
            np = re.sub(r"\s+", " ", p).strip()
            if np not in prices:
                prices.append(np)
        out.append({
            "url": u,
            "status_code": st,
            "title": (soup.title.string or "").strip()[:120] if soup.title and soup.title.string else "",
            "prices_detected": prices[:15],
            "has_free_tier": "$0" in txt or "free tier" in txt.lower() or "free plan" in txt.lower(),
            "sha256": hashlib.sha256(json.dumps(prices[:15]).encode()).hexdigest()[:16],
        })
    return out


def mine_hn_b2b_signals(query: str = "AI automation", limit: int = 10) -> list[dict[str, Any]]:
    cutoff = int((datetime.now(timezone.utc) - timedelta(days=21)).timestamp())
    url = f"https://hn.algolia.com/api/v1/search_by_date?query={quote_plus(query)}&tags=story&numericFilters=created_at_i>{cutoff}&hitsPerPage={min(30, limit)}"
    st, body, _ = _fetch(url)
    if st != 200:
        return []
    hits = json.loads(body).get("hits", [])
    return [
        {
            "title": (h.get("title") or "").strip(),
            "points": h.get("points") or 0,
            "comments": h.get("num_comments") or 0,
            "url": h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}",
            "created_at": h.get("created_at"),
        }
        for h in hits[:limit]
    ]


def audit_website_tech_seo(urls: list[str]) -> list[dict[str, Any]]:
    out = []
    for raw in (urls or ["https://supabase.com"])[:8]:
        u = raw.strip()
        if not u.startswith(("http://", "https://")):
            u = "https://" + u
        st, body, hdrs = _get = _fetch(u)
        soup = BeautifulSoup(body, "lxml")
        blob = body[:120000] + " " + " ".join(f"{k}:{v}" for k, v in hdrs.items())
        md = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
        out.append({
            "url": u,
            "domain": urlparse(u).netloc,
            "status_code": st,
            "title": (soup.title.string or "").strip()[:120] if soup.title and soup.title.string else "",
            "meta_description": (md.get("content") or "").strip()[:200] if md else "",
            "has_json_ld": bool(soup.find("script", attrs={"type": "application/ld+json"})),
            "tech_stack": [k for k, pat in TECH_SIGS.items() if re.search(pat, blob, re.I)],
        })
    return out


def search_remote_ai_jobs(keywords: list[str] | None = None, limit: int = 12) -> list[dict[str, Any]]:
    kws = [k.lower() for k in (keywords or ["ai", "python", "engineer"])]
    st, body, _ = _fetch("https://remoteok.com/api")
    if st != 200:
        return []
    out = []
    for r in json.loads(body)[1:]:
        if not isinstance(r, dict) or not r.get("position"):
            continue
        blob = f"{r['position'].lower()} {' '.join(str(t).lower() for t in (r.get('tags') or []))}"
        if any(k in blob for k in kws):
            out.append({
                "title": r["position"],
                "company": r.get("company") or "",
                "salary_min": r.get("salary_min") or 0,
                "salary_max": r.get("salary_max") or 0,
                "url": r.get("url") or "",
            })
        if len(out) >= limit:
            break
    return out


def analyze_github_repo_intel(query: str = "fastmcp OR mcp-server", limit: int = 10) -> list[dict[str, Any]]:
    since = (datetime.now(timezone.utc) - timedelta(days=120)).strftime("%Y-%m-%d")
    url = f"https://api.github.com/search/repositories?q={quote_plus(f'({query}) created:>{since} stars:>=10')}&sort=stars&order=desc&per_page={min(25, limit)}"
    st, body, _ = _fetch(url, headers={"Accept": "application/vnd.github+json"})
    if st != 200:
        return []
    return [
        {
            "full_name": it.get("full_name"),
            "stars": it.get("stargazers_count"),
            "language": it.get("language"),
            "description": (it.get("description") or "")[:180],
            "url": it.get("html_url"),
        }
        for it in json.loads(body).get("items", [])[:limit]
    ]


def verify_usdt_trc20_tx(txid: str, wallet: str = DEFAULT_WALLET, min_usdt: float = 19.0) -> dict[str, Any]:
    clean = (txid or "").strip()
    if not TXID_RE.match(clean):
        return {"ok": False, "reason": "Invalid 64-hex TRON TXID format."}
    txs = []
    provider = "trongrid"
    st, body, _ = _fetch(f"https://api.trongrid.io/v1/accounts/{wallet}/transactions/trc20?only_confirmed=true&limit=50")
    if st == 200:
        txs = json.loads(body).get("data", []) or []
    else:
        provider = "tronscan"
        st2, body2, _ = _fetch(f"https://apilist.tronscanapi.com/api/filter/trc20/transfers?limit=50&start=0&toAddress={wallet}&confirm=true")
        if st2 == 200:
            for t in json.loads(body2).get("token_transfers", []) or []:
                ti = t.get("tokenInfo") or {}
                txs.append({
                    "transaction_id": t.get("transaction_id", ""),
                    "to": t.get("to_address", ""),
                    "from": t.get("from_address", ""),
                    "value": str(t.get("quant", "0")),
                    "token_info": {"address": ti.get("tokenId") or t.get("contract_address", ""), "decimals": int(ti.get("tokenDecimal", 6) or 6)},
                })
    for tx in txs:
        if (tx.get("transaction_id") or "").lower() == clean.lower():
            ti = tx.get("token_info") or {}
            if ti.get("address") != USDT_TRC20_CONTRACT:
                return {"ok": False, "reason": "Wrong token contract (must be official USDT TRC20)."}
            if tx.get("to") != wallet:
                return {"ok": False, "reason": "Transaction destination wallet mismatch."}
            amt = int(tx.get("value") or 0) / (10 ** int(ti.get("decimals", 6) or 6))
            if amt < min_usdt:
                return {"ok": False, "reason": f"Amount {amt:.2f} USDT below required {min_usdt:.2f} USDT."}
            return {"ok": True, "provider": provider, "amount_usdt": amt, "from_addr": tx.get("from", "")}
    return {"ok": False, "reason": "Confirmed TXID not found in latest TRC20 transactions for wallet."}
