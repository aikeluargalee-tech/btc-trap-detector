"""Render state/latest_report.json into GitHub Actions Job Summary and README live status block."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.timeutil import fmt_dual_ts

START_MARKER = "<!-- LIVE_STATUS_START -->"
END_MARKER = "<!-- LIVE_STATUS_END -->"


def _fmt_verdict_icon(verdict: str) -> str:
    if "VETO" in verdict:
        return "🛑"
    if "HIGH" in verdict:
        return "🔴"
    if "WARN" in verdict or "CAUTION" in verdict:
        return "🟡"
    return "🟢"


def _fmt_sev(sev: str) -> str:
    return {"VETO": "🛑 VETO", "HIGH": "🔴 HIGH", "WARN": "🟡 WARN", "INFO": "ℹ️ INFO"}.get(sev, "—")


def _esc(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def build_markdown(report: dict) -> str:
    dt = datetime.fromisoformat(report["evaluated_at_utc"].replace("Z", "+00:00")).astimezone(timezone.utc)
    spot = f"${report['spot_close_4h']:,.2f}" if report.get("spot_close_4h") is not None else "DATA UNAVAILABLE — unverified"
    verdict = report.get("verdict", "UNVERIFIED")
    etf = report.get("etf_regime", {})
    etf_v = etf.get("verdict", "UNVERIFIED")
    etf_detail = etf.get("note", "DATA UNAVAILABLE — unverified")
    if etf.get("latest_settled_date") and etf.get("latest_settled_flow_usd") is not None:
        flow_m = etf["latest_settled_flow_usd"] / 1e6
        etf_detail = f"Settled `{etf['latest_settled_date']}`: `{flow_m:+,.2f}M USD`" + (
            f" · newest `{etf.get('newest_row_date')}` T+1 Pending — unverified" if etf.get("pending_t1") else ""
        )

    sources = report.get("sources_ok", {})
    feed_labels = [
        ("candles_4h", "Binance Vision 4H"),
        ("candles_1d", "Binance Vision 1D"),
        ("okx_oi_4h", "OKX OI (oiCcy)"),
        ("okx_funding", "OKX 8H Funding"),
        ("sosovalue_etf", "SoSoValue ETF"),
    ]
    feed_str = " · ".join(f"{'✅' if sources.get(k) else '❌'} {label}" for k, label in feed_labels)

    lines = [
        f"## {_fmt_verdict_icon(verdict)} Live Status — `{verdict}`",
        "",
        "| Metric | Value |",
        "| :--- | :--- |",
        f"| **Updated** | `{fmt_dual_ts(dt)}` |",
        f"| **4H Closed Spot** | **`{spot}`** |",
        f"| **ETF Gate (T+1)** | **`{etf_v}`** ({etf_detail}) |",
        f"| **Public Feeds** | {feed_str} |",
        f"| **Posture** | 1.0x spot only — alerts falsify bad impulses, never predict targets |",
        "",
    ]

    results = report.get("results", [])
    triggered = [r for r in results if r.get("triggered")]
    if triggered:
        lines.extend([
            "### Triggered Flags",
            "",
            "| Severity | ID | Type | Evidence | If-Then Falsifier |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ])
        for r in triggered:
            lines.append(
                f"| {_fmt_sev(r['severity'])} | `{r['id']}` | `{r['confidence']}` | {_esc(r['evidence'])} | {_esc(r['falsifier'])} |"
            )
        lines.append("")
    else:
        lines.extend(["### Triggered Flags", "", "No automated traps triggered on closed 4H/1D bars.", ""])

    manual = [r["id"] for r in results if r.get("status") in ("MANUAL_ONLY", "UNVERIFIED")]
    if manual:
        lines.append(f"**Manual / Unverified:** {', '.join(f'`{m}`' for m in manual)}")
        lines.append("")

    lines.extend([
        "<details>",
        "<summary>All 18 Checks (Closed-Candle Snapshot)</summary>",
        "",
        "| ID | Status | Severity | Type | Evidence |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ])
    for r in results:
        lines.append(
            f"| `{r['id']}` | `{r['status']}` | {_fmt_sev(r['severity'])} | `{r['confidence']}` | {_esc(r['evidence'])} |"
        )
    lines.extend(["", "</details>", ""])
    return "\n".join(lines)


def update_readme(readme_path: Path, block_md: str) -> bool:
    if not readme_path.exists():
        return False
    text = readme_path.read_text(encoding="utf-8")
    wrapped = f"{START_MARKER}\n{block_md.strip()}\n{END_MARKER}"
    if START_MARKER in text and END_MARKER in text:
        before = text.split(START_MARKER, 1)[0]
        after = text.split(END_MARKER, 1)[1]
        new_text = f"{before}{wrapped}{after}"
    else:
        lines = text.splitlines(keepends=True)
        if lines and lines[0].startswith("# "):
            new_text = lines[0] + "\n" + wrapped + "\n\n" + "".join(lines[1:]).lstrip("\r\n")
        else:
            new_text = wrapped + "\n\n" + text
    if new_text != text:
        readme_path.write_text(new_text, encoding="utf-8")
        return True
    return False


def main() -> int:
    report_path = BASE_DIR / "state" / "latest_report.json"
    if not report_path.exists():
        print("No state/latest_report.json found; skipping summary render.", file=sys.stderr)
        return 0
    report = json.loads(report_path.read_text(encoding="utf-8"))
    md = build_markdown(report)

    summary_file = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as f:
            f.write(md + "\n")

    changed = update_readme(BASE_DIR / "README.md", md)
    print(f"Summary rendered (README updated={changed}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
