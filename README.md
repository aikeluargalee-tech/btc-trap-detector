# BTC Trap Detector (Standalone 1.0x Spot Edition — v1.1)

<!-- LIVE_STATUS_START -->
## 🔴 Live Status (Pack #33) — `4H=HIGH | Macro=BEAR_CAUTION`

| Metric | Value |
| :--- | :--- |
| **Pack #** | **`Pack #33`** |
| **Updated** | `2026-12-31 16:19 UTC | 2027-01-01 00:19 SGT` |
| **Next Update** | `2026-12-31 20:08 UTC | 2027-01-01 04:08 SGT` ([Run workflow manually](https://github.com/aikeluargalee-tech/btc-trap-detector/actions/workflows/trap_detector.yml)) |
| **Tactical 4H Verdict** | **`HIGH`** |
| **Macro Regime Posture** | **`BEAR_CAUTION`** |
| **4H Closed Spot** | **`$49,647.44`** |
| **ETF Gate (T+1)** | **`AMBER`** (Settled 2026-12-30: +53.15M USD (up to date vs NYSE 2026-12-30)) |
| **Public Feeds** | ✅ Binance Vision 4H · ✅ Binance Vision 1D · ✅ OKX OI (oiCcy) · ✅ OKX 8H Funding · ✅ SoSoValue ETF |
| **Posture** | 1.0x spot only — alerts falsify bad impulses, never predict targets |

### Triggered Flags

| Severity | ID | Type | Evidence | If-Then Falsifier |
| :--- | :--- | :--- | :--- | :--- |
| 🔴 HIGH | `trap_03` | `heuristic` | Bull trap / SFP: prior 4H close broke above 42-bar ceiling (excl. last 4 bars) 50704.68, then latest 4H closed back inside at 49647.44. | Completed 4H close firmly back above 42-bar ceiling (50704.68) followed by defended polarity retest. |
| 🟡 WARN | `trap_15` | `heuristic` | Spot 50,000 is -42.67% off 90D high 87,220; 200-DMA=68,157; ETF regime=AMBER. Avoid anchoring to old peaks as 'cheap' while trend/flows remain weak. | settled ETF regime upgrades to GREEN (currently AMBER) AND completed 4H close > 50,704.68 (42-bar ceiling). |

### Upgrade / Clear Conditions (Deterministic)

- [Tactical 4H] `trap_03`: ⏳ UNMET — `closed_4h_close > ceiling`
- [Macro Regime] `trap_15` · `etf_outflows_halted`: ✅ MET — required `outflow_streak_days == 0` (current=0)
- [Macro Regime] `trap_15` · `etf_regime_upgrade`: ⏳ UNMET — required `GREEN` (current=AMBER)
- [Macro Regime] `trap_15` · `closed_4h_reclaim`: ⏳ UNMET — required `close > level` (level=50,704.68, 42-bar)

**Manual / Unverified:** `trap_05`, `trap_06`, `trap_08`

<details>
<summary>All 18 Checks (Closed-Candle Snapshot)</summary>

| ID | Status | Severity | Type | Evidence |
| :--- | :--- | :--- | :--- | :--- |
| `trap_01` | `CLEAR` | — | `heuristic` | Closed 4H bar (49647.44) sits 4.12% below 60-bar 4H ceiling 51691.63 vs. 10.43% downside to 60-bar floor 44468.00 (room/risk=0.39). |
| `trap_02` | `CLEAR` | — | `heuristic` | Latest completed 4H bar (49647.44) did not reject a key 42-bar shelf. |
| `trap_03` | `TRIGGERED` | 🔴 HIGH | `heuristic` | Bull trap / SFP: prior 4H close broke above 42-bar ceiling (excl. last 4 bars) 50704.68, then latest 4H closed back inside at 49647.44. |
| `trap_04` | `CLEAR` | — | `heuristic` | No active sweep-and-reclaim spring around 42-bar floor (excl. last 4 bars) 46889.68. |
| `trap_05` | `MANUAL_ONLY` | — | `heuristic` | DATA UNAVAILABLE — CoinGlass liquidation heatmaps require Professional API tier ($699/mo); inspect 24h/48h/3D map manually. |
| `trap_06` | `MANUAL_ONLY` | — | `heuristic` | DATA UNAVAILABLE — CoinGlass liquidation heatmaps require Professional API tier ($699/mo); discount 7D/30D/90D bands >=6% away. |
| `trap_07` | `CLEAR` | — | `heuristic` | Crowd stop-pocket awareness (no stop-loss prescribed): equal lows cluster near 47703-47736 |
| `trap_08` | `MANUAL_ONLY` | — | `mechanic` | DATA UNAVAILABLE — live L2 order-book spoofing outside 4H closed-candle scope. |
| `trap_09` | `CLEAR` | — | `mechanic` | 24H spot +1.55%, OKX USD OI +7.50%, native BTC-unit OI +5.21% (ratio cross-check +5.86%). No fake-deleveraging divergence flagged. |
| `trap_10` | `CLEAR` | — | `mechanic` | Latest funding +0.0100%/8h sits in typical clamp deadband (neutral — ignore 'overheated' noise). OKX venue only. |
| `trap_11` | `CLEAR` | — | `heuristic` | 12H spot -2.90%, OKX BTC-unit OI -2.67% (no short-covering hollow bounce flagged). |
| `trap_12` | `CLEAR` | — | `mechanic` | Settled US Spot BTC ETF regime=AMBER (latest settled 2026-12-30: $53,145,058; outflow_streak=0d). Up to date vs expected NYSE session 2026-12-30; no unsettled T+1 lag detected. |
| `trap_13` | `CLEAR` | — | `mechanic` | Active weekday session (REGULAR_WEEKDAY); latest 4H move 2.78%. |
| `trap_14` | `CLEAR` | — | `mechanic` | No scheduled FOMC/CPI/PCE/NFP/Deribit-expiry blackout active right now. |
| `trap_15` | `TRIGGERED` | 🟡 WARN | `heuristic` | Spot 50,000 is -42.67% off 90D high 87,220; 200-DMA=68,157; ETF regime=AMBER. Avoid anchoring to old peaks as 'cheap' while trend/flows remain weak. |
| `trap_16` | `CLEAR` | — | `heuristic` | 4H EMA9(49,886)>EMA21(49,357), RSI=53.3, MACD_hist=+219.3; price sits at 49.1% of 42-bar range [47,676–51,692]. |
| `b1_regime` | `CLEAR` | — | `heuristic` | 4H ATR(14)=905.1 vs 60-bar median 891.2 (1.02x). Volatility within historical baseline. |
| `x1_euphoria_exit` | `CLEAR` | — | `heuristic` | Bonus exit-risk check: spot -26.6% vs 200-DMA (68,157), latest 8H funding +0.0100%. |

</details>
<!-- LIVE_STATUS_END -->

Self-contained, deterministic Python trap detector and Google Antigravity Agent Skill built strictly from the 16-article Field Guide + `B1` regime-shift framework (+ `x1_euphoria_exit` bonus bull-top exit-risk check). Zero dependency on other repos, dashboards, paid APIs, or runtime LLM calls.

## What's New in v1.1 (Dec 22, 2026)
- **Fixed `notify_telegram.py` newline syntax** so Telegram formatting runs cleanly out of the box.
- **Populated `references/calendar_2027.json`:** Added all 12 official BLS 2027 CPI dates, scheduled BEA 2027 Personal Income & Outlays (PCE) dates, the Dec 23, 2026 PCE release, and the Dec 24, 2026 NYSE early close alongside the revised 2027 FOMC schedule (no Dec 2027 meeting; Oct 26–27 strategy-only) and NYSE 2027 holidays.
- **Corrected CoinGlass API tier note:** Liquidation heatmaps require CoinGlass Professional API ($699/mo per official docs), not Hobbyist ($29/mo), so `trap_05` and `trap_06` stay `MANUAL_ONLY`.
- **Added `ANTIGRAVITY_START_PROMPT.md`:** Ready to copy/paste directly into Google Antigravity on first launch.

## Quick Start (Ubuntu / Windows / Termux)
```bash
python --version   # Python 3.11+ recommended (Windows: pip install -r requirements.txt)
python -m unittest discover -s tests -v
python scripts/run_detector.py --once
python scripts/run_detector.py --audit-call "Massive short squeeze guaranteed, $4B OI wiped = clean reset!"
python scripts/backtest_replay.py
```

## Google Antigravity Usage
1. Unzip `btc-trap-detector-v1.1-kit.zip` into a fresh local folder.
2. Open `btc-trap-detector/` in Google Antigravity (App, CLI, or IDE). Antigravity auto-discovers `.agents/skills/btc-trap-detector/SKILL.md`.
3. Paste the prompt from `ANTIGRAVITY_START_PROMPT.md`.

## Optional Autonomous 4H Closed-Candle Runs (GitHub Actions)
1. Push `btc-trap-detector/` to a new GitHub repo.
2. Add optional Repository Secrets: `SOSO_API_KEY` (free SoSoValue API key), `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.
3. `.github/workflows/trap_detector.yml` runs at `8 */4 * * *` (UTC), runs unit tests first, updates `state/state.json`, and pings Telegram only on state transitions or feed drops.
