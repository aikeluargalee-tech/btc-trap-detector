"""Compact Verdict Card formatter & Telegram Bot API sender (zero third-party libs)."""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .timeutil import fmt_dual_ts


def format_verdict_card(report: Dict[str, Any], diff: Optional[Dict[str, Any]] = None) -> str:
    dt = datetime.fromisoformat(report["evaluated_at_utc"].replace("Z", "+00:00")).astimezone(timezone.utc)
    spot = f"${report['spot_close_4h']:,.2f}" if report.get("spot_close_4h") is not None else "DATA UNAVAILABLE"
    etf = report.get("etf_regime", {})
    v = report.get("verdict", {})
    if isinstance(v, dict):
        tac_v = v.get("tactical_4h_verdict", "UNVERIFIED")
        mac_v = v.get("macro_regime_posture", "UNVERIFIED")
        verdict_lines = [
            f"Tactical 4H Verdict: {tac_v}",
            f"Macro Regime Posture: {mac_v}",
        ]
    else:
        verdict_lines = [f"Verdict: {v}"]

    etf_line = f"ETF Gate (T+1): {etf.get('verdict', 'UNVERIFIED')} | {etf.get('note', '')}"

    pack_no = report.get("pack_number")
    header = f"BTC TRAP DETECTOR VERDICT — Pack #{pack_no}" if pack_no is not None else "BTC TRAP DETECTOR VERDICT"
    lines = [
        header,
        f"Time: {fmt_dual_ts(dt)}",
        f"4H Closed Spot: {spot}",
        *verdict_lines,
        etf_line,
    ]
    if diff:
        if diff.get("activated"):
            lines.append("NEW: " + ", ".join(diff["activated"]))
        if diff.get("escalated"):
            lines.append("CHANGED: " + ", ".join(diff["escalated"]))
        if diff.get("cleared"):
            lines.append("CLEARED: " + ", ".join(diff["cleared"]))
        if diff.get("source_regressed"):
            lines.append("FEED WARNING: One or more public feeds dropped since prior run.")

    triggered = [r for r in report.get("results", []) if r.get("triggered")]
    if triggered:
        lines.append("")
        lines.append("Triggered Flags:")
        for r in triggered:
            lines.append(f"- [{r['severity']}] {r['id']} ({r['confidence']}): {r['evidence']}")
            lines.append(f"  If-Then falsifier: {r['falsifier']}")
    else:
        lines.append("")
        lines.append("No automated traps triggered on closed 4H/1D bars.")

    unver = [r["id"] for r in report.get("results", []) if r["status"] in ("UNVERIFIED", "MANUAL_ONLY")]
    if unver:
        lines.append("")
        lines.append("Manual / Unverified: " + ", ".join(unver))

    lines.append("")
    lines.append("Posture reminder: 1.0x spot only — alerts falsify bad impulses, never predict targets.")
    return "\n".join(lines)


def send_telegram(message: str, bot_token: Optional[str] = None, chat_id: Optional[str] = None) -> Dict[str, Any]:
    token = (bot_token if bot_token is not None else os.environ.get("TELEGRAM_BOT_TOKEN", "")).strip()
    cid = (chat_id if chat_id is not None else os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
    if not token or not cid:
        return {"ok": False, "skipped": True, "reason": "TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not configured"}
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode({"chat_id": cid, "text": message[:4000], "disable_web_page_preview": "true"}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return {"ok": bool(body.get("ok")), "skipped": False, "response": body}
    except Exception as exc:
        return {"ok": False, "skipped": False, "error": f"{type(exc).__name__}: {exc}"}
