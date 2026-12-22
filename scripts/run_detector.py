"""Standalone BTC Trap Detector CLI entrypoint (zero LLM calls, zero paid APIs)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.collectors import collect_live_snapshot
from scripts.detectors import audit_narrative_text, run_all_detectors
from scripts.notify_telegram import format_verdict_card, send_telegram
from scripts.state_diff import compute_diff, load_state, save_state


def _load_json(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def main() -> int:
    parser = argparse.ArgumentParser(description="Standalone BTC Trap Detector (1.0x Spot Only)")
    parser.add_argument("--once", action="store_true", help="Run live public telemetry check once")
    parser.add_argument("--notify", action="store_true", help="Send Telegram alert only on state transition")
    parser.add_argument("--force-notify", action="store_true", help="Send Telegram alert even if state unchanged")
    parser.add_argument("--json", action="store_true", help="Output JSON report instead of Verdict Card")
    parser.add_argument("--audit-call", type=str, help="Audit an analyst/X/YouTube claim against Trap Series red flags")
    parser.add_argument("--state-file", type=str, default=str(BASE_DIR / "state" / "state.json"))
    parser.add_argument("--snapshot-file", type=str, help="Offline replay: read JSON snapshot instead of calling APIs")
    parser.add_argument("--out-file", type=str, help="Optional path to save full JSON report")
    args = parser.parse_args()

    rules = _load_json(BASE_DIR / "references" / "trap_rules.json")
    cal_data = _load_json(BASE_DIR / "references" / "calendar_2027.json")

    if args.audit_call:
        print(json.dumps(audit_narrative_text(args.audit_call, rules), indent=2))
        return 0

    snapshot = _load_json(Path(args.snapshot_file)) if args.snapshot_file else collect_live_snapshot()
    report = run_all_detectors(snapshot, rules, cal_data)
    prev = load_state(args.state_file)
    diff = compute_diff(prev, report)
    report["pack_number"] = diff["pack_number"]
    card = format_verdict_card(report, diff)

    if args.out_file:
        os.makedirs(os.path.dirname(args.out_file) or ".", exist_ok=True)
        with open(args.out_file, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

    save_state(args.state_file, diff["next_state"])

    print(json.dumps({"report": report, "diff": diff}, indent=2) if args.json else card)

    if args.force_notify or (args.notify and diff["should_notify"]):
        res = send_telegram(card)
        if res.get("skipped"):
            print(f"[telegram] skipped: {res['reason']}", file=sys.stderr)
        elif not res.get("ok"):
            print(f"[telegram] FAILED: {res}", file=sys.stderr)
            return 2
        else:
            print("[telegram] sent.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
