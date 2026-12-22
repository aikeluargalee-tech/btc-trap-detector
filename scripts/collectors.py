"""Free, keyless-first public market telemetry collectors (zero fapi.binance.com usage)."""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, Optional

USER_AGENT = "btc-trap-detector/1.1 (standalone-spot-only)"
UNAVAILABLE = "DATA UNAVAILABLE — unverified"


def _http_get_json(url: str, headers: Optional[Dict[str, str]] = None, timeout: int = 15) -> Any:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_binance_vision_klines(symbol: str = "BTCUSDT", interval: str = "4h", limit: int = 250, now_ms: Optional[int] = None) -> Dict[str, Any]:
    """Fetch closed spot candles from data-api.binance.vision (public market data only, no API key)."""
    if now_ms is None:
        now_ms = int(datetime.now(tz=timezone.utc).timestamp() * 1000)
    params = urllib.parse.urlencode({"symbol": symbol, "interval": interval, "limit": limit})
    url = f"https://data-api.binance.vision/api/v3/klines?{params}"
    try:
        rows = _http_get_json(url)
        if not isinstance(rows, list) or not rows:
            return {"ok": False, "source": "binance_vision", "error": UNAVAILABLE, "candles": []}
        candles = []
        for r in rows:
            open_time, close_time = int(r[0]), int(r[6])
            if close_time > now_ms:
                continue
            candles.append({
                "open_time": open_time,
                "close_time": close_time,
                "open": float(r[1]),
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "volume": float(r[5]),
            })
        return {"ok": bool(candles), "source": "binance_vision", "interval": interval, "candles": candles, "error": None if candles else UNAVAILABLE}
    except Exception as exc:
        return {"ok": False, "source": "binance_vision", "interval": interval, "candles": [], "error": f"{UNAVAILABLE} ({type(exc).__name__}: {exc})"}


def fetch_okx_daily_utc_fallback(inst_id: str = "BTC-USDT", limit: int = 250, now_ms: Optional[int] = None) -> Dict[str, Any]:
    """Fallback spot daily bars using OKX 1Dutc (NOT 1D, which opens at 16:00 UTC / 00:00 UTC+8)."""
    params = urllib.parse.urlencode({"instId": inst_id, "bar": "1Dutc", "limit": min(limit, 300)})
    url = f"https://www.okx.com/api/v5/market/candles?{params}"
    try:
        payload = _http_get_json(url)
        rows = payload.get("data", []) if isinstance(payload, dict) else []
        if str(payload.get("code", "")) != "0" or not rows:
            return {"ok": False, "source": "okx_spot_1Dutc", "candles": [], "error": UNAVAILABLE}
        candles = []
        for r in rows:
            confirm = str(r[8]) if len(r) > 8 else "1"
            if confirm != "1":
                continue
            ts = int(r[0])
            candles.append({
                "open_time": ts,
                "close_time": ts + 86400000 - 1,
                "open": float(r[1]),
                "high": float(r[2]),
                "low": float(r[3]),
                "close": float(r[4]),
                "volume": float(r[5]),
            })
        candles.sort(key=lambda x: x["open_time"])
        return {"ok": bool(candles), "source": "okx_spot_1Dutc", "interval": "1Dutc", "candles": candles, "error": None if candles else UNAVAILABLE}
    except Exception as exc:
        return {"ok": False, "source": "okx_spot_1Dutc", "interval": "1Dutc", "candles": [], "error": f"{UNAVAILABLE} ({type(exc).__name__}: {exc})"}


def fetch_okx_oi_history(inst_id: str = "BTC-USDT-SWAP", period: str = "4H", limit: int = 100) -> Dict[str, Any]:
    """Keyless OKX open-interest history returning [ts, oi, oiCcy, oiUsd] (max 100/call, latest 1,440 points)."""
    params = urllib.parse.urlencode({"instId": inst_id, "period": period, "limit": min(limit, 100)})
    url = f"https://www.okx.com/api/v5/rubik/stat/contracts/open-interest-history?{params}"
    try:
        payload = _http_get_json(url)
        rows = payload.get("data", []) if isinstance(payload, dict) else []
        if str(payload.get("code", "")) != "0" or not rows:
            return {"ok": False, "source": "okx_oi", "rows": [], "error": UNAVAILABLE}
        parsed = []
        for r in rows:
            if isinstance(r, list) and len(r) >= 4:
                parsed.append({"ts": int(r[0]), "oi_contracts": float(r[1]), "oi_coin": float(r[2]), "oi_usd": float(r[3])})
            elif isinstance(r, dict):
                parsed.append({"ts": int(r.get("ts", 0)), "oi_contracts": float(r.get("oi", 0)), "oi_coin": float(r.get("oiCcy", 0)), "oi_usd": float(r.get("oiUsd", 0))})
        parsed.sort(key=lambda x: x["ts"])
        return {"ok": bool(parsed), "source": "okx_oi", "inst_id": inst_id, "period": period, "rows": parsed, "error": None if parsed else UNAVAILABLE}
    except Exception as exc:
        return {"ok": False, "source": "okx_oi", "rows": [], "error": f"{UNAVAILABLE} ({type(exc).__name__}: {exc})"}


def fetch_okx_funding_history(inst_id: str = "BTC-USDT-SWAP", limit: int = 100) -> Dict[str, Any]:
    """Keyless OKX funding-rate history (max 400/call, ~3 months back; realizedRate = charged rate)."""
    params = urllib.parse.urlencode({"instId": inst_id, "limit": min(limit, 400)})
    url = f"https://www.okx.com/api/v5/public/funding-rate-history?{params}"
    try:
        payload = _http_get_json(url)
        rows = payload.get("data", []) if isinstance(payload, dict) else []
        if str(payload.get("code", "")) != "0" or not rows:
            return {"ok": False, "source": "okx_funding", "rows": [], "error": UNAVAILABLE}
        parsed = []
        for r in rows:
            fr = r.get("realizedRate") or r.get("fundingRate")
            if fr is None or fr == "":
                continue
            parsed.append({
                "funding_time": int(r["fundingTime"]),
                "funding_rate": float(fr),
                "predicted_rate": float(r["fundingRate"]) if r.get("fundingRate") not in (None, "") else None,
            })
        parsed.sort(key=lambda x: x["funding_time"])
        return {"ok": bool(parsed), "source": "okx_funding", "inst_id": inst_id, "rows": parsed, "error": None if parsed else UNAVAILABLE}
    except Exception as exc:
        return {"ok": False, "source": "okx_funding", "rows": [], "error": f"{UNAVAILABLE} ({type(exc).__name__}: {exc})"}


def fetch_sosovalue_etf_flows(limit: int = 15, api_key: Optional[str] = None) -> Dict[str, Any]:
    """Free-tier SoSoValue US Spot BTC ETF history (last 1 mo via API); newest null row => T+1 Pending — unverified."""
    key = api_key if api_key is not None else os.environ.get("SOSO_API_KEY", "").strip()
    if not key:
        return {
            "ok": False,
            "source": "sosovalue_etf",
            "pending_t1": True,
            "rows": [],
            "settled_rows": [],
            "error": f"{UNAVAILABLE} (SOSO_API_KEY not set — free key at sosovalue.com/developer)",
        }
    params = urllib.parse.urlencode({"symbol": "BTC", "country_code": "US", "limit": min(limit, 300)})
    url = f"https://openapi.sosovalue.com/openapi/v1/etfs/summary-history?{params}"
    try:
        payload = _http_get_json(url, headers={"x-soso-api-key": key})
        if not isinstance(payload, dict) or payload.get("code") != 0:
            return {"ok": False, "source": "sosovalue_etf", "pending_t1": True, "rows": [], "settled_rows": [], "error": f"{UNAVAILABLE} (API code={payload.get('code') if isinstance(payload, dict) else 'invalid'})"}
        data = payload.get("data")
        if not isinstance(data, list) or not data:
            return {"ok": False, "source": "sosovalue_etf", "pending_t1": True, "rows": [], "settled_rows": [], "error": UNAVAILABLE}
        newest = data[0]
        pending_t1 = newest.get("total_net_inflow") is None
        settled = [r for r in data if r.get("total_net_inflow") is not None]
        settled.sort(key=lambda x: str(x.get("date", "")))
        return {
            "ok": True,
            "source": "sosovalue_etf",
            "pending_t1": pending_t1,
            "newest_date": newest.get("date"),
            "rows": data,
            "settled_rows": settled,
            "error": None,
        }
    except Exception as exc:
        return {"ok": False, "source": "sosovalue_etf", "pending_t1": True, "rows": [], "settled_rows": [], "error": f"{UNAVAILABLE} ({type(exc).__name__}: {exc})"}


def collect_live_snapshot(limit_4h: int = 200, limit_1d: int = 250) -> Dict[str, Any]:
    now = datetime.now(tz=timezone.utc)
    now_ms = int(now.timestamp() * 1000)

    c4h = fetch_binance_vision_klines("BTCUSDT", "4h", limit_4h, now_ms)
    c1d = fetch_binance_vision_klines("BTCUSDT", "1d", limit_1d, now_ms)
    if not c1d["ok"]:
        c1d = fetch_okx_daily_utc_fallback("BTC-USDT", limit_1d, now_ms)
    oi_4h = fetch_okx_oi_history("BTC-USDT-SWAP", "4H", 100)
    funding = fetch_okx_funding_history("BTC-USDT-SWAP", 100)
    etf = fetch_sosovalue_etf_flows(15)

    return {
        "collected_at_utc": now.isoformat().replace("+00:00", "Z"),
        "candles_4h": c4h,
        "candles_1d": c1d,
        "okx_oi_4h": oi_4h,
        "okx_funding": funding,
        "sosovalue_etf": etf,
        "coinglass_heatmap": {"ok": False, "status": "MANUAL_ONLY", "error": "DATA UNAVAILABLE — no free CoinGlass API tier; liquidation heatmaps require Professional tier ($699/mo)"},
        "l2_orderbook": {"ok": False, "status": "MANUAL_ONLY", "error": "DATA UNAVAILABLE — live L2 spoofing outside 4H closed-candle scope"},
    }
