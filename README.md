# BTC Trap Detector (Standalone 1.0x Spot Edition — v1.1)

<!-- LIVE_STATUS_START -->
## 🔴 Live Status (Pack #37) — `4H=HIGH | Macro=BEAR_CAUTION`

| Metric | Value |
| :--- | :--- |
| **Pack #** | **`Pack #37`** |
| **Updated** | `2027-01-02 05:56 UTC | 2027-01-02 13:56 SGT` |
| **Next Update** | `2027-01-02 08:08 UTC | 2027-01-02 16:08 SGT` ([Run workflow manually](https://github.com/aikeluargalee-tech/btc-trap-detector/actions/workflows/trap_detector.yml)) |
| **Tactical 4H Verdict** | **`HIGH`** |
| **Macro Regime Posture** | **`BEAR_CAUTION`** |
| **4H Closed Spot** | **`$47,291.41`** |
| **ETF Gate (T+1)** | **`AMBER`** (Settled 2026-12-31: -32.34M USD (up to date vs NYSE 2026-12-31)) |
| **Public Feeds** | ✅ Binance Vision 4H · ✅ Binance Vision 1D · ✅ OKX OI (oiCcy) · ✅ OKX 8H Funding · ✅ SoSoValue ETF |
| **Posture** | 1.0x spot only — alerts falsify bad impulses, never predict targets |

### Triggered Flags

| Severity | ID | Type | Evidence | If-Then Falsifier |
| :--- | :--- | :--- | :--- | :--- |
| ℹ️ INFO | `trap_02` | `heuristic` | 4H bar swept below 42-bar floor 47021.51 (low 46411.19) then closed back above at 47291.41 (lower wick 89%). | Subsequent 4H body close holding cleanly beyond the level (wick <= 35%). |
| 🔴 HIGH | `trap_09` | `mechanic` | 24H spot -3.93%, OKX USD OI -5.66%, native BTC-unit OI -0.67% (ratio cross-check -1.81%). FAKE DELEVERAGING: USD OI fell via price effect while coin-unit leverage stayed flat/rose. | Native coin-unit OI drops <= -8.0% on genuine flush. |
| 🟡 WARN | `trap_15` | `heuristic` | Spot 47,381 is -45.54% off 90D high 86,999; 200-DMA=67,980; ETF regime=AMBER. Avoid anchoring to old peaks as 'cheap' while trend/flows remain weak. | settled ETF outflows halt (currently outflow_streak=1d) AND settled ETF regime upgrades to GREEN (currently AMBER) AND completed 4H close > 51,691.63 (42-bar ceiling). |

### Upgrade / Clear Conditions (Deterministic)

- [Tactical 4H] `trap_02`: ⏳ UNMET — `Subsequent 4H body close holding cleanly beyond the level (wick <= 35%).`
- [Tactical 4H] `trap_09`: ⏳ UNMET — `native_coin_oi_pct <= threshold`
- [Macro Regime] `trap_15` · `etf_outflows_halted`: ⏳ UNMET — required `outflow_streak_days == 0` (current=1)
- [Macro Regime] `trap_15` · `etf_regime_upgrade`: ⏳ UNMET — required `GREEN` (current=AMBER)
- [Macro Regime] `trap_15` · `closed_4h_reclaim`: ⏳ UNMET — required `close > level` (level=51,691.63, 42-bar)

**Manual / Unverified:** `trap_05`, `trap_06`, `trap_08`

<details>
<summary>All 18 Checks (Closed-Candle Snapshot)</summary>

| ID | Status | Severity | Type | Evidence |
| :--- | :--- | :--- | :--- | :--- |
| `trap_01` | `CLEAR` | — | `heuristic` | Closed 4H bar (47291.41) sits 9.30% below 60-bar 4H ceiling 51691.63 vs. 2.45% downside to 60-bar floor 46132.61 (room/risk=3.80). |
| `trap_02` | `TRIGGERED` | ℹ️ INFO | `heuristic` | 4H bar swept below 42-bar floor 47021.51 (low 46411.19) then closed back above at 47291.41 (lower wick 89%). |
| `trap_03` | `CLEAR` | — | `heuristic` | No failed 4H breakout re-entry around 42-bar ceiling (excl. last 4 bars) 51691.63. |
| `trap_04` | `CLEAR` | — | `heuristic` | No active sweep-and-reclaim spring around 42-bar floor (excl. last 4 bars) 47676.34. |
| `trap_05` | `MANUAL_ONLY` | — | `heuristic` | DATA UNAVAILABLE — CoinGlass liquidation heatmaps require Professional API tier ($699/mo); inspect 24h/48h/3D map manually. |
| `trap_06` | `MANUAL_ONLY` | — | `heuristic` | DATA UNAVAILABLE — CoinGlass liquidation heatmaps require Professional API tier ($699/mo); discount 7D/30D/90D bands >=6% away. |
| `trap_07` | `CLEAR` | — | `heuristic` | No obvious equal-low or round-number crowd pocket immediately underneath price. |
| `trap_08` | `MANUAL_ONLY` | — | `mechanic` | DATA UNAVAILABLE — live L2 order-book spoofing outside 4H closed-candle scope. |
| `trap_09` | `TRIGGERED` | 🔴 HIGH | `mechanic` | 24H spot -3.93%, OKX USD OI -5.66%, native BTC-unit OI -0.67% (ratio cross-check -1.81%). FAKE DELEVERAGING: USD OI fell via price effect while coin-unit leverage stayed flat/rose. |
| `trap_10` | `CLEAR` | — | `mechanic` | Latest funding -0.0039%/8h outside deadband but below persistent tail extremes (2 settlements). |
| `trap_11` | `CLEAR` | — | `heuristic` | 12H spot -3.69%, OKX BTC-unit OI -3.58% (no short-covering hollow bounce flagged). |
| `trap_12` | `CLEAR` | — | `mechanic` | Settled US Spot BTC ETF regime=AMBER (latest settled 2026-12-31: $-32,336,873; outflow_streak=1d). Up to date vs expected NYSE session 2026-12-31; no unsettled T+1 lag detected. |
| `trap_13` | `CLEAR` | ℹ️ INFO | `mechanic` | THIN LIQUIDITY WINDOW (weekend offline window); latest 4H move 0.19%, vol/24bar-med=1.45x. |
| `trap_14` | `CLEAR` | — | `mechanic` | No scheduled FOMC/CPI/PCE/NFP/Deribit-expiry blackout active right now. |
| `trap_15` | `TRIGGERED` | 🟡 WARN | `heuristic` | Spot 47,381 is -45.54% off 90D high 86,999; 200-DMA=67,980; ETF regime=AMBER. Avoid anchoring to old peaks as 'cheap' while trend/flows remain weak. |
| `trap_16` | `CLEAR` | — | `heuristic` | 4H EMA9(48,645)<EMA21(48,973), RSI=35.1, MACD_hist=-278.7; price sits at 5.8% of 42-bar range [47,022–51,692]. |
| `b1_regime` | `CLEAR` | — | `heuristic` | 4H ATR(14)=872.2 vs 60-bar median 857.7 (1.02x). Volatility within historical baseline. |
| `x1_euphoria_exit` | `CLEAR` | — | `heuristic` | Bonus exit-risk check: spot -30.3% vs 200-DMA (67,980), latest 8H funding -0.0039%. |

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
