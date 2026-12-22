"""Render state/latest_report.json into GitHub Actions Job Summary, README status card, and static docs/index.html."""
from __future__ import annotations

import html
import json
import os
import sys
from datetime import datetime, timedelta, timezone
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


def _verdict_class(verdict: str) -> str:
    if "VETO" in verdict:
        return "sev-veto"
    if "HIGH" in verdict:
        return "sev-high"
    if "WARN" in verdict or "CAUTION" in verdict:
        return "sev-warn"
    return "sev-clear"


def _tactical_explainer(tac_v: str) -> str:
    if tac_v == "VETO":
        return "Hard 4H/mechanic veto active (macro event blackout or RED ETF outflows) — stand aside until cleared."
    if tac_v == "HIGH":
        return "High-risk 4H trap active (bull trap, fake deleveraging, or hollow bounce) — avoid chasing or panic-selling."
    if tac_v == "CAUTION":
        return "Caution-level 4H tactical warning active — verify the listed If-Then falsifiers before acting."
    if tac_v == "CLEAR":
        return "No fast 4H mechanic or tactical trap active (WARN/HIGH/VETO). INFO markers stay visible below."
    return "Legacy or unverified tactical verdict."


def _macro_explainer(mac_v: str) -> str:
    if mac_v == "BEAR_VETO":
        return "Bear regime veto — deep drawdown paired with RED ETF outflows."
    if mac_v == "BEAR_CAUTION":
        return "Slow multi-week caution (below 200-DMA / steep drawdown). Does not escalate Tactical 4H Verdict alone."
    if mac_v == "EUPHORIA_CAUTION":
        return "Bull-top euphoria stretch + elevated funding — guard against round-trip greed."
    if mac_v == "NEUTRAL":
        return "No active macro regime warning."
    return "Legacy or unverified macro posture."


def _fmt_sev(sev: str) -> str:
    return {"VETO": "🛑 VETO", "HIGH": "🔴 HIGH", "WARN": "🟡 WARN", "INFO": "ℹ️ INFO"}.get(sev, "—")


def _sev_class(sev: str) -> str:
    return {"VETO": "sev-veto", "HIGH": "sev-high", "WARN": "sev-warn", "INFO": "sev-info"}.get(sev, "sev-none")


def _esc_md(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def _esc_html(text: object) -> str:
    return html.escape(str(text), quote=True)


WORKFLOW_URL = "https://github.com/aikeluargalee-tech/btc-trap-detector/actions/workflows/trap_detector.yml"


def _next_scheduled_run(dt_utc: datetime) -> datetime:
    """Return next UTC run matching cron '8 */4 * * *' strictly after dt_utc."""
    base = dt_utc.replace(minute=8, second=0, microsecond=0)
    next_hour = ((dt_utc.hour // 4) * 4)
    candidate = base.replace(hour=next_hour)
    if candidate <= dt_utc:
        candidate = candidate + timedelta(hours=4)
    return candidate


def _verdict_explainer(verdict: str) -> str:
    if "VETO" in verdict:
        return "Stand aside — a hard mechanic veto is active (macro event blackout or RED ETF outflow regime). Wait for the veto window to pass and a closed 4H bar to confirm."
    if "HIGH" in verdict:
        return "High-risk trap active — strong bull/bear trap, fake deleveraging, or hollow rally detected. Avoid acting on the impulse until the listed If-Then falsifier clears."
    if "WARN" in verdict or "CAUTION" in verdict:
        return "Elevated caution — at least one warning signal is active (e.g., chasing resistance, thin-volume move, or weak trend). Slow down and verify the If-Then falsifiers before buying or selling spot."
    return "No automated trap flagged on closed 4H/1D bars — still check manual items (trap_05, trap_06, trap_08) before acting."


def _extract_summary_fields(report: dict) -> dict:
    dt = datetime.fromisoformat(report["evaluated_at_utc"].replace("Z", "+00:00")).astimezone(timezone.utc)
    next_dt = _next_scheduled_run(dt)
    spot = f"${report['spot_close_4h']:,.2f}" if report.get("spot_close_4h") is not None else "DATA UNAVAILABLE — unverified"
    raw_v = report.get("verdict", "UNVERIFIED")
    if isinstance(raw_v, dict):
        tac_v = raw_v.get("tactical_4h_verdict", "UNVERIFIED")
        mac_v = raw_v.get("macro_regime_posture", "UNVERIFIED")
        verdict_label = f"4H={tac_v} | Macro={mac_v}"
        verdict_help = _tactical_explainer(tac_v)
    else:
        tac_v = str(raw_v)
        mac_v = "LEGACY"
        verdict_label = str(raw_v)
        verdict_help = _verdict_explainer(str(raw_v))

    etf = report.get("etf_regime", {})
    etf_v = etf.get("verdict", "UNVERIFIED")
    etf_detail = etf.get("note", "DATA UNAVAILABLE — unverified")
    if etf.get("latest_settled_date") and etf.get("latest_settled_flow_usd") is not None:
        flow_m = etf["latest_settled_flow_usd"] / 1e6
        lag_days = etf.get("lag_trading_days")
        exp_day = etf.get("expected_latest_trading_day")
        if lag_days and lag_days > 0 and exp_day:
            unit = "day" if lag_days == 1 else "days"
            etf_detail = f"Settled {etf['latest_settled_date']}: {flow_m:+,.2f}M USD · T+1 Pending — unverified (expected NYSE {exp_day}, lag={lag_days} trading {unit})"
        elif etf.get("pending_t1"):
            etf_detail = f"Settled {etf['latest_settled_date']}: {flow_m:+,.2f}M USD · newest {etf.get('newest_row_date')} T+1 Pending — unverified"
        elif exp_day:
            etf_detail = f"Settled {etf['latest_settled_date']}: {flow_m:+,.2f}M USD (up to date vs NYSE {exp_day})"
        else:
            etf_detail = f"Settled {etf['latest_settled_date']}: {flow_m:+,.2f}M USD"
    sources = report.get("sources_ok", {})
    feeds = [
        ("Binance Vision 4H", bool(sources.get("candles_4h"))),
        ("Binance Vision 1D", bool(sources.get("candles_1d"))),
        ("OKX OI (oiCcy)", bool(sources.get("okx_oi_4h"))),
        ("OKX 8H Funding", bool(sources.get("okx_funding"))),
        ("SoSoValue ETF", bool(sources.get("sosovalue_etf"))),
    ]
    results = report.get("results", [])
    triggered = [r for r in results if r.get("triggered")]
    manual = [r["id"] for r in results if r.get("status") in ("MANUAL_ONLY", "UNVERIFIED")]
    return {
        "pack_no": report.get("pack_number"),
        "dual_ts": fmt_dual_ts(dt),
        "next_dual_ts": fmt_dual_ts(next_dt),
        "spot": spot,
        "verdict": verdict_label,
        "tac_v": tac_v,
        "mac_v": mac_v,
        "tac_help": _tactical_explainer(tac_v) if isinstance(raw_v, dict) else verdict_help,
        "mac_help": _macro_explainer(mac_v),
        "verdict_help": verdict_help,
        "is_split_verdict": isinstance(raw_v, dict),
        "upgrade_conditions": report.get("upgrade_conditions", {"tactical_4h": [], "macro_regime": []}),
        "etf_v": etf_v,
        "etf_detail": etf_detail,
        "feeds": feeds,
        "results": results,
        "triggered": triggered,
        "manual": manual,
    }


def _format_upgrade_conditions_md(uc: dict) -> list[str]:
    lines: list[str] = []
    for scope, label in (("tactical_4h", "Tactical 4H"), ("macro_regime", "Macro Regime")):
        items = uc.get(scope) or []
        for item in items:
            fid = item.get("flag_id", "?")
            if "sub_conditions" in item:
                for sc in item["sub_conditions"]:
                    mark = "✅ MET" if sc.get("already_met") else "⏳ UNMET"
                    extra = f" (level={sc['level']:,.2f}, {sc['lookback_bars']}-bar)" if sc.get("level") is not None else f" (current={sc.get('current')})"
                    lines.append(f"- [{label}] `{fid}` · `{sc['check']}`: {mark} — required `{sc['required']}`{extra}")
            else:
                mark = "✅ MET" if item.get("already_met") else "⏳ UNMET"
                lines.append(f"- [{label}] `{fid}`: {mark} — `{item.get('target_condition', '')}`")
    return lines


def _format_upgrade_conditions_html(uc: dict) -> str:
    items: list[str] = []
    for scope, label in (("tactical_4h", "Tactical 4H"), ("macro_regime", "Macro Regime")):
        for item in uc.get(scope) or []:
            fid = _esc_html(item.get("flag_id", "?"))
            if "sub_conditions" in item:
                for sc in item["sub_conditions"]:
                    mark = "✅ MET" if sc.get("already_met") else "⏳ UNMET"
                    extra = (
                        f" (level={sc['level']:,.2f}, {int(sc['lookback_bars'])}-bar)"
                        if sc.get("level") is not None
                        else f" (current={_esc_html(sc.get('current'))})"
                    )
                    items.append(
                        f"<li>[{_esc_html(label)}] <code>{fid}</code> · <code>{_esc_html(sc['check'])}</code>: "
                        f"{mark} — required <code>{_esc_html(sc['required'])}</code>{extra}</li>"
                    )
            else:
                mark = "✅ MET" if item.get("already_met") else "⏳ UNMET"
                items.append(
                    f"<li>[{_esc_html(label)}] <code>{fid}</code>: {mark} — "
                    f"<code>{_esc_html(item.get('target_condition', ''))}</code></li>"
                )
    if not items:
        return ""
    return (
        '<section class="card" aria-label="Upgrade and clear conditions">'
        '<div class="kpi-label">Upgrade / Clear Conditions (Deterministic)</div>'
        '<ul style="margin:0.4rem 0 0;padding-inline-start:1.2rem;font-size:0.86rem;">'
        + "".join(items)
        + "</ul></section>"
    )


def build_markdown(report: dict) -> str:
    f = _extract_summary_fields(report)
    feed_str = " · ".join(f"{'✅' if ok else '❌'} {label}" for label, ok in f["feeds"])

    pack_label = f"Pack #{f['pack_no']}" if f["pack_no"] is not None else "Pack #—"
    if f["is_split_verdict"]:
        verdict_rows = [
            f"| **Tactical 4H Verdict** | **`{f['tac_v']}`** |",
            f"| **Macro Regime Posture** | **`{f['mac_v']}`** |",
        ]
    else:
        verdict_rows = [f"| **Overall Verdict** | **`{f['verdict']}`** |"]

    lines = [
        f"## {_fmt_verdict_icon(f['verdict'])} Live Status ({pack_label}) — `{f['verdict']}`",
        "",
        "| Metric | Value |",
        "| :--- | :--- |",
        f"| **Pack #** | **`{pack_label}`** |",
        f"| **Updated** | `{f['dual_ts']}` |",
        f"| **Next Update** | `{f['next_dual_ts']}` ([Run workflow manually]({WORKFLOW_URL})) |",
        *verdict_rows,
        f"| **4H Closed Spot** | **`{f['spot']}`** |",
        f"| **ETF Gate (T+1)** | **`{f['etf_v']}`** ({_esc_md(f['etf_detail'])}) |",
        f"| **Public Feeds** | {feed_str} |",
        "| **Posture** | 1.0x spot only — alerts falsify bad impulses, never predict targets |",
        "",
    ]

    if f["triggered"]:
        lines.extend([
            "### Triggered Flags",
            "",
            "| Severity | ID | Type | Evidence | If-Then Falsifier |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ])
        for r in f["triggered"]:
            lines.append(
                f"| {_fmt_sev(r['severity'])} | `{r['id']}` | `{r['confidence']}` | {_esc_md(r['evidence'])} | {_esc_md(r['falsifier'])} |"
            )
        lines.append("")
    else:
        lines.extend(["### Triggered Flags", "", "No automated traps triggered on closed 4H/1D bars.", ""])

    uc_lines = _format_upgrade_conditions_md(f["upgrade_conditions"])
    if uc_lines:
        lines.extend(["### Upgrade / Clear Conditions (Deterministic)", "", *uc_lines, ""])

    if f["manual"]:
        lines.append(f"**Manual / Unverified:** {', '.join(f'`{m}`' for m in f['manual'])}")
        lines.append("")

    lines.extend([
        "<details>",
        "<summary>All 18 Checks (Closed-Candle Snapshot)</summary>",
        "",
        "| ID | Status | Severity | Type | Evidence |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ])
    for r in f["results"]:
        lines.append(
            f"| `{r['id']}` | `{r['status']}` | {_fmt_sev(r['severity'])} | `{r['confidence']}` | {_esc_md(r['evidence'])} |"
        )
    lines.extend(["", "</details>", ""])
    return "\n".join(lines)


def build_data_packet(report: dict) -> str:
    f = _extract_summary_fields(report)
    etf = report.get("etf_regime", {})
    feed_line = ", ".join(f"{label}={'OK' if ok else 'UNAVAILABLE'}" for label, ok in f["feeds"])
    manual_line = ", ".join(f["manual"]) if f["manual"] else "None"
    pack_label = f"Pack #{f['pack_no']}" if f["pack_no"] is not None else "Pack #—"

    if f["is_split_verdict"]:
        verdict_header = [
            f"Tactical 4H Verdict: {f['tac_v']}",
            f"Macro Regime Posture: {f['mac_v']}",
        ]
    else:
        verdict_header = [f"Overall Verdict: {f['verdict']}"]

    etf_lag = etf.get("lag_trading_days")
    exp_day = etf.get("expected_latest_trading_day")
    lag_tag = f", expected_nyse={exp_day}, lag_trading_days={etf_lag}" if exp_day is not None else ""

    lines = [
        "You are reviewing a live closed-candle BTC Trap Detector snapshot (1.0x spot only).",
        "Rules:",
        "- Never suggest leverage, margin, perpetuals, or tight stop-loss orders (treat trap_07 strictly as crowd stop-pocket awareness).",
        "- Zero fabrication: treat any DATA UNAVAILABLE — unverified or MANUAL_ONLY item as unknown (never $0 or guessed).",
        "- Report all timestamps strictly in UTC and SGT (UTC+8).",
        "- Distinguish mechanic vs heuristic flags, and rely ONLY on the deterministic upgrade_conditions below (never invent thresholds).",
        "",
        "Task:",
        "1. Summarize tactical_4h_verdict, macro_regime_posture, and US Spot ETF flow regime (including any T+1 lag) in 3 concise bullets.",
        "2. Name the #1 risk of a bad buy or panic-sell impulse right now.",
        "3. Report the exact unmet upgrade_conditions (do not re-flag sub-conditions with already_met=true).",
        "4. List what I should verify manually (trap_05, trap_06, trap_08) before acting.",
        "",
        f"--- BTC TRAP DETECTOR DATA PACKET ({pack_label}) ---",
        f"Pack: {pack_label}",
        f"Timestamp: {f['dual_ts']}",
        *verdict_header,
        f"4H Closed Spot: {f['spot']}",
        f"ETF Gate (T+1): {f['etf_v']} | {f['etf_detail']} (outflow_streak={etf.get('outflow_streak_days', 0)}d, inflow_streak={etf.get('inflow_streak_days', 0)}d{lag_tag})",
        f"Public Feeds: {feed_line}",
        f"Manual / Unverified: {manual_line}",
        "",
        "Triggered Flags:",
    ]

    if f["triggered"]:
        for r in f["triggered"]:
            lines.append(f"- [{r['severity']}] {r['id']} ({r['confidence']}): {r['evidence']}")
            lines.append(f"  If-Then falsifier: {r['falsifier']}")
    else:
        lines.append("- None triggered on closed 4H/1D bars.")

    lines.extend([
        "",
        "upgrade_conditions (deterministic JSON):",
        json.dumps(f["upgrade_conditions"], indent=2),
        "",
        "All 18 Checks (Closed-Candle Snapshot):",
    ])
    for r in f["results"]:
        metrics = r.get("metrics") or {}
        m_str = f" | metrics={json.dumps(metrics, separators=(',', ':'), sort_keys=True)}" if metrics else ""
        lines.append(f"- {r['id']} | {r['status']} | {r['severity']} | {r['confidence']} | {r['evidence']}{m_str}")

    return "\n".join(lines)


def build_html(report: dict) -> str:
    f = _extract_summary_fields(report)
    packet_text = build_data_packet(report)
    pack_label = f"Pack #{f['pack_no']}" if f["pack_no"] is not None else "Pack #—"
    v_cls = _verdict_class(f["verdict"])
    etf_cls = {"GREEN": "sev-clear", "AMBER": "sev-warn", "RED": "sev-high"}.get(f["etf_v"], "sev-info")

    feed_pills = "".join(
        f'<span class="pill {"feed-ok" if ok else "feed-bad"}">{ "✓" if ok else "✕" } {_esc_html(label)}</span>'
        for label, ok in f["feeds"]
    )

    if f["triggered"]:
        trig_rows = "".join(
            f'<tr>'
            f'<th scope="row"><code>{_esc_html(r["id"])}</code></th>'
            f'<td><span class="badge {_sev_class(r["severity"])}">{_esc_html(r["severity"])}</span></td>'
            f'<td><code>{_esc_html(r["confidence"])}</code></td>'
            f'<td>{_esc_html(r["evidence"])}</td>'
            f'<td>{_esc_html(r["falsifier"])}</td>'
            f'</tr>'
            for r in f["triggered"]
        )
        trig_section = f"""
      <div tabindex="0" role="region" aria-labelledby="triggered-caption" class="table-wrapper">
        <table class="tbl-triggered">
          <caption id="triggered-caption">Triggered Flags</caption>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Severity</th>
              <th scope="col">Type</th>
              <th scope="col">Evidence</th>
              <th scope="col">If-Then Falsifier</th>
            </tr>
          </thead>
          <tbody>{trig_rows}</tbody>
        </table>
      </div>"""
    else:
        trig_section = '<p class="empty">No automated traps triggered on closed 4H/1D bars.</p>'

    all_rows = "".join(
        f'<tr>'
        f'<th scope="row"><code>{_esc_html(r["id"])}</code></th>'
        f'<td><code>{_esc_html(r["status"])}</code></td>'
        f'<td><span class="badge {_sev_class(r["severity"])}">{_esc_html(r["severity"])}</span></td>'
        f'<td><code>{_esc_html(r["confidence"])}</code></td>'
        f'<td>{_esc_html(r["evidence"])}</td>'
        f'</tr>'
        for r in f["results"]
    )

    manual_html = (
        " ".join(f'<span class="pill manual-pill"><code>{_esc_html(m)}</code></span>' for m in f["manual"])
        if f["manual"]
        else '<span class="muted">None</span>'
    )

    if f["is_split_verdict"]:
        tac_cls = _verdict_class(f["tac_v"])
        mac_cls = _verdict_class(f["mac_v"])
        verdict_cards = f"""
      <div class="card">
        <div class="kpi-label">Tactical 4H Verdict</div>
        <p class="kpi-value"><span class="badge {tac_cls}">{_esc_html(f["tac_v"])}</span></p>
        <div class="kpi-sub">{_esc_html(f["tac_help"])}</div>
      </div>
      <div class="card">
        <div class="kpi-label">Macro Regime Posture</div>
        <p class="kpi-value"><span class="badge {mac_cls}">{_esc_html(f["mac_v"])}</span></p>
        <div class="kpi-sub">{_esc_html(f["mac_help"])}</div>
      </div>"""
    else:
        verdict_cards = f"""
      <div class="card">
        <div class="kpi-label">Overall Verdict</div>
        <p class="kpi-value"><span class="badge {v_cls}">{_esc_html(f["verdict"])}</span></p>
        <div class="kpi-sub">{_esc_html(f["verdict_help"])}</div>
      </div>"""

    uc_html = _format_upgrade_conditions_html(f["upgrade_conditions"])

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  <title>BTC Trap Detector — Live Closed-Candle Status</title>
  <style>
    :root {{
      --bg-light: #f6f8fa;
      --bg-dark: #0d1117;
      --card-light: #ffffff;
      --card-dark: #161b22;
      --head-light: #eef2f6;
      --head-dark: #21262d;
      --border-light: #d0d7de;
      --border-dark: #30363d;
      --text-light: #1f2328;
      --text-dark: #e6edf3;
      --muted-light: #59636e;
      --muted-dark: #8b949e;
      --bg: var(--bg-light);
      --card: var(--card-light);
      --head: var(--head-light);
      --border: var(--border-light);
      --text: var(--text-light);
      --muted: var(--muted-light);
      --track: #d8dee4;
      --thumb: #6e7781;
      color-scheme: light dark;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: var(--bg-dark);
        --card: var(--card-dark);
        --head: var(--head-dark);
        --border: var(--border-dark);
        --text: var(--text-dark);
        --muted: var(--muted-dark);
        --track: #161b22;
        --thumb: #6e7681;
      }}
    }}
    @supports (color: light-dark(white, black)) {{
      :root {{
        --bg: light-dark(var(--bg-light), var(--bg-dark));
        --card: light-dark(var(--card-light), var(--card-dark));
        --head: light-dark(var(--head-light), var(--head-dark));
        --border: light-dark(var(--border-light), var(--border-dark));
        --text: light-dark(var(--text-light), var(--text-dark));
        --muted: light-dark(var(--muted-light), var(--muted-dark));
        --track: light-dark(#d8dee4, #161b22);
        --thumb: light-dark(#6e7781, #6e7681);
      }}
    }}
    :root {{ scrollbar-color: var(--thumb) var(--track); }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    .container {{
      max-inline-size: 1120px;
      margin: 0 auto;
      padding: 1.5rem 1rem 3rem;
    }}
    header {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem 1.25rem;
      align-items: baseline;
      justify-content: space-between;
      border-block-end: 1px solid var(--border);
      padding-block-end: 1rem;
      margin-block-end: 1.25rem;
    }}
    h1 {{ font-size: 1.5rem; margin: 0; letter-spacing: -0.02em; }}
    .ts {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.875rem; color: var(--muted); }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 0.875rem;
      margin-block-end: 1.25rem;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 1rem;
    }}
    .kpi-label {{
      font-size: 0.75rem;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
      margin-block-end: 0.35rem;
    }}
    .kpi-value {{
      font-size: 1.25rem;
      font-weight: 700;
      margin: 0;
      word-break: break-word;
    }}
    .kpi-sub {{ font-size: 0.82rem; color: var(--muted); margin-block-start: 0.25rem; }}
    .pills {{ display: flex; flex-wrap: wrap; gap: 0.45rem; margin-block-start: 0.45rem; }}
    .pill {{
      display: inline-block;
      padding: 0.2rem 0.55rem;
      border-radius: 999px;
      font-size: 0.8rem;
      border: 1px solid var(--border);
      background: var(--head);
    }}
    .feed-ok {{ border-color: #2da44e88; color: #2da44e; }}
    .feed-bad {{ border-color: #cf222e88; color: #cf222e; }}
    .badge {{
      display: inline-block;
      padding: 0.15rem 0.5rem;
      border-radius: 6px;
      font-size: 0.75rem;
      font-weight: 700;
      letter-spacing: 0.03em;
      border: 1px solid transparent;
    }}
    .sev-veto {{ background: #cf222e22; color: #cf222e; border-color: #cf222e66; }}
    .sev-high {{ background: #e5534b22; color: #e5534b; border-color: #e5534b66; }}
    .sev-warn {{ background: #d2992222; color: #d29922; border-color: #d2992266; }}
    .sev-info {{ background: #0969da22; color: #2f81f7; border-color: #2f81f766; }}
    .sev-clear {{ background: #2da44e22; color: #2da44e; border-color: #2da44e66; }}
    .sev-none {{ color: var(--muted); border-color: var(--border); }}
    section {{ margin-block-end: 1.5rem; }}
    .table-wrapper {{
      overflow: auto;
      max-inline-size: 100%;
      max-block-size: min(640px, 80vh);
      container-type: inline-size;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
    }}
    table {{
      width: 100%;
      border-collapse: separate;
      border-spacing: 0;
      font-size: 0.875rem;
    }}
    caption {{
      text-align: left;
      font-weight: 700;
      font-size: 1rem;
      padding: 0.85rem 1rem 0.5rem;
      background: var(--card);
    }}
    thead {{
      position: sticky;
      inset-block-start: 0;
      z-index: 2;
    }}
    thead th {{
      background: var(--head);
      text-align: left;
      font-size: 0.75rem;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--muted);
      padding: 0.65rem 0.85rem;
      border-block: 1px solid var(--border);
      white-space: nowrap;
    }}
    tbody th, tbody td {{
      padding: 0.7rem 0.85rem;
      border-block-end: 1px solid var(--border);
      vertical-align: top;
      text-align: left;
    }}
    tbody th {{
      position: sticky;
      inset-inline-start: 0;
      z-index: 1;
      background: var(--card);
      white-space: nowrap;
    }}
    tbody tr:last-child th, tbody tr:last-child td {{ border-block-end: none; }}
    code {{
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.82em;
    }}
    .tbl-triggered {{
      --label-2: "Severity";
      --label-3: "Type";
      --label-4: "Evidence";
      --label-5: "If-Then Falsifier";
    }}
    .tbl-all {{
      --label-2: "Status";
      --label-3: "Severity";
      --label-4: "Type";
      --label-5: "Evidence";
    }}
    @container (width < 600px) {{
      table, thead, tbody, tr, th, td {{ display: block; }}
      thead {{ display: none; }}
      tr {{
        margin: 0.75rem;
        border: 1px solid var(--border);
        border-radius: 8px;
        overflow: hidden;
      }}
      tbody th {{
        position: sticky;
        inset-block-start: 0;
        z-index: 2;
        background: var(--head);
        border-block-end: 1px solid var(--border);
      }}
      tbody td {{
        padding: 0.5rem 0.85rem;
        border-block-end: 1px solid var(--border);
      }}
      tbody td:nth-child(2)::before {{ content: var(--label-2) ": "; font-weight: 600; color: var(--muted); }}
      tbody td:nth-child(3)::before {{ content: var(--label-3) ": "; font-weight: 600; color: var(--muted); }}
      tbody td:nth-child(4)::before {{ content: var(--label-4) ": "; font-weight: 600; color: var(--muted); }}
      tbody td:nth-child(5)::before {{ content: var(--label-5) ": "; font-weight: 600; color: var(--muted); }}
    }}
    .verdict-legend {{
      margin-block-start: 0.55rem;
      font-size: 0.78rem;
      color: var(--muted);
    }}
    .verdict-legend summary {{
      cursor: pointer;
      font-weight: 600;
      user-select: none;
    }}
    .verdict-legend ul {{
      margin: 0.4rem 0 0;
      padding-inline-start: 1.1rem;
      line-height: 1.45;
    }}
    .schedule-bar {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.4rem 1.25rem;
      align-items: center;
      justify-content: space-between;
      font-size: 0.84rem;
      color: var(--muted);
      margin-block-end: 1rem;
      padding: 0.65rem 0.9rem;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
    }}
    .schedule-bar a {{
      color: #2f81f7;
      text-decoration: none;
      font-weight: 600;
    }}
    .schedule-bar a:hover {{ text-decoration: underline; }}
    .empty {{ color: var(--muted); background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 1rem; }}
    .muted {{ color: var(--muted); }}
    footer {{
      border-block-start: 1px solid var(--border);
      padding-block-start: 1rem;
      font-size: 0.82rem;
      color: var(--muted);
    }}
    .header-actions {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.75rem 1rem;
    }}
    .copy {{
      position: relative;
      display: inline-flex;
      align-items: center;
    }}
    .copy-button {{
      display: inline-flex;
      align-items: center;
      gap: 0.45rem;
      min-inline-size: 24px;
      min-block-size: 36px;
      padding: 0.4rem 0.85rem;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--text);
      font: 600 0.85rem/1 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      cursor: pointer;
      transition: background-color 0.15s ease, border-color 0.15s ease;
    }}
    .copy-button:hover {{ background: var(--head); }}
    .copy-button:focus-visible {{ outline: 2px solid #2f81f7; outline-offset: 2px; }}
    .copy-button[data-copied] {{ border-color: #2da44e; color: #2da44e; }}
    .copy-button[data-failed] {{ border-color: #cf222e; color: #cf222e; }}
    .copy-button .icon-check {{ display: none; }}
    .copy-button[data-copied] .icon-copy {{ display: none; }}
    .copy-button[data-copied] .icon-check {{ display: inline; }}
    .tip {{
      position: absolute;
      inset-block-start: calc(100% + 6px);
      inset-inline-end: 0;
      padding: 0.25rem 0.55rem;
      border-radius: 6px;
      font-size: 0.75rem;
      font-weight: 600;
      white-space: nowrap;
      background: var(--head);
      color: var(--text);
      border: 1px solid var(--border);
      opacity: 0;
      pointer-events: none;
      transform: translateY(-2px);
      transition: opacity 0.15s ease, transform 0.15s ease;
      z-index: 10;
    }}
    .copy-button[data-copied] + .tip,
    .copy-button[data-failed] + .tip {{
      opacity: 1;
      transform: translateY(0);
    }}
    @media (prefers-reduced-motion: reduce) {{
      .copy-button, .tip {{ transition: opacity 0.15s ease; transform: none; }}
    }}
    details.packet-box {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
    }}
    details.packet-box summary {{
      cursor: pointer;
      padding: 0.75rem 1rem;
      font-weight: 600;
      font-size: 0.9rem;
      background: var(--head);
      user-select: none;
    }}
    .packet-pre {{
      margin: 0;
      padding: 1rem;
      overflow: auto;
      max-block-size: 360px;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      font-size: 0.8rem;
      line-height: 1.45;
      white-space: pre-wrap;
      word-break: break-word;
      border-block-start: 1px solid var(--border);
    }}
    @supports not (scrollbar-color: auto) {{
      .table-wrapper::-webkit-scrollbar {{ width: 10px; height: 10px; }}
      .table-wrapper::-webkit-scrollbar-thumb {{ background: var(--thumb); }}
      .table-wrapper::-webkit-scrollbar-track {{ background: var(--track); }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>BTC Trap Detector</h1>
        <div class="muted">Standalone 1.0x Spot Edition · Closed 4H/1D Candles</div>
      </div>
      <div class="header-actions">
        <span class="pill" aria-label="Data packet number"><strong>{_esc_html(pack_label)}</strong></span>
        <div class="ts">{_esc_html(f["dual_ts"])}</div>
        <span class="copy">
          <button type="button" class="copy-button" command="--copy" commandfor="data-packet">
            <svg class="icon-copy" aria-hidden="true" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
              <rect x="5" y="5" width="9" height="9" rx="1.5"></rect>
              <path d="M3 11H2.5A1.5 1.5 0 0 1 1 9.5v-7A1.5 1.5 0 0 1 2.5 1h7A1.5 1.5 0 0 1 11 2.5V3"></path>
            </svg>
            <svg class="icon-check" aria-hidden="true" width="15" height="15" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <path d="M3 8.5l3 3 7-7"></path>
            </svg>
            <span>Copy Data Packet</span>
          </button>
          <span class="tip" role="status"></span>
        </span>
      </div>
    </header>

    <section class="schedule-bar" aria-label="Update schedule">
      <div><strong>Next scheduled update:</strong> <code>{_esc_html(f["next_dual_ts"])}</code> <span class="muted">(every 4H, ~1 min to publish)</span></div>
      <div>Need a fresh check now? <a href="{_esc_html(WORKFLOW_URL)}" target="_blank" rel="noopener noreferrer">Run workflow manually →</a></div>
    </section>

    <section class="kpi-grid" aria-label="Key status metrics">
      {verdict_cards}
      <div class="card">
        <div class="kpi-label">4H Closed Spot</div>
        <p class="kpi-value">{_esc_html(f["spot"])}</p>
        <div class="kpi-sub">Source: data-api.binance.vision</div>
      </div>
      <div class="card">
        <div class="kpi-label">US Spot ETF Gate (T+1)</div>
        <p class="kpi-value"><span class="badge {etf_cls}">{_esc_html(f["etf_v"])}</span></p>
        <div class="kpi-sub">{_esc_html(f["etf_detail"])}</div>
      </div>
    </section>

    {uc_html}

    <section class="card" aria-label="Public feed health">
      <div class="kpi-label">Public Feeds</div>
      <div class="pills">{feed_pills}</div>
      <div class="kpi-label" style="margin-block-start: 0.9rem;">Manual / Unverified</div>
      <div class="pills">{manual_html}</div>
    </section>

    <section aria-label="Copyable AI data packet">
      <details class="packet-box">
        <summary>Preview Data Packet (Prompt + Full 18-Check Snapshot)</summary>
        <pre tabindex="0" class="packet-pre"><code id="data-packet">{_esc_html(packet_text)}</code></pre>
      </details>
    </section>

    <section>
      {trig_section}
    </section>

    <section>
      <div tabindex="0" role="region" aria-labelledby="all-caption" class="table-wrapper">
        <table class="tbl-all">
          <caption id="all-caption">All 18 Checks (Closed-Candle Snapshot)</caption>
          <thead>
            <tr>
              <th scope="col">ID</th>
              <th scope="col">Status</th>
              <th scope="col">Severity</th>
              <th scope="col">Type</th>
              <th scope="col">Evidence</th>
            </tr>
          </thead>
          <tbody>{all_rows}</tbody>
        </table>
      </div>
    </section>

    <footer>
      <strong>Posture reminder:</strong> 1.0x spot only — no leverage, margin, perpetuals, or stop-loss advice. Zero fabrication: missing or unsettled feeds show <code>DATA UNAVAILABLE — unverified</code>. Timestamps strictly in <code>UTC</code> and <code>SGT (UTC+8)</code>. Auto-updated every 4H (<code>8 */4 * * *</code> UTC) via GitHub Actions.
    </footer>
  </div>
  <script>
    const timers = new WeakMap();
    let lastMessage = '';

    function report(button, ok) {{
      const tip = button.nextElementSibling;
      clearTimeout(timers.get(button));
      button.removeAttribute('data-copied');
      button.removeAttribute('data-failed');
      let message = ok ? 'Copied' : 'Copy failed';
      if (message === lastMessage) message += '\u00A0';
      lastMessage = message;
      tip.textContent = '';
      void button.offsetWidth;
      button.setAttribute(ok ? 'data-copied' : 'data-failed', '');
      requestAnimationFrame(() => {{ tip.textContent = message; }});
      timers.set(button, setTimeout(() => {{
        button.removeAttribute('data-copied');
        button.removeAttribute('data-failed');
        tip.textContent = '';
      }}, 2000));
    }}

    async function copy(button, target) {{
      // Read textContent so copying still succeeds while the preview <details> is collapsed.
      const text = (target.textContent || '').trim();
      if (!text) return;
      try {{
        await navigator.clipboard.writeText(text);
        report(button, true);
      }} catch {{
        report(button, false);
      }}
    }}

    if ('CommandEvent' in window) {{
      document.addEventListener('command', (event) => {{
        if (event.command === '--copy') copy(event.source, event.target);
      }}, true);
    }} else {{
      document.addEventListener('click', (event) => {{
        if (event.defaultPrevented) return;
        const button = event.target.closest('button[command="--copy"]');
        if (!button) return;
        const target = document.getElementById(button.getAttribute('commandfor'));
        if (target) copy(button, target);
      }});
    }}
  </script>
</body>
</html>
"""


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


def update_docs_page(docs_dir: Path, html_doc: str) -> bool:
    docs_dir.mkdir(parents=True, exist_ok=True)
    nojekyll = docs_dir / ".nojekyll"
    changed = False
    if not nojekyll.exists():
        nojekyll.write_text("", encoding="utf-8")
        changed = True
    index_path = docs_dir / "index.html"
    prev = index_path.read_text(encoding="utf-8") if index_path.exists() else None
    if prev != html_doc:
        index_path.write_text(html_doc, encoding="utf-8")
        changed = True
    return changed


def main() -> int:
    report_path = BASE_DIR / "state" / "latest_report.json"
    if not report_path.exists():
        print("No state/latest_report.json found; skipping summary render.", file=sys.stderr)
        return 0
    report = json.loads(report_path.read_text(encoding="utf-8"))
    md = build_markdown(report)
    html_doc = build_html(report)

    summary_file = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as f:
            f.write(md + "\n")

    readme_changed = update_readme(BASE_DIR / "README.md", md)
    docs_changed = update_docs_page(BASE_DIR / "docs", html_doc)
    print(f"Summary rendered (README updated={readme_changed}, docs updated={docs_changed}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
