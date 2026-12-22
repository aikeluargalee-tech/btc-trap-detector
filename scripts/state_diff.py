"""Alert transition tracker so Telegram only pings when state changes."""
from __future__ import annotations

import json
import os
from typing import Any, Dict


def load_state(path: str) -> Dict[str, Any]:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(path: str, state: Dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)


def compute_diff(prev: Dict[str, Any], report: Dict[str, Any]) -> Dict[str, Any]:
    prev_map = prev.get("active_severities", {})
    curr_map = {
        r["id"]: r["severity"]
        for r in report.get("results", [])
        if r.get("triggered") and r.get("severity") in ("WARN", "HIGH", "VETO")
    }
    activated = [k for k in curr_map if k not in prev_map]
    escalated = [k for k in curr_map if k in prev_map and prev_map[k] != curr_map[k]]
    cleared = [k for k in prev_map if k not in curr_map]
    verdict_changed = prev.get("verdict") != report.get("verdict")
    sources_prev, sources_curr = prev.get("sources_ok", {}), report.get("sources_ok", {})
    source_regressed = any(sources_prev.get(k) is True and sources_curr.get(k) is False for k in sources_curr)
    pack_number = int(prev.get("pack_number", 0)) + 1
    return {
        "should_notify": bool(activated or escalated or cleared or verdict_changed or source_regressed or not prev),
        "activated": sorted(activated),
        "escalated": sorted(escalated),
        "cleared": sorted(cleared),
        "verdict_changed": verdict_changed,
        "source_regressed": source_regressed,
        "pack_number": pack_number,
        "next_state": {
            "pack_number": pack_number,
            "last_run_utc": report.get("evaluated_at_utc"),
            "verdict": report.get("verdict"),
            "active_severities": curr_map,
            "sources_ok": sources_curr,
        },
    }
