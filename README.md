# BTC Trap Detector (Standalone 1.0x Spot Edition — v1.1)

<!-- LIVE_STATUS_START -->
## 🟡 Live Status (Pack #26) — `4H=CLEAR | Macro=BEAR_CAUTION`

| Metric | Value |
| :--- | :--- |
| **Pack #** | **`Pack #26`** |
| **Updated** | `2026-12-29 02:55 UTC | 2026-12-29 10:55 SGT` |
| **Next Update** | `2026-12-29 04:08 UTC | 2026-12-29 12:08 SGT` ([Run workflow manually](https://github.com/aikeluargalee-tech/btc-trap-detector/actions/workflows/trap_detector.yml)) |
| **Tactical 4H Verdict** | **`CLEAR`** |
| **Macro Regime Posture** | **`BEAR_CAUTION`** |
| **4H Closed Spot** | **`$49,024.35`** |
| **ETF Gate (T+1)** | **`GREEN`** (Settled 2026-12-24: +281.71M USD · T+1 Pending — unverified (expected NYSE 2026-12-28, lag=1 trading day)) |
| **Public Feeds** | ✅ Binance Vision 4H · ✅ Binance Vision 1D · ✅ OKX OI (oiCcy) · ✅ OKX 8H Funding · ✅ SoSoValue ETF |
| **Posture** | 1.0x spot only — alerts falsify bad impulses, never predict targets |

### Triggered Flags

| Severity | ID | Type | Evidence | If-Then Falsifier |
| :--- | :--- | :--- | :--- | :--- |
| ℹ️ INFO | `trap_07` | `heuristic` | Crowd stop-pocket awareness (no stop-loss prescribed): equal lows cluster near 48688-48741; sitting 0.05% above round $49,000 | Sweep clears below cluster and reclaims, or price moves well away from the shelf. |
| 🟡 WARN | `trap_15` | `heuristic` | Spot 49,024 is -43.79% off 90D high 87,220; 200-DMA=68,307; ETF regime=GREEN. Avoid anchoring to old peaks as 'cheap' while trend/flows remain weak. | completed 4H close > 50,704.68 (42-bar ceiling). |

### Upgrade / Clear Conditions (Deterministic)

- [Tactical 4H] `trap_07`: ⏳ UNMET — `(close < nearest_round OR dist_round_pct > round_proximity_pct) AND dist_to_cluster_pct > cluster_proximity_pct`
- [Macro Regime] `trap_15` · `etf_outflows_halted`: ✅ MET — required `outflow_streak_days == 0` (current=0)
- [Macro Regime] `trap_15` · `etf_regime_upgrade`: ✅ MET — required `GREEN` (current=GREEN)
- [Macro Regime] `trap_15` · `closed_4h_reclaim`: ⏳ UNMET — required `close > level` (level=50,704.68, 42-bar)

**Manual / Unverified:** `trap_05`, `trap_06`, `trap_08`

<details>
<summary>All 18 Checks (Closed-Candle Snapshot)</summary>

| ID | Status | Severity | Type | Evidence |
| :--- | :--- | :--- | :--- | :--- |
| `trap_01` | `CLEAR` | — | `heuristic` | Closed 4H bar (49024.35) sits 3.43% below 60-bar 4H ceiling 50704.68 vs. 9.29% downside to 60-bar floor 44468.00 (room/risk=0.37). |
| `trap_02` | `CLEAR` | — | `heuristic` | Latest completed 4H bar (49024.35) did not reject a key 42-bar shelf. |
| `trap_03` | `CLEAR` | — | `heuristic` | No failed 4H breakout re-entry around 42-bar ceiling (excl. last 4 bars) 50704.68. |
| `trap_04` | `CLEAR` | — | `heuristic` | No active sweep-and-reclaim spring around 42-bar floor (excl. last 4 bars) 44468.00. |
| `trap_05` | `MANUAL_ONLY` | — | `heuristic` | DATA UNAVAILABLE — CoinGlass liquidation heatmaps require Professional API tier ($699/mo); inspect 24h/48h/3D map manually. |
| `trap_06` | `MANUAL_ONLY` | — | `heuristic` | DATA UNAVAILABLE — CoinGlass liquidation heatmaps require Professional API tier ($699/mo); discount 7D/30D/90D bands >=6% away. |
| `trap_07` | `TRIGGERED` | ℹ️ INFO | `heuristic` | Crowd stop-pocket awareness (no stop-loss prescribed): equal lows cluster near 48688-48741; sitting 0.05% above round $49,000 |
| `trap_08` | `MANUAL_ONLY` | — | `mechanic` | DATA UNAVAILABLE — live L2 order-book spoofing outside 4H closed-candle scope. |
| `trap_09` | `CLEAR` | — | `mechanic` | 24H spot -0.52%, OKX USD OI -2.98%, native BTC-unit OI -3.56% (ratio cross-check -2.47%). No fake-deleveraging divergence flagged. |
| `trap_10` | `CLEAR` | — | `mechanic` | Latest funding +0.0044%/8h sits in typical clamp deadband (neutral — ignore 'overheated' noise). OKX venue only. |
| `trap_11` | `CLEAR` | — | `heuristic` | 12H spot +1.81%, OKX BTC-unit OI -3.61% (no short-covering hollow bounce flagged). |
| `trap_12` | `CLEAR` | ℹ️ INFO | `mechanic` | Settled US Spot BTC ETF regime=GREEN (latest settled 2026-12-24: $281,710,396; outflow_streak=0d). T+1 Pending — unverified: expected NYSE session 2026-12-28 not yet settled (lag=1 trading day; never assume $0 flow). |
| `trap_13` | `CLEAR` | — | `mechanic` | Active weekday session (REGULAR_WEEKDAY); latest 4H move 0.89%. |
| `trap_14` | `CLEAR` | — | `mechanic` | No scheduled FOMC/CPI/PCE/NFP/Deribit-expiry blackout active right now. |
| `trap_15` | `TRIGGERED` | 🟡 WARN | `heuristic` | Spot 49,024 is -43.79% off 90D high 87,220; 200-DMA=68,307; ETF regime=GREEN. Avoid anchoring to old peaks as 'cheap' while trend/flows remain weak. |
| `trap_16` | `CLEAR` | — | `heuristic` | 4H EMA9(48,853)<EMA21(48,903), RSI=52.4, MACD_hist=-195.5; price sits at 73.1% of 42-bar range [44,468–50,705]. |
| `b1_regime` | `CLEAR` | — | `heuristic` | 4H ATR(14)=797.2 vs 60-bar median 928.0 (0.86x). Volatility within historical baseline. |
| `x1_euphoria_exit` | `CLEAR` | — | `heuristic` | Bonus exit-risk check: spot -28.2% vs 200-DMA (68,307), latest 8H funding +0.0044%. |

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
