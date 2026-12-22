"""Pure, deterministic BTC trap detectors (1.0x spot only, zero LLM calls, zero fabrication)."""
from __future__ import annotations

import statistics
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from .timeutil import (
    active_macro_events,
    check_holiday_status,
    count_nyse_trading_days_between,
    expected_latest_nyse_trading_day,
    is_weekend_thin_window,
)

UNAVAILABLE = "DATA UNAVAILABLE — unverified"
MACRO_IDS = frozenset({"trap_15", "x1_euphoria_exit"})
TACTICAL_4H_IDS = frozenset({
    "trap_01", "trap_02", "trap_03", "trap_04", "trap_07",
    "trap_09", "trap_10", "trap_11", "trap_12", "trap_13",
    "trap_14", "trap_16", "b1_regime",
})


def _ema_operator(ema9: float, ema21: float) -> str:
    if ema9 > ema21:
        return ">"
    if ema9 < ema21:
        return "<"
    return "=="


def _format_trap_16_evidence(
    ema9: float,
    ema21: float,
    rsi: float,
    macd_h: float,
    spent_pct: float,
    sup_low: float,
    res_high: float,
    lb: int,
    triggered: bool,
) -> str:
    op = _ema_operator(ema9, ema21)
    base = (
        f"4H EMA9({ema9:,.0f}){op}EMA21({ema21:,.0f}), RSI={rsi:.1f}, MACD_hist={macd_h:+.1f}; "
        f"price sits at {spent_pct:.1f}% of {lb}-bar range [{sup_low:,.0f}–{res_high:,.0f}]."
    )
    return base + (" LAGGING CONFIRMATION FOMO: redundant oscillators aligned near overhead ceiling." if triggered else "")


def _ema(values: List[float], period: int) -> List[float]:
    if len(values) < period or period <= 0:
        return []
    k = 2.0 / (period + 1.0)
    out = [sum(values[:period]) / period]
    for v in values[period:]:
        out.append(v * k + out[-1] * (1.0 - k))
    return out


def _rsi(closes: List[float], period: int = 14) -> Optional[float]:
    if len(closes) <= period:
        return None
    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, period + 1)]
    losses = [max(-(closes[i] - closes[i - 1]), 0.0) for i in range(1, period + 1)]
    avg_gain, avg_loss = sum(gains) / period, sum(losses) / period
    for i in range(period + 1, len(closes)):
        diff = closes[i] - closes[i - 1]
        avg_gain = (avg_gain * (period - 1) + max(diff, 0.0)) / period
        avg_loss = (avg_loss * (period - 1) + max(-diff, 0.0)) / period
    if avg_loss == 0.0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100.0 - (100.0 / (1.0 + avg_gain / avg_loss))


def _macd_histogram(closes: List[float], fast: int = 12, slow: int = 26, signal: int = 9) -> Optional[float]:
    if len(closes) < slow + signal:
        return None
    ef, es = _ema(closes, fast), _ema(closes, slow)
    offset = len(ef) - len(es)
    macd_line = [ef[i + offset] - es[i] for i in range(len(es))]
    sig_line = _ema(macd_line, signal)
    return (macd_line[-1] - sig_line[-1]) if sig_line else None


def _atr_series(candles: List[Dict[str, float]], period: int = 14) -> List[float]:
    if len(candles) <= period:
        return []
    trs = [
        max(candles[i]["high"] - candles[i]["low"], abs(candles[i]["high"] - candles[i - 1]["close"]), abs(candles[i]["low"] - candles[i - 1]["close"]))
        for i in range(1, len(candles))
    ]
    if len(trs) < period:
        return []
    atrs = [sum(trs[:period]) / period]
    for tr in trs[period:]:
        atrs.append((atrs[-1] * (period - 1) + tr) / period)
    return atrs


def exact_coin_oi_change(usd_oi_pct: float, spot_pct: float) -> float:
    """Exact BTC-unit OI change (%) from USD notional OI change (%) and spot change (%)."""
    denom = 1.0 + spot_pct / 100.0
    if denom <= 0:
        raise ValueError("spot_pct must be > -100%")
    return (((1.0 + usd_oi_pct / 100.0) / denom) - 1.0) * 100.0


def _res(trap_id: str, status: str, triggered: bool, severity: str, confidence: str, evidence: str, falsifier: str, metrics: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"id": trap_id, "status": status, "triggered": triggered, "severity": severity, "confidence": confidence, "evidence": evidence, "falsifier": falsifier, "metrics": metrics or {}}


def _find_4h_shelves(candles_4h: List[Dict[str, float]], lookback: int = 42) -> Tuple[float, float]:
    window = candles_4h[-(lookback + 1):-1] if len(candles_4h) > lookback + 1 else candles_4h[:-1]
    return max(c["high"] for c in window), min(c["low"] for c in window)


def compute_etf_regime(
    etf_data: Dict[str, Any],
    cfg: Dict[str, Any],
    cal_data: Optional[Dict[str, Any]] = None,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    if not etf_data.get("ok"):
        return {
            "verdict": "UNVERIFIED",
            "pending_t1": True,
            "expected_latest_trading_day": None,
            "lag_trading_days": None,
            "streak_days": 0,
            "latest_settled_date": None,
            "latest_settled_flow_usd": None,
            "note": etf_data.get("error", UNAVAILABLE),
        }
    settled = etf_data.get("settled_rows", [])
    if not settled:
        return {
            "verdict": "UNVERIFIED",
            "pending_t1": True,
            "expected_latest_trading_day": None,
            "lag_trading_days": None,
            "streak_days": 0,
            "latest_settled_date": None,
            "latest_settled_flow_usd": None,
            "note": UNAVAILABLE,
        }
    red_streak = cfg.get("red_streak_days", 3)
    heavy_outflow = cfg.get("heavy_outflow_usd", -250_000_000)
    outflow_streak = inflow_streak = 0
    for r in reversed(settled):
        flow = float(r["total_net_inflow"])
        if flow < 0:
            if inflow_streak > 0:
                break
            outflow_streak += 1
        elif flow > 0:
            if outflow_streak > 0:
                break
            inflow_streak += 1
        else:
            break
    latest = settled[-1]
    latest_flow = float(latest["total_net_inflow"])
    latest_settled_str = latest.get("date")
    blank_newest = bool(etf_data.get("pending_t1", False))

    expected_d: Optional[date] = None
    lag_days: Optional[int] = None
    if cal_data is not None and now_utc is not None:
        expected_d = expected_latest_nyse_trading_day(
            now_utc,
            cal_data,
            cutoff_hour_et=int(cfg.get("settlement_cutoff_hour_et", 20)),
            cutoff_min_et=int(cfg.get("settlement_cutoff_minute_et", 0)),
            early_cutoff_hour_et=int(cfg.get("early_close_cutoff_hour_et", 17)),
            early_cutoff_min_et=int(cfg.get("early_close_cutoff_minute_et", 0)),
        )
        if expected_d is not None and latest_settled_str:
            try:
                latest_d = date.fromisoformat(str(latest_settled_str))
                lag_days = count_nyse_trading_days_between(latest_d, expected_d, cal_data)
            except Exception:
                lag_days = None

    is_lagged = bool(lag_days is not None and lag_days > 0)
    pending_t1 = blank_newest or is_lagged
    if is_lagged and blank_newest:
        unit = "day" if lag_days == 1 else "days"
        note = (
            f"T+1 Pending — unverified (blank newest row {etf_data.get('newest_date')}; "
            f"latest settled {latest_settled_str}; expected {expected_d.isoformat()}; lag={lag_days} trading {unit})"
        )
    elif is_lagged and expected_d is not None:
        unit = "day" if lag_days == 1 else "days"
        note = (
            f"T+1 Pending — unverified (latest settled {latest_settled_str}; "
            f"expected {expected_d.isoformat()}; lag={lag_days} trading {unit})"
        )
    elif blank_newest:
        note = "T+1 Pending — unverified on newest row"
    elif expected_d is not None:
        note = f"Settled (up to date vs NYSE {expected_d.isoformat()})"
    else:
        note = "Settled"

    verdict = "RED" if (outflow_streak >= red_streak or latest_flow <= heavy_outflow) else ("GREEN" if inflow_streak >= 2 else "AMBER")
    return {
        "verdict": verdict,
        "pending_t1": pending_t1,
        "newest_row_date": etf_data.get("newest_date"),
        "latest_settled_date": latest_settled_str,
        "latest_settled_flow_usd": round(latest_flow, 2),
        "expected_latest_trading_day": expected_d.isoformat() if expected_d else None,
        "lag_trading_days": lag_days,
        "outflow_streak_days": outflow_streak,
        "inflow_streak_days": inflow_streak,
        "note": note,
    }


def detect_trap_01(c4h: List[Dict], cfg: Dict) -> Dict:
    lb = int(cfg.get("lookback_4h_bars", 60))
    if len(c4h) < lb + 1:
        return _res("trap_01", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, f"Need >={lb + 1} closed 4H bars.")
    last = c4h[-1]
    res_high, sup_low = _find_4h_shelves(c4h, lb)
    dist_up = ((res_high - last["close"]) / last["close"]) * 100.0
    dist_dn = ((last["close"] - sup_low) / last["close"]) * 100.0
    green_surge = last["close"] > last["open"] and ((last["close"] - last["open"]) / last["open"]) * 100.0 >= 1.2
    ratio = (dist_up / dist_dn) if dist_dn > 0 else 99.0
    triggered = bool(green_surge and 0.0 <= dist_up <= cfg.get("wall_proximity_pct", 1.8) and ratio < (1.0 / cfg.get("min_room_to_risk_ratio", 1.5)))
    bar_desc = "green surge" if green_surge else "bar"
    ev = f"Closed 4H {bar_desc} ({last['close']:.2f}) sits {dist_up:.2f}% below {lb}-bar 4H ceiling {res_high:.2f} vs. {dist_dn:.2f}% downside to {lb}-bar floor {sup_low:.2f} (room/risk={ratio:.2f})."
    return _res(
        "trap_01", "TRIGGERED" if triggered else "CLEAR", triggered, "WARN" if triggered else "NONE", "heuristic", ev,
        f"Completed 4H body close above {lb}-bar ceiling ({res_high:.2f}) plus defended retest.",
        {
            "close": last["close"],
            "res_4h": res_high,
            "res_4h_lookback_bars": lb,
            "sup_4h": sup_low,
            "sup_4h_lookback_bars": lb,
            "dist_up_pct": round(dist_up, 2),
            "dist_dn_pct": round(dist_dn, 2),
            "room_to_risk": round(ratio, 2),
        },
    )


def detect_trap_02(c4h: List[Dict], cfg: Dict) -> Dict:
    lb = int(cfg.get("lookback_range_bars", 42))
    if len(c4h) < lb + 1:
        return _res("trap_02", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, f"Need >={lb + 1} closed 4H bars.")
    last = c4h[-1]
    res_high, sup_low = _find_4h_shelves(c4h, lb)
    rng = last["high"] - last["low"]
    if rng <= 0:
        return _res("trap_02", "CLEAR", False, "NONE", "heuristic", "Zero-range bar.", "N/A", {"shelf_lookback_bars": lb})
    upper_wick = last["high"] - max(last["open"], last["close"])
    lower_wick = min(last["open"], last["close"]) - last["low"]
    wick_min = cfg.get("rejection_wick_ratio_min", 0.45)
    poked_up_rejected = last["high"] > res_high and last["close"] < res_high and (upper_wick / rng) >= wick_min
    poked_dn_rejected = last["low"] < sup_low and last["close"] > sup_low and (lower_wick / rng) >= wick_min
    triggered = poked_up_rejected or poked_dn_rejected
    if poked_up_rejected:
        ev = f"4H bar poked above {lb}-bar ceiling {res_high:.2f} (high {last['high']:.2f}) then closed back below at {last['close']:.2f} (upper wick {upper_wick/rng*100:.0f}%)."
    elif poked_dn_rejected:
        ev = f"4H bar swept below {lb}-bar floor {sup_low:.2f} (low {last['low']:.2f}) then closed back above at {last['close']:.2f} (lower wick {lower_wick/rng*100:.0f}%)."
    else:
        ev = f"Latest completed 4H bar ({last['close']:.2f}) did not reject a key {lb}-bar shelf."
    return _res("trap_02", "TRIGGERED" if triggered else "CLEAR", triggered, "INFO" if triggered else "NONE", "heuristic", ev,
                "Subsequent 4H body close holding cleanly beyond the level (wick <= 35%).",
                {"upper_wick_ratio": round(upper_wick / rng, 3), "lower_wick_ratio": round(lower_wick / rng, 3), "shelf_lookback_bars": lb})


def detect_trap_03(c4h: List[Dict], cfg: Dict) -> Dict:
    lb, max_bars = int(cfg.get("lookback_range_bars", 42)), int(cfg.get("reentry_bars_max", 3))
    offset_bars = max_bars + 1
    if len(c4h) < lb + max_bars + 2:
        return _res("trap_03", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, f"Need >={lb + max_bars + 2} closed 4H bars.")
    ref_slice = c4h[-(lb + offset_bars):-offset_bars]
    ceiling = max(c["high"] for c in ref_slice)
    recent = c4h[-offset_bars:-1]
    last = c4h[-1]
    triggered = bool(any(c["close"] > ceiling for c in recent) and last["close"] < ceiling)
    ev = (
        f"Bull trap / SFP: prior 4H close broke above {lb}-bar ceiling (excl. last {offset_bars} bars) {ceiling:.2f}, then latest 4H closed back inside at {last['close']:.2f}."
        if triggered else
        f"No failed 4H breakout re-entry around {lb}-bar ceiling (excl. last {offset_bars} bars) {ceiling:.2f}."
    )
    return _res("trap_03", "TRIGGERED" if triggered else "CLEAR", triggered, "HIGH" if triggered else "NONE", "heuristic", ev,
                f"Completed 4H close firmly back above {lb}-bar ceiling ({ceiling:.2f}) followed by defended polarity retest.",
                {"ceiling": ceiling, "ceiling_lookback_bars": lb, "range_offset_bars": offset_bars, "last_close": last["close"]})


def detect_trap_04(c4h: List[Dict], cfg: Dict) -> Dict:
    lb, max_bars = int(cfg.get("lookback_range_bars", 42)), int(cfg.get("reclaim_bars_max", 3))
    offset_bars = max_bars + 1
    if len(c4h) < lb + max_bars + 2:
        return _res("trap_04", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, f"Need >={lb + max_bars + 2} closed 4H bars.")
    ref_slice = c4h[-(lb + offset_bars):-offset_bars]
    floor = min(c["low"] for c in ref_slice)
    avg_vol = statistics.mean(c["volume"] for c in ref_slice) or 1.0
    recent = c4h[-offset_bars:]
    last = c4h[-1]
    flushed_below = any(c["low"] < floor for c in recent)
    vol_spike = any(c["volume"] >= avg_vol * cfg.get("volume_spike_mult", 1.6) for c in recent)
    reclaimed = last["close"] > floor and (last["low"] < floor or any(c["close"] < floor for c in recent[:-1]))
    triggered = bool(flushed_below and reclaimed)
    sev = "WARN" if (triggered and vol_spike) else ("INFO" if triggered else "NONE")
    ev = (
        f"Bear-trap spring detected: sweep below {lb}-bar floor (excl. last {offset_bars} bars) {floor:.2f} reclaimed on 4H close {last['close']:.2f} (vol_spike={vol_spike})."
        if triggered else
        f"No active sweep-and-reclaim spring around {lb}-bar floor (excl. last {offset_bars} bars) {floor:.2f}."
    )
    return _res("trap_04", "TRIGGERED" if triggered else "CLEAR", triggered, sev, "heuristic", ev,
                f"Clean 4H body close below {lb}-bar floor ({floor:.2f}) + failed underside retest.",
                {"floor": floor, "floor_lookback_bars": lb, "range_offset_bars": offset_bars, "last_close": last["close"], "vol_spike": vol_spike})


def detect_trap_07_crowd_pocket(c4h: List[Dict], cfg: Dict) -> Dict:
    lb = cfg.get("lookback_4h_bars", 18)
    if len(c4h) < lb + 1:
        return _res("trap_07", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, f"Need >={lb + 1} closed 4H bars.")
    last = c4h[-1]
    lows = sorted(c["low"] for c in c4h[-(lb + 1):-1] if c["low"] <= last["close"])
    tol = cfg.get("equal_low_tolerance_pct", 0.20) / 100.0
    equal_low_cluster = next(((lows[i], lows[i + 1]) for i in range(len(lows) - 1) if lows[i] > 0 and (lows[i + 1] - lows[i]) / lows[i] <= tol), None)
    step = cfg.get("round_number_step_usd", 1000)
    nearest_round = round(last["close"] / step) * step
    dist_round_pct = abs(last["close"] - nearest_round) / last["close"] * 100.0
    near_round = last["close"] >= nearest_round and dist_round_pct <= cfg.get("round_proximity_pct", 0.35)
    cluster_prox_pct = cfg.get("cluster_proximity_pct", 1.0)
    triggered = bool(equal_low_cluster is not None and (near_round or abs(last["close"] - equal_low_cluster[0]) / last["close"] * 100.0 <= cluster_prox_pct))
    parts = []
    if equal_low_cluster:
        parts.append(f"equal lows cluster near {equal_low_cluster[0]:.0f}-{equal_low_cluster[1]:.0f}")
    if near_round:
        parts.append(f"sitting {dist_round_pct:.2f}% above round ${nearest_round:,.0f}")
    ev = ("Crowd stop-pocket awareness (no stop-loss prescribed): " + "; ".join(parts)) if parts else "No obvious equal-low or round-number crowd pocket immediately underneath price."
    return _res("trap_07", "TRIGGERED" if triggered else "CLEAR", triggered, "INFO" if triggered else "NONE", "heuristic", ev,
                "Sweep clears below cluster and reclaims, or price moves well away from the shelf.",
                {"equal_low_cluster": equal_low_cluster, "nearest_round": nearest_round, "dist_round_pct": round(dist_round_pct, 2)})


def detect_trap_09(c4h: List[Dict], oi_rows: List[Dict], cfg: Dict) -> Dict:
    lb = cfg.get("lookback_4h_bars", 6)
    if len(c4h) < lb + 1 or len(oi_rows) < lb + 1:
        return _res("trap_09", "UNVERIFIED", False, "NONE", "mechanic", f"{UNAVAILABLE} (need >= {lb+1} 4H price & OKX OI bars)", "Verify native BTC-unit OI contracts significantly on drop.")
    spot_old, spot_new = c4h[-(lb + 1)]["close"], c4h[-1]["close"]
    oi_old, oi_new = oi_rows[-(lb + 1)], oi_rows[-1]
    spot_pct = (spot_new - spot_old) / spot_old * 100.0
    usd_oi_pct = (oi_new["oi_usd"] - oi_old["oi_usd"]) / oi_old["oi_usd"] * 100.0
    native_coin_oi_pct = (oi_new["oi_coin"] - oi_old["oi_coin"]) / oi_old["oi_coin"] * 100.0
    implied_coin_oi_pct = exact_coin_oi_change(usd_oi_pct, spot_pct)
    triggered = spot_pct <= cfg.get("spot_drop_pct", -3.0) and usd_oi_pct <= cfg.get("usd_oi_drop_pct", -1.5) and native_coin_oi_pct >= cfg.get("coin_oi_flat_or_rising_pct", -1.0)
    ev = f"24H spot {spot_pct:+.2f}%, OKX USD OI {usd_oi_pct:+.2f}%, native BTC-unit OI {native_coin_oi_pct:+.2f}% (ratio cross-check {implied_coin_oi_pct:+.2f}%). " + ("FAKE DELEVERAGING: USD OI fell via price effect while coin-unit leverage stayed flat/rose." if triggered else "No fake-deleveraging divergence flagged.")
    return _res("trap_09", "TRIGGERED" if triggered else "CLEAR", triggered, "HIGH" if triggered else "NONE", "mechanic", ev,
                f"Native coin-unit OI drops <= {cfg.get('genuine_flush_coin_oi_pct', -8.0):.1f}% on genuine flush.",
                {"spot_pct": round(spot_pct, 2), "usd_oi_pct": round(usd_oi_pct, 2), "native_coin_oi_pct": round(native_coin_oi_pct, 2), "implied_coin_oi_pct": round(implied_coin_oi_pct, 2), "oi_coin_now": round(oi_new["oi_coin"], 1)})


def detect_trap_10(funding_rows: List[Dict], oi_rows: List[Dict], cfg: Dict) -> Dict:
    n_pers = cfg.get("persistence_settlements", 2)
    if len(funding_rows) < n_pers:
        return _res("trap_10", "UNVERIFIED", False, "NONE", "mechanic", UNAVAILABLE, "Need >=2 consecutive 8H settlements.")
    recent = funding_rows[-n_pers:]
    rates = [r["funding_rate"] for r in recent]
    latest = rates[-1]
    upper, lower = cfg.get("upper_tail_8h", 0.0003), cfg.get("lower_tail_8h", -0.00015)
    oi_trend = "UNVERIFIED"
    if len(oi_rows) >= 5:
        oi_chg = (oi_rows[-1]["oi_coin"] - oi_rows[-5]["oi_coin"]) / oi_rows[-5]["oi_coin"] * 100.0
        oi_trend = f"RISING ({oi_chg:+.2f}%)" if oi_chg > 1.0 else (f"FALLING ({oi_chg:+.2f}%)" if oi_chg < -1.0 else f"FLAT ({oi_chg:+.2f}%)")
    upper_crowd, lower_crowd = all(r >= upper for r in rates), all(r <= lower for r in rates)
    in_deadband = cfg.get("neutral_low_8h", 3e-05) <= latest <= cfg.get("neutral_high_8h", 0.00015)
    triggered = upper_crowd or lower_crowd
    if upper_crowd:
        ev, sev = f"TRUE UPPER TAIL: last {n_pers} settlements >= {upper*100:.3f}%/8h ({latest*100:+.4f}%), BTC-unit OI {oi_trend}.", ("WARN" if "RISING" in oi_trend else "INFO")
    elif lower_crowd:
        ev, sev = f"TRUE LOWER TAIL: last {n_pers} settlements <= {lower*100:.3f}%/8h ({latest*100:+.4f}%), BTC-unit OI {oi_trend}.", ("WARN" if "RISING" in oi_trend else "INFO")
    elif in_deadband:
        ev, sev = f"Latest funding {latest*100:+.4f}%/8h sits in typical clamp deadband (neutral — ignore 'overheated' noise). OKX venue only.", "NONE"
    else:
        ev, sev = f"Latest funding {latest*100:+.4f}%/8h outside deadband but below persistent tail extremes ({n_pers} settlements).", "NONE"
    return _res("trap_10", "TRIGGERED" if triggered else "CLEAR", triggered, sev, "mechanic", ev,
                "Funding returns inside deadband OR coin-unit OI contracts (positions leaving).",
                {"latest_funding_8h_pct": round(latest * 100, 4), "annualized_approx_pct": round(latest * 3 * 365 * 100, 2), "oi_coin_trend": oi_trend, "in_deadband": in_deadband})


def detect_trap_11(c4h: List[Dict], oi_rows: List[Dict], etf_regime: Dict, cfg: Dict) -> Dict:
    lb = cfg.get("lookback_4h_bars", 3)
    if len(c4h) < lb + 1 or len(oi_rows) < lb + 1:
        return _res("trap_11", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, "Need >=4 closed 4H bars & OKX OI rows.")
    spot_pct = (c4h[-1]["close"] - c4h[-(lb + 1)]["close"]) / c4h[-(lb + 1)]["close"] * 100.0
    coin_oi_pct = (oi_rows[-1]["oi_coin"] - oi_rows[-(lb + 1)]["oi_coin"]) / oi_rows[-(lb + 1)]["oi_coin"] * 100.0
    triggered = spot_pct >= cfg.get("rally_pct_min", 2.5) and coin_oi_pct <= cfg.get("coin_oi_drop_pct_max", -1.5)
    etf_v = etf_regime.get("verdict", "UNVERIFIED")
    sev = "HIGH" if (triggered and etf_v == "RED") else ("WARN" if triggered else "NONE")
    ev = f"HOLLOW RALLY: 12H spot {spot_pct:+.2f}% while OKX BTC-unit OI {coin_oi_pct:+.2f}% (short covering; ETF regime={etf_v})." if triggered else f"12H spot {spot_pct:+.2f}%, OKX BTC-unit OI {coin_oi_pct:+.2f}% (no short-covering hollow bounce flagged)."
    return _res("trap_11", "TRIGGERED" if triggered else "CLEAR", triggered, sev, "heuristic", ev,
                "Pullback prints completed 4H higher low while settled US ETF flows stabilize/turn positive.",
                {"spot_12h_pct": round(spot_pct, 2), "coin_oi_12h_pct": round(coin_oi_pct, 2), "etf_regime": etf_v})


def detect_trap_12(etf_regime: Dict) -> Dict:
    v, pending = etf_regime.get("verdict", "UNVERIFIED"), bool(etf_regime.get("pending_t1", True))
    if v == "UNVERIFIED":
        return _res("trap_12", "UNVERIFIED", False, "INFO", "mechanic", f"{etf_regime.get('note', UNAVAILABLE)} — never assume $0 flow.", "Supply free SOSO_API_KEY and verify settled T+1 rows.", etf_regime)
    triggered = (v == "RED")
    sev = "VETO" if triggered else ("INFO" if pending else "NONE")
    lag_days = etf_regime.get("lag_trading_days")
    exp_day = etf_regime.get("expected_latest_trading_day")
    if lag_days and lag_days > 0 and exp_day:
        unit = "day" if lag_days == 1 else "days"
        t1_msg = f"T+1 Pending — unverified: expected NYSE session {exp_day} not yet settled (lag={lag_days} trading {unit}; never assume $0 flow)."
    elif pending:
        t1_msg = f"Newest row {etf_regime.get('newest_row_date')} is T+1 Pending — unverified (never assume $0 flow)."
    elif exp_day:
        t1_msg = f"Up to date vs expected NYSE session {exp_day}; no unsettled T+1 lag detected."
    else:
        t1_msg = "No unsettled T+1 blank detected."
    ev = (
        f"Settled US Spot BTC ETF regime={v} (latest settled {etf_regime.get('latest_settled_date')}: ${etf_regime.get('latest_settled_flow_usd', 0):,.0f}; outflow_streak={etf_regime.get('outflow_streak_days', 0)}d). "
        + ("Motive-agnostic rule: real spot outflows require real spot buyers. " if triggered else "")
        + t1_msg
    )
    return _res("trap_12", "TRIGGERED" if triggered else "CLEAR", triggered, sev, "mechanic", ev, "2-3 consecutive settled T+1 sessions slow, flatten, or flip positive.", etf_regime)


def detect_trap_13(now_utc: datetime, c4h: List[Dict], cal_data: Dict, cfg: Dict) -> Dict:
    weekend, hol = is_weekend_thin_window(now_utc), check_holiday_status(now_utc, cal_data)
    thin_cal = weekend or hol.get("is_holiday", False) or hol.get("after_early_close", False)
    move_pct, vol_ratio = 0.0, None
    if len(c4h) >= 25:
        last = c4h[-1]
        move_pct = abs(last["close"] - last["open"]) / last["open"] * 100.0
        vol_ratio = last["volume"] / (statistics.median(c["volume"] for c in c4h[-25:-1]) or 1.0)
    big_thin_move = thin_cal and move_pct >= cfg.get("move_pct_min", 1.8) and (vol_ratio is None or vol_ratio <= cfg.get("volume_ratio_thin_max", 0.75))
    sev = "WARN" if big_thin_move else ("INFO" if thin_cal else "NONE")
    reason = "weekend offline window" if weekend else (hol.get("label") or hol.get("status"))
    ev = (f"THIN LIQUIDITY WINDOW ({reason}); latest 4H move {move_pct:.2f}%" + (f", vol/24bar-med={vol_ratio:.2f}x." if vol_ratio is not None else ".")) if thin_cal else f"Active weekday session ({hol.get('status')}); latest 4H move {move_pct:.2f}%."
    return _res("trap_13", "TRIGGERED" if big_thin_move else "CLEAR", big_thin_move, sev, "mechanic", ev,
                "Move survives Monday London (08:00 UTC) + NY open (09:30 ET) on expanding volume.",
                {"weekend": weekend, "holiday": hol, "move_pct": round(move_pct, 2), "vol_ratio": round(vol_ratio, 2) if vol_ratio is not None else None})


def detect_trap_14(now_utc: datetime, cal_data: Dict, cfg: Dict) -> Dict:
    active, upcoming = active_macro_events(now_utc, cal_data, cfg.get("blackout_before_min", 30), cfg.get("blackout_after_min", 60))
    if active:
        return _res("trap_14", "TRIGGERED", True, "VETO", "mechanic", "MACRO EVENT BLACKOUT ACTIVE: " + "; ".join(f"{e['label']} ({e['timestamp_dual']})" for e in active),
                    "First completed 4H candle close AFTER blackout window finishes.", {"active_blackouts": active, "upcoming_24h": upcoming[:3]})
    if upcoming:
        return _res("trap_14", "CLEAR", False, "INFO", "mechanic", "No active blackout. Upcoming <=24h: " + "; ".join(f"{e['label']} ({e['timestamp_dual']})" for e in upcoming[:2]),
                    "First completed 4H candle close AFTER blackout window finishes.", {"active_blackouts": [], "upcoming_24h": upcoming[:3]})
    return _res("trap_14", "CLEAR", False, "NONE", "mechanic", "No scheduled FOMC/CPI/PCE/NFP/Deribit-expiry blackout active right now.",
                "First completed 4H candle close AFTER blackout window finishes.", {"active_blackouts": [], "upcoming_24h": []})


def _build_trap_15_sub_conditions(
    etf_regime: Dict[str, Any],
    reclaim_level: Optional[float],
    reclaim_lookback_bars: Optional[int],
    c4h_close: Optional[float],
) -> List[Dict[str, Any]]:
    outflow_streak = etf_regime.get("outflow_streak_days")
    etf_v = etf_regime.get("verdict", "UNVERIFIED")
    subs: List[Dict[str, Any]] = [
        {
            "check": "etf_outflows_halted",
            "required": "outflow_streak_days == 0",
            "current": outflow_streak if outflow_streak is not None else "UNVERIFIED",
            "already_met": bool(outflow_streak == 0) if outflow_streak is not None else False,
        },
        {
            "check": "etf_regime_upgrade",
            "required": "GREEN",
            "current": etf_v,
            "already_met": etf_v == "GREEN",
        },
    ]
    if reclaim_level is not None and reclaim_lookback_bars is not None:
        subs.append({
            "check": "closed_4h_reclaim",
            "required": "close > level",
            "level": round(float(reclaim_level), 2),
            "lookback_bars": int(reclaim_lookback_bars),
            "already_met": bool(c4h_close is not None and float(c4h_close) > float(reclaim_level)),
        })
    return subs


def _trap_15_falsifier_text(subs: List[Dict[str, Any]]) -> str:
    unmet: List[str] = []
    for sc in subs:
        if sc.get("already_met"):
            continue
        if sc["check"] == "etf_outflows_halted":
            unmet.append(f"settled ETF outflows halt (currently outflow_streak={sc['current']}d)")
        elif sc["check"] == "etf_regime_upgrade":
            unmet.append(f"settled ETF regime upgrades to GREEN (currently {sc['current']})")
        elif sc["check"] == "closed_4h_reclaim":
            unmet.append(f"completed 4H close > {sc['level']:,.2f} ({sc['lookback_bars']}-bar ceiling)")
    if not unmet:
        return "All listed macro recovery sub-conditions are currently met; monitor for next closed 4H/1D bar."
    return " AND ".join(unmet) + "."


def detect_trap_15(
    c1d: List[Dict],
    etf_regime: Dict,
    cfg: Dict,
    reclaim_level: Optional[float] = None,
    reclaim_lookback_bars: Optional[int] = None,
    c4h_close: Optional[float] = None,
) -> Dict:
    if len(c1d) < 90:
        return _res("trap_15", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, "Need >=90 closed UTC daily bars.")
    closes = [c["close"] for c in c1d]
    high_90d, cur = max(c["high"] for c in c1d[-90:]), closes[-1]
    dd_pct = (cur - high_90d) / high_90d * 100.0
    ma_len = cfg.get("ma_lookback_1d", 200)
    sma200 = sum(closes[-ma_len:]) / ma_len if len(closes) >= ma_len else None
    etf_v = etf_regime.get("verdict", "UNVERIFIED")
    triggered = (dd_pct <= cfg.get("drawdown_from_90d_high_pct", -12.0)) and ((sma200 is not None and cur < sma200) or etf_v == "RED")
    sev = "HIGH" if (triggered and etf_v == "RED") else ("WARN" if triggered else "NONE")
    subs = _build_trap_15_sub_conditions(etf_regime, reclaim_level, reclaim_lookback_bars, c4h_close)
    falsifier = _trap_15_falsifier_text(subs)
    ev = f"Spot {cur:,.0f} is {dd_pct:.2f}% off 90D high {high_90d:,.0f}; 200-DMA={'UNAVAILABLE (<200 bars)' if sma200 is None else f'{sma200:,.0f}'}; ETF regime={etf_v}." + (" Avoid anchoring to old peaks as 'cheap' while trend/flows remain weak." if triggered else "")
    metrics: Dict[str, Any] = {
        "spot": cur,
        "high_90d": high_90d,
        "drawdown_90d_pct": round(dd_pct, 2),
        "sma200": round(sma200, 2) if sma200 else None,
        "etf_regime": etf_v,
        "outflow_streak_days": etf_regime.get("outflow_streak_days"),
    }
    if reclaim_level is not None and reclaim_lookback_bars is not None:
        metrics["reclaim_level"] = round(float(reclaim_level), 2)
        metrics["reclaim_lookback_bars"] = int(reclaim_lookback_bars)
    return _res("trap_15", "TRIGGERED" if triggered else "CLEAR", triggered, sev, "heuristic", ev, falsifier, metrics)


def detect_trap_16(c4h: List[Dict], cfg: Dict) -> Dict:
    lb = int(cfg.get("lookback_range_bars", 42))
    if len(c4h) < max(61, lb + 1):
        return _res("trap_16", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, f"Need >={max(61, lb + 1)} closed 4H bars.")
    closes = [c["close"] for c in c4h]
    ef, es, rsi, macd_h = _ema(closes, cfg.get("ema_fast", 9)), _ema(closes, cfg.get("ema_slow", 21)), _rsi(closes, cfg.get("rsi_period", 14)), _macd_histogram(closes)
    if not ef or not es or rsi is None or macd_h is None:
        return _res("trap_16", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, "Insufficient history for indicators.")
    ema9, ema21 = float(ef[-1]), float(es[-1])
    res_high, sup_low = _find_4h_shelves(c4h, lb)
    spent_pct = ((closes[-1] - sup_low) / (res_high - sup_low) * 100.0) if (res_high - sup_low) > 0 else 50.0
    all_green = (ema9 > ema21) and (rsi >= cfg.get("rsi_confirm_level", 55.0)) and (macd_h > 0)
    triggered = bool(all_green and spent_pct >= cfg.get("swing_spent_pct_min", 70.0))
    ev = _format_trap_16_evidence(ema9, ema21, rsi, macd_h, spent_pct, sup_low, res_high, lb, triggered)
    return _res(
        "trap_16", "TRIGGERED" if triggered else "CLEAR", triggered, "WARN" if triggered else "NONE", "heuristic", ev,
        f"Pullback below {cfg.get('swing_spent_pct_min', 70.0):.1f}% of {lb}-bar range or clean close above {res_high:,.2f} resetting room.",
        {
            "ema9": round(ema9, 2),
            "ema21": round(ema21, 2),
            "ema_operator": _ema_operator(ema9, ema21),
            "spent_range_pct": round(spent_pct, 1),
            "range_lookback_bars": lb,
            "range_high": res_high,
            "range_low": sup_low,
            "rsi14": round(rsi, 1),
            "macd_hist": round(macd_h, 2),
            "all_green": all_green,
        },
    )


def detect_b1_regime(c4h: List[Dict], cfg: Dict) -> Dict:
    period, base_n = cfg.get("atr_period", 14), cfg.get("baseline_bars", 60)
    atrs = _atr_series(c4h, period)
    if len(atrs) < base_n + 1:
        return _res("b1_regime", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, "Need >=75 closed 4H bars.")
    cur_atr, med_atr = atrs[-1], statistics.median(atrs[-(base_n + 1):-1]) or 1e-9
    ratio = cur_atr / med_atr
    triggered = ratio >= cfg.get("atr_expansion_mult", 1.8)
    ev = f"4H ATR({period})={cur_atr:,.1f} vs {base_n}-bar median {med_atr:,.1f} ({ratio:.2f}x). " + ("VOLATILITY REGIME SHIFT: static trendlines & linear extrapolations break down — require If-Then invalidation." if triggered else "Volatility within historical baseline.")
    return _res("b1_regime", "TRIGGERED" if triggered else "CLEAR", triggered, "WARN" if triggered else "NONE", "heuristic", ev,
                "ATR compresses back below 1.4x baseline inside defined range.",
                {"atr": round(cur_atr, 1), "median_atr": round(med_atr, 1), "atr_ratio": round(ratio, 2)})


def detect_x1_euphoria(c1d: List[Dict], funding_rows: List[Dict], cfg: Dict) -> Dict:
    if len(c1d) < 200 or not funding_rows:
        return _res("x1_euphoria_exit", "UNVERIFIED", False, "NONE", "heuristic", UNAVAILABLE, "Need >=200 1D bars and funding history.")
    cur = c1d[-1]["close"]
    sma200 = sum(c["close"] for c in c1d[-200:]) / 200.0
    ext_pct = (cur - sma200) / sma200 * 100.0
    fr = funding_rows[-1]["funding_rate"]
    triggered = ext_pct >= cfg.get("pct_above_200dma_min", 35.0) and fr >= cfg.get("funding_upper_tail_8h", 0.0003)
    ev = f"Bonus exit-risk check: spot {ext_pct:+.1f}% vs 200-DMA ({sma200:,.0f}), latest 8H funding {fr*100:+.4f}%." + (" EUPHORIA / ROUND-TRIP RISK: stretched trend + elevated leverage carry." if triggered else "")
    return _res("x1_euphoria_exit", "TRIGGERED" if triggered else "CLEAR", triggered, "WARN" if triggered else "NONE", "heuristic", ev,
                "Funding cools back into deadband or 4H/1D consolidates healthily.",
                {"ext_above_200dma_pct": round(ext_pct, 2), "latest_funding_8h_pct": round(fr * 100, 4)})


def build_upgrade_conditions(
    results: List[Dict[str, Any]],
    etf_regime: Dict[str, Any],
    cfg_map: Dict[str, Dict[str, Any]],
    c4h_close: Optional[float] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Build deterministic upgrade/clear conditions strictly from live metrics & rule thresholds."""
    by_id = {r["id"]: r for r in results}
    tactical: List[Dict[str, Any]] = []
    macro: List[Dict[str, Any]] = []

    t03_m = by_id.get("trap_03", {}).get("metrics", {})
    t16_m = by_id.get("trap_16", {}).get("metrics", {})
    reclaim_level = t03_m.get("ceiling") if t03_m.get("ceiling") is not None else t16_m.get("range_high")
    reclaim_lb = t03_m.get("ceiling_lookback_bars") if t03_m.get("ceiling") is not None else t16_m.get("range_lookback_bars")

    for r in results:
        if not r.get("triggered"):
            continue
        tid = r["id"]
        m = r.get("metrics", {})
        cfg = cfg_map.get(tid, {})

        if tid == "trap_07":
            cluster = m.get("equal_low_cluster")
            c_close = c4h_close
            dist_cluster_pct = (
                round(abs(c_close - cluster[0]) / c_close * 100.0, 2)
                if (cluster and c_close)
                else None
            )
            tactical.append({
                "flag_id": "trap_07",
                "direction": "CLEAR",
                "metric": "dist_round_pct",
                "target_condition": "(close < nearest_round OR dist_round_pct > round_proximity_pct) AND dist_to_cluster_pct > cluster_proximity_pct",
                "threshold_pct": cfg.get("round_proximity_pct", 0.35),
                "cluster_proximity_pct": cfg.get("cluster_proximity_pct", 1.0),
                "numeric_reference": {
                    "equal_low_cluster": list(cluster) if cluster else None,
                    "nearest_round": m.get("nearest_round"),
                    "dist_round_pct": m.get("dist_round_pct"),
                    "dist_to_cluster_pct": dist_cluster_pct,
                },
                "already_met": False,
            })
        elif tid == "trap_15":
            macro.append({
                "flag_id": "trap_15",
                "direction": "CLEAR",
                "sub_conditions": _build_trap_15_sub_conditions(etf_regime, reclaim_level, reclaim_lb, c4h_close),
            })
        elif tid == "x1_euphoria_exit":
            macro.append({
                "flag_id": "x1_euphoria_exit",
                "direction": "CLEAR",
                "metric": "latest_funding_8h_pct",
                "target_condition": "latest_funding_8h_pct < upper_tail_pct OR ext_above_200dma_pct < threshold",
                "threshold_funding_8h_pct": round(cfg.get("funding_upper_tail_8h", 0.0003) * 100.0, 4),
                "threshold_ext_200dma_pct": cfg.get("pct_above_200dma_min", 35.0),
                "current": {
                    "ext_above_200dma_pct": m.get("ext_above_200dma_pct"),
                    "latest_funding_8h_pct": m.get("latest_funding_8h_pct"),
                },
                "already_met": False,
            })
        elif tid == "trap_01":
            tactical.append({
                "flag_id": "trap_01",
                "direction": "CLEAR",
                "metric": "close",
                "target_condition": "closed_4h_close > res_4h",
                "level": m.get("res_4h"),
                "lookback_bars": m.get("res_4h_lookback_bars"),
                "current": m.get("close"),
                "already_met": False,
            })
        elif tid == "trap_03":
            tactical.append({
                "flag_id": "trap_03",
                "direction": "CLEAR",
                "metric": "last_close",
                "target_condition": "closed_4h_close > ceiling",
                "level": m.get("ceiling"),
                "lookback_bars": m.get("ceiling_lookback_bars"),
                "current": m.get("last_close"),
                "already_met": False,
            })
        elif tid == "trap_04":
            tactical.append({
                "flag_id": "trap_04",
                "direction": "CLEAR",
                "metric": "last_close",
                "target_condition": "closed_4h_close < floor",
                "level": m.get("floor"),
                "lookback_bars": m.get("floor_lookback_bars"),
                "current": m.get("last_close"),
                "already_met": False,
            })
        elif tid == "trap_09":
            tactical.append({
                "flag_id": "trap_09",
                "direction": "CLEAR",
                "metric": "native_coin_oi_pct",
                "target_condition": "native_coin_oi_pct <= threshold",
                "threshold": cfg.get("genuine_flush_coin_oi_pct", -8.0),
                "current": m.get("native_coin_oi_pct"),
                "already_met": False,
            })
        elif tid == "trap_10":
            tactical.append({
                "flag_id": "trap_10",
                "direction": "CLEAR",
                "metric": "latest_funding_8h_pct",
                "target_condition": "neutral_low_pct <= latest_funding_8h_pct <= neutral_high_pct",
                "neutral_low_pct": round(cfg.get("neutral_low_8h", 3e-05) * 100.0, 4),
                "neutral_high_pct": round(cfg.get("neutral_high_8h", 0.00015) * 100.0, 4),
                "current": m.get("latest_funding_8h_pct"),
                "already_met": False,
            })
        elif tid == "trap_12":
            tactical.append({
                "flag_id": "trap_12",
                "direction": "CLEAR",
                "metric": "outflow_streak_days",
                "target_condition": "etf_regime in (AMBER, GREEN)",
                "required": "AMBER_OR_GREEN",
                "current": etf_regime.get("verdict"),
                "outflow_streak_days": etf_regime.get("outflow_streak_days"),
                "already_met": etf_regime.get("verdict") in ("AMBER", "GREEN"),
            })
        elif tid == "trap_16":
            tactical.append({
                "flag_id": "trap_16",
                "direction": "CLEAR",
                "metric": "spent_range_pct",
                "target_condition": "spent_range_pct < threshold OR closed_4h_close > range_high",
                "threshold_pct": cfg.get("swing_spent_pct_min", 70.0),
                "range_high": m.get("range_high"),
                "lookback_bars": m.get("range_lookback_bars"),
                "current": m.get("spent_range_pct"),
                "already_met": False,
            })
        elif tid == "b1_regime":
            tactical.append({
                "flag_id": "b1_regime",
                "direction": "CLEAR",
                "metric": "atr_ratio",
                "target_condition": "atr_ratio < threshold",
                "threshold": cfg.get("atr_expansion_mult", 1.8),
                "current": m.get("atr_ratio"),
                "already_met": False,
            })
        else:
            tactical.append({
                "flag_id": tid,
                "direction": "CLEAR",
                "metric": "status",
                "target_condition": r.get("falsifier", ""),
                "current": r.get("status"),
                "already_met": False,
            })

    return {"tactical_4h": tactical, "macro_regime": macro}


def compute_split_verdict(results: List[Dict[str, Any]], etf_regime: Dict[str, Any]) -> Dict[str, str]:
    """Compute distinct fast 4H tactical verdict and slow macro regime posture."""
    tactical_sevs = {
        r["severity"]
        for r in results
        if r.get("triggered") and r["id"] in TACTICAL_4H_IDS and r.get("severity") in ("WARN", "HIGH", "VETO")
    }
    if "VETO" in tactical_sevs:
        tac = "VETO"
    elif "HIGH" in tactical_sevs:
        tac = "HIGH"
    elif "WARN" in tactical_sevs:
        tac = "CAUTION"
    else:
        tac = "CLEAR"

    by_id = {r["id"]: r for r in results}
    t15 = by_id.get("trap_15", {})
    x1 = by_id.get("x1_euphoria_exit", {})
    etf_v = etf_regime.get("verdict", "UNVERIFIED")

    if (t15.get("triggered") and t15.get("severity") == "HIGH") or etf_v == "RED":
        mac = "BEAR_VETO"
    elif t15.get("triggered"):
        mac = "BEAR_CAUTION"
    elif x1.get("triggered"):
        mac = "EUPHORIA_CAUTION"
    else:
        mac = "NEUTRAL"

    return {
        "tactical_4h_verdict": tac,
        "macro_regime_posture": mac,
    }


def run_all_detectors(snapshot: Dict[str, Any], rules: Dict[str, Any], cal_data: Dict[str, Any], now_utc: Optional[datetime] = None) -> Dict[str, Any]:
    if now_utc is None:
        now_utc = datetime.fromisoformat(snapshot["collected_at_utc"].replace("Z", "+00:00")).astimezone(timezone.utc)
    cfg_map = {t["id"]: t.get("thresholds", {}) for t in rules.get("traps", [])}
    c4h, c1d = snapshot.get("candles_4h", {}).get("candles", []), snapshot.get("candles_1d", {}).get("candles", [])
    oi_rows, fr_rows = snapshot.get("okx_oi_4h", {}).get("rows", []), snapshot.get("okx_funding", {}).get("rows", [])
    c4h_close = c4h[-1]["close"] if c4h else None
    etf_regime = compute_etf_regime(snapshot.get("sosovalue_etf", {}), cfg_map.get("trap_12", {}), cal_data=cal_data, now_utc=now_utc)

    t03 = detect_trap_03(c4h, cfg_map.get("trap_03", {}))
    t16 = detect_trap_16(c4h, cfg_map.get("trap_16", {}))
    reclaim_level = t03["metrics"].get("ceiling") if t03["metrics"].get("ceiling") is not None else t16["metrics"].get("range_high")
    reclaim_lb = t03["metrics"].get("ceiling_lookback_bars") if t03["metrics"].get("ceiling") is not None else t16["metrics"].get("range_lookback_bars")

    results = [
        detect_trap_01(c4h, cfg_map.get("trap_01", {})),
        detect_trap_02(c4h, cfg_map.get("trap_02", {})),
        t03,
        detect_trap_04(c4h, cfg_map.get("trap_04", {})),
        _res("trap_05", "MANUAL_ONLY", False, "NONE", "heuristic", "DATA UNAVAILABLE — CoinGlass liquidation heatmaps require Professional API tier ($699/mo); inspect 24h/48h/3D map manually.", "Sweep cleared + closed reclaim."),
        _res("trap_06", "MANUAL_ONLY", False, "NONE", "heuristic", "DATA UNAVAILABLE — CoinGlass liquidation heatmaps require Professional API tier ($699/mo); discount 7D/30D/90D bands >=6% away.", "Fresh <6% cluster + neg funding + rising coin OI."),
        detect_trap_07_crowd_pocket(c4h, cfg_map.get("trap_07", {})),
        _res("trap_08", "MANUAL_ONLY", False, "NONE", "mechanic", "DATA UNAVAILABLE — live L2 order-book spoofing outside 4H closed-candle scope.", "Executed candle volume absorption."),
        detect_trap_09(c4h, oi_rows, cfg_map.get("trap_09", {})),
        detect_trap_10(fr_rows, oi_rows, cfg_map.get("trap_10", {})),
        detect_trap_11(c4h, oi_rows, etf_regime, cfg_map.get("trap_11", {})),
        detect_trap_12(etf_regime),
        detect_trap_13(now_utc, c4h, cal_data, cfg_map.get("trap_13", {})),
        detect_trap_14(now_utc, cal_data, cfg_map.get("trap_14", {})),
        detect_trap_15(c1d, etf_regime, cfg_map.get("trap_15", {}), reclaim_level=reclaim_level, reclaim_lookback_bars=reclaim_lb, c4h_close=c4h_close),
        t16,
        detect_b1_regime(c4h, cfg_map.get("b1_regime", {})),
        detect_x1_euphoria(c1d, fr_rows, cfg_map.get("x1_euphoria_exit", {})),
    ]
    triggered = [r for r in results if r["triggered"]]
    verdict = compute_split_verdict(results, etf_regime)
    upgrade_conditions = build_upgrade_conditions(results, etf_regime, cfg_map, c4h_close=c4h_close)
    return {
        "evaluated_at_utc": now_utc.isoformat().replace("+00:00", "Z"),
        "verdict": verdict,
        "upgrade_conditions": upgrade_conditions,
        "spot_close_4h": c4h_close,
        "etf_regime": etf_regime,
        "sources_ok": {
            "candles_4h": bool(snapshot.get("candles_4h", {}).get("ok")),
            "candles_1d": bool(snapshot.get("candles_1d", {}).get("ok")),
            "okx_oi_4h": bool(snapshot.get("okx_oi_4h", {}).get("ok")),
            "okx_funding": bool(snapshot.get("okx_funding", {}).get("ok")),
            "sosovalue_etf": bool(snapshot.get("sosovalue_etf", {}).get("ok")),
        },
        "triggered_ids": [r["id"] for r in triggered],
        "results": results,
    }


def audit_narrative_text(text: str, rules: Dict[str, Any]) -> Dict[str, Any]:
    low = text.lower()
    hits = []
    for entry in rules.get("narrative_red_flags", []):
        matched = [p for p in entry.get("patterns", []) if p in low]
        if matched:
            hits.append({"id": entry["id"], "label": entry["label"], "matched_phrases": matched})
    has_invalidation = any(k in low for k in ("invalidat", "wrong if", "if it closes", "if-then", "cancelled if", "canceled if"))
    if not has_invalidation and ("target" in low or "k" in low or "crash" in low or "pump" in low or "$" in low):
        hits.append({"id": "b1_regime", "label": "Missing Explicit Invalidation (B1 Check)", "matched_phrases": ["no invalidation condition detected"]})
    return {
        "text_preview": text[:200],
        "verdict": "NARRATIVE TRAP FLAGS FOUND" if hits else "NO OBVIOUS KEYWORD RED FLAGS (STILL VERIFY DATA)",
        "flag_count": len(hits),
        "flags": hits,
    }
