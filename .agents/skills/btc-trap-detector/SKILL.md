---
name: btc-trap-detector
description: Standalone 1.0x spot BTC Trap Detector and narrative auditor built from the 16-trap Field Guide + B1 regime filter. Use when auditing a BTC chart setup, checking live closed-candle traps, inspecting a YouTube/X call for red flags, or running a manual trap sweep without leverage or stop-loss advice.
---

# BTC Trap Detector (Standalone 1.0x Spot Skill)

## Strict Rules
1. **1.0x spot only.** Do not propose leverage, margin, perpetuals, or tight stop-loss orders. Treat `trap_07` strictly as a **crowd stop-pocket marker**.
2. **Zero fabrication.** If any feed, heatmap, L2 depth, or T+1 ETF row is missing or unsettled, print `DATA UNAVAILABLE — unverified` (never `$0`, approximations, or placeholders).
3. **Timestamps strictly in `UTC` and `SGT (UTC+8)`** — never use `MYT`.
4. **Closed candles only.** Never react to mid-candle pokes. Always verify against `references/trap_rules.json` and `references/calendar_2027.json`.
5. **No LLM in scheduled runtime.** Run the deterministic Python scripts below.

## Commands
- Live check + Verdict Card: `python scripts/run_detector.py --once`
- Live check + Telegram (state transitions only): `python scripts/run_detector.py --once --notify`
- Audit a viral claim / video quote: `python scripts/run_detector.py --audit-call "<quote>"`
- Calibration replay (OKX 3mo funding + recent 4H OI): `python scripts/backtest_replay.py`
- Run unit tests: `python -m unittest discover -s tests -v`

## Required Verdict Format
Always report:
1. Dual timestamp (`UTC | SGT`)
2. Overall Verdict (`STAND ASIDE / VETO ACTIVE`, `TRAP DETECTED (HIGH)`, `CAUTION / TRAP WARNING`, or `NO OBVIOUS AUTOMATED TRAP (CONDITIONAL)`)
3. Flagged IDs tagged `mechanic` vs `heuristic`
4. Explicit `If-Then` falsifier per triggered flag
5. Manual/Unverified items (`trap_05`, `trap_06`, `trap_08`, or missing `SOSO_API_KEY` ETF feed)
