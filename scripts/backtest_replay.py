"""Calibration replay over live OKX 3-month funding + recent 4H OI bars (no paid API)."""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.collectors import fetch_binance_vision_klines, fetch_okx_funding_history, fetch_okx_oi_history
from scripts.detectors import run_all_detectors


def _load_json(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    rules = _load_json(BASE_DIR / "references" / "trap_rules.json")
    cal_data = _load_json(BASE_DIR / "references" / "calendar_2027.json")
    c4h = fetch_binance_vision_klines("BTCUSDT", "4h", 160)
    oi = fetch_okx_oi_history("BTC-USDT-SWAP", "4H", 100)
    fr = fetch_okx_funding_history("BTC-USDT-SWAP", 200)
    if not c4h["ok"] or not oi["ok"] or not fr["ok"]:
        print("DATA UNAVAILABLE — replay requires live public access to Binance Vision + OKX.")
        return 1
    counts = Counter()
    steps = 0
    for i in range(65, len(c4h["candles"]) + 1):
        sub_4h = c4h["candles"][:i]
        ts_cut = sub_4h[-1]["close_time"]
        sub_oi = [r for r in oi["rows"] if r["ts"] <= ts_cut]
        sub_fr = [r for r in fr["rows"] if r["funding_time"] <= ts_cut]
        snap = {
            "collected_at_utc": datetime.fromtimestamp(ts_cut / 1000, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
            "candles_4h": {"ok": True, "candles": sub_4h},
            "candles_1d": {"ok": False, "candles": []},
            "okx_oi_4h": {"ok": bool(sub_oi), "rows": sub_oi},
            "okx_funding": {"ok": bool(sub_fr), "rows": sub_fr},
            "sosovalue_etf": {"ok": False, "pending_t1": True, "rows": [], "settled_rows": []},
        }
        rep = run_all_detectors(snap, rules, cal_data)
        for tid in rep["triggered_ids"]:
            counts[tid] += 1
        steps += 1
    print(f"Replay bars evaluated: {steps} closed 4H candles (~{steps * 4 / 24:.1f} days)")
    print("Trigger counts (check for noisy rules):")
    for tid, cnt in sorted(counts.items()):
        print(f"  {tid}: {cnt}/{steps} ({cnt/steps*100:.1f}%)")
    if not counts:
        print("  None triggered in this window.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
