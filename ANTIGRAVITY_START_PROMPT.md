# ANTIGRAVITY START PROMPT — BTC Trap Detector (v1.1 Standalone)

Copy and paste the block below directly into **Google Antigravity** after unzipping and opening this `btc-trap-detector/` folder as your workspace.

```text
You are working inside a brand-new standalone workspace: `btc-trap-detector/`.
The Antigravity Agent Skill is already installed at `.agents/skills/btc-trap-detector/SKILL.md`.
Read `README.md`, `SKILL.md`, `references/trap_rules.json`, and `references/calendar_2027.json` first.

Do these steps in order — do NOT modify other repos or add paid APIs or runtime LLM calls:

1. Verify environment & offline tests:
   - Check Python version (`python3 --version` or `python --version`). On Windows, install `tzdata` from `requirements.txt` so `zoneinfo("America/New_York")` works.
   - Run `python -m unittest discover -s tests -v`. All 10 tests must pass.

2. Verify live public endpoints (read-only smoke test, zero keys required):
   - Run `python scripts/run_detector.py --once` and confirm live `data-api.binance.vision` spot bars (4H & 1D) and keyless OKX `BTC-USDT-SWAP` coin-unit OI (`oiCcy`) + 8H funding return cleanly.
   - Confirm `trap_12` reports `DATA UNAVAILABLE — unverified` if `SOSO_API_KEY` is not set (never `$0`).
   - Confirm `trap_05`, `trap_06`, and `trap_08` stay `MANUAL_ONLY` (CoinGlass liquidation heatmaps require Professional API tier, no free tier).
   - Do NOT add `fapi.binance.com` anywhere.

3. Check calibration & tune noisy rules:
   - Run `python scripts/backtest_replay.py`.
   - Print trigger rates over the replay window and flag any heuristic rule firing >25% of bars as potentially noisy. Suggest threshold tweaks ONLY in `references/trap_rules.json` and wait for my approval before applying changes.

4. Verify calendar accuracy:
   - Confirm `references/calendar_2027.json` covers: revised 2027 FOMC schedule (Oct 26-27 strategy-only, no December meeting), NYSE 2027 holidays + Dec 24, 2026 & Nov 26, 2027 early closes, all 12 official BLS 2027 CPI release dates, and scheduled BEA 2027 PCE dates (check if BEA has posted the Jan 2027 release for Dec 2026 ref month yet and ask before editing).

5. Test the narrative BS-detector:
   - Run: `python scripts/run_detector.py --audit-call "BTC guaranteed to dump to $19K, $4B OI wiped = clean reset, just basis trade unwind!"`

6. Optional GitHub Actions + Telegram deployment (ask me before pushing or creating a repo):
   - Explain the exact secrets (`SOSO_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) I should add in GitHub Repository Settings -> Secrets and variables -> Actions.
   - Verify `.github/workflows/trap_detector.yml` runs on `8 */4 * * *` (UTC, 8 min post-4H-close) and only pings Telegram on state transitions or feed regressions.

Rules to preserve at all times:
- 1.0x spot only (never leverage, margin, perpetuals, or tight stop-loss advice).
- Zero fabrication: missing/unsettled data must print `DATA UNAVAILABLE — unverified`.
- Timestamps strictly `UTC` and `SGT (UTC+8)` — never `MYT`.
```
