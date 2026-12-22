"""Offline deterministic unit tests for BTC Trap Detector (runs with stdlib unittest)."""
from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from scripts.detectors import (
    _ema_operator,
    _format_trap_16_evidence,
    audit_narrative_text,
    compute_etf_regime,
    detect_trap_01,
    detect_trap_03,
    detect_trap_04,
    detect_trap_07_crowd_pocket,
    detect_trap_09,
    detect_trap_10,
    detect_trap_11,
    detect_trap_12,
    detect_trap_13,
    detect_trap_14,
    detect_trap_15,
    detect_trap_16,
    exact_coin_oi_change,
    run_all_detectors,
)
from scripts.state_diff import compute_diff


def _mk_candles(closes, vol=100.0):
    return [
        {"open_time": i * 14400000, "close_time": (i + 1) * 14400000 - 1, "open": c, "high": c * 1.005, "low": c * 0.995, "close": c, "volume": vol}
        for i, c in enumerate(closes)
    ]


class TestTrapDetector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(BASE_DIR / "references" / "trap_rules.json", "r", encoding="utf-8") as f:
            cls.rules = json.load(f)
        with open(BASE_DIR / "references" / "calendar_2027.json", "r", encoding="utf-8") as f:
            cls.cal = json.load(f)

    def test_exact_coin_oi_formula_scenario_b(self):
        self.assertAlmostEqual(exact_coin_oi_change(-27.142857, -14.285714), -15.0, places=2)

    def test_trap_09_fake_deleveraging(self):
        c4h = _mk_candles([70000, 69000, 67000, 65000, 63000, 61000, 60000])
        oi = [{"ts": i, "oi_contracts": 600000 + i * 5000, "oi_coin": 600000 + i * 5000, "oi_usd": 42e9 - i * 0.7e9} for i in range(7)]
        r = detect_trap_09(c4h, oi, {"spot_drop_pct": -3.0, "usd_oi_drop_pct": -1.5, "coin_oi_flat_or_rising_pct": -1.0, "lookback_4h_bars": 6})
        self.assertTrue(r["triggered"])
        self.assertEqual(r["severity"], "HIGH")
        self.assertAlmostEqual(r["metrics"]["native_coin_oi_pct"], 5.0, places=1)

    def test_trap_10_deadband_vs_tail(self):
        dead = [{"funding_time": 1, "funding_rate": 0.0001}, {"funding_time": 2, "funding_rate": 0.0001}]
        r_dead = detect_trap_10(dead, [], {"neutral_low_8h": 3e-05, "neutral_high_8h": 0.00015, "upper_tail_8h": 0.0003, "lower_tail_8h": -0.00015, "persistence_settlements": 2})
        self.assertFalse(r_dead["triggered"])
        self.assertTrue(r_dead["metrics"]["in_deadband"])
        hot = [{"funding_time": 1, "funding_rate": 0.00035}, {"funding_time": 2, "funding_rate": 0.00042}]
        self.assertTrue(detect_trap_10(hot, [], {"neutral_low_8h": 3e-05, "neutral_high_8h": 0.00015, "upper_tail_8h": 0.0003, "lower_tail_8h": -0.00015, "persistence_settlements": 2})["triggered"])

    def test_trap_11_hollow_rally_red_etf(self):
        c4h = _mk_candles([58000, 58500, 59800, 61000])
        oi = [{"ts": i, "oi_coin": 600000 - i * 8000, "oi_usd": 35e9, "oi_contracts": 1} for i in range(4)]
        r = detect_trap_11(c4h, oi, {"verdict": "RED"}, {"rally_pct_min": 2.5, "coin_oi_drop_pct_max": -1.5, "lookback_4h_bars": 3})
        self.assertTrue(r["triggered"])
        self.assertEqual(r["severity"], "HIGH")

    def test_trap_12_null_newest_row_pending(self):
        etf_payload = {"ok": True, "pending_t1": True, "newest_date": "2026-12-22", "settled_rows": [{"date": "2026-12-18", "total_net_inflow": -120e6}, {"date": "2026-12-19", "total_net_inflow": -180e6}, {"date": "2026-12-21", "total_net_inflow": -260e6}]}
        reg = compute_etf_regime(etf_payload, {"red_streak_days": 3, "heavy_outflow_usd": -250e6})
        self.assertEqual(reg["verdict"], "RED")
        self.assertIn("T+1 Pending", reg["note"])

    def test_trap_13_weekend_and_christmas_eve_early_close(self):
        sat = datetime(2026, 12, 26, 14, 0, tzinfo=timezone.utc)
        c4h = _mk_candles([60000] * 25)
        c4h[-1]["open"], c4h[-1]["close"] = 60000, 61500
        # Normal volume (1.0x) on weekend => INFO only, NOT triggered
        r_info = detect_trap_13(sat, c4h, self.cal, {"move_pct_min": 1.8, "volume_ratio_thin_max": 0.75})
        self.assertFalse(r_info["triggered"])
        self.assertEqual(r_info["severity"], "INFO")
        self.assertIn("THIN LIQUIDITY WINDOW", r_info["evidence"])
        # Thin volume (0.5x) + >= 1.8% move on weekend & early close => triggered WARN
        c4h[-1]["volume"] = 50.0
        r_sat = detect_trap_13(sat, c4h, self.cal, {"move_pct_min": 1.8, "volume_ratio_thin_max": 0.75})
        self.assertTrue(r_sat["triggered"])
        self.assertEqual(r_sat["severity"], "WARN")
        # Dec 24, 2026 19:00 UTC = 14:00 EST (after 13:00 ET early close)
        xmas_eve = datetime(2026, 12, 24, 19, 0, tzinfo=timezone.utc)
        r_xmas = detect_trap_13(xmas_eve, c4h, self.cal, {"move_pct_min": 1.8, "volume_ratio_thin_max": 0.75})
        self.assertTrue(r_xmas["triggered"])
        self.assertEqual(r_xmas["severity"], "WARN")

    def test_trap_14_fomc_cpi_pce_2027_dst(self):
        win = {"blackout_before_min": 30, "blackout_after_min": 60}
        # FOMC Jan 27 2027 14:00 EST = 19:00 UTC
        self.assertTrue(detect_trap_14(datetime(2027, 1, 27, 19, 15, tzinfo=timezone.utc), self.cal, win)["triggered"])
        # FOMC Mar 17 2027 14:00 EDT = 18:00 UTC
        self.assertTrue(detect_trap_14(datetime(2027, 3, 17, 18, 10, tzinfo=timezone.utc), self.cal, win)["triggered"])
        # FOMC Oct 27 2027 strategy meeting => NOT a blackout veto
        self.assertFalse(detect_trap_14(datetime(2027, 10, 27, 18, 10, tzinfo=timezone.utc), self.cal, win)["triggered"])
        # CPI Jan 13 2027 08:30 EST = 13:30 UTC
        self.assertTrue(detect_trap_14(datetime(2027, 1, 13, 13, 35, tzinfo=timezone.utc), self.cal, win)["triggered"])
        # CPI Jul 14 2027 08:30 EDT = 12:30 UTC
        self.assertTrue(detect_trap_14(datetime(2027, 7, 14, 12, 35, tzinfo=timezone.utc), self.cal, win)["triggered"])
        # BEA PCE May 27 2027 08:30 EDT = 12:30 UTC
        self.assertTrue(detect_trap_14(datetime(2027, 5, 27, 12, 35, tzinfo=timezone.utc), self.cal, win)["triggered"])
        # BEA PCE Dec 2026 ref (BEA 27-03): Jan 28 2027 08:30 EST = 13:30 UTC
        r_pce_jan = detect_trap_14(datetime(2027, 1, 28, 13, 35, tzinfo=timezone.utc), self.cal, win)
        self.assertTrue(r_pce_jan["triggered"])
        self.assertEqual(r_pce_jan["severity"], "VETO")
        # Official BLS NFP Jan 8 2027 (08:30 EST = 13:30 UTC) & Oct 8 2027 (08:30 EDT = 12:30 UTC)
        r_nfp_jan = detect_trap_14(datetime(2027, 1, 8, 13, 35, tzinfo=timezone.utc), self.cal, win)
        self.assertTrue(r_nfp_jan["triggered"])
        self.assertEqual(r_nfp_jan["severity"], "VETO")
        r_nfp_oct = detect_trap_14(datetime(2027, 10, 8, 12, 35, tzinfo=timezone.utc), self.cal, win)
        self.assertTrue(r_nfp_oct["triggered"])
        self.assertEqual(r_nfp_oct["severity"], "VETO")
        # Jan 1 2027 (1st Friday, New Year's Day) must NOT trigger NFP blackout — NYSE holiday only
        jan1_utc = datetime(2027, 1, 1, 13, 35, tzinfo=timezone.utc)
        self.assertFalse(detect_trap_14(jan1_utc, self.cal, win)["triggered"])
        r_jan1_hol = detect_trap_13(jan1_utc, _mk_candles([60000] * 25), self.cal, {"move_pct_min": 1.8, "volume_ratio_thin_max": 0.75})
        self.assertEqual(r_jan1_hol["metrics"]["holiday"]["status"], "CLOSED_HOLIDAY")
        self.assertFalse(r_jan1_hol["triggered"])

    def test_trap_15_cheap_price_red_regime(self):
        c1d = _mk_candles([100000] * 150 + [80000] * 60)
        c1d[140]["high"] = 105000
        r = detect_trap_15(c1d, {"verdict": "RED"}, {"drawdown_from_90d_high_pct": -12.0, "ma_lookback_1d": 200})
        self.assertTrue(r["triggered"])
        self.assertEqual(r["severity"], "HIGH")

    def test_full_pipeline_and_state_diff_no_dup_ping(self):
        snap = {"collected_at_utc": "2026-12-22T00:08:00Z", "candles_4h": {"ok": True, "candles": _mk_candles([90000] * 80)}, "candles_1d": {"ok": False, "candles": []}, "okx_oi_4h": {"ok": False, "rows": []}, "okx_funding": {"ok": False, "rows": []}, "sosovalue_etf": {"ok": False, "pending_t1": True, "rows": [], "settled_rows": []}}
        rep = run_all_detectors(snap, self.rules, self.cal)
        self.assertEqual(len(rep["results"]), 18)
        d1 = compute_diff({}, rep)
        self.assertTrue(d1["should_notify"])
        self.assertEqual(d1["pack_number"], 1)
        self.assertEqual(d1["next_state"]["pack_number"], 1)
        d2 = compute_diff(d1["next_state"], rep)
        self.assertFalse(d2["should_notify"])
        self.assertEqual(d2["pack_number"], 2)
        # INFO-only trigger must NOT notify Telegram
        info_rep = dict(rep)
        info_rep["results"] = list(rep["results"]) + [{"id": "trap_info_test", "triggered": True, "severity": "INFO"}]
        d_info = compute_diff(d1["next_state"], info_rep)
        self.assertFalse(d_info["should_notify"])
        self.assertNotIn("trap_info_test", d_info["next_state"]["active_severities"])
        # Feed regression MUST notify Telegram
        reg_rep = dict(rep)
        reg_rep["sources_ok"] = dict(rep["sources_ok"], candles_4h=False)
        self.assertTrue(compute_diff(d1["next_state"], reg_rep)["should_notify"])

    def test_narrative_auditor(self):
        claim = "Massive short squeeze guaranteed! 3-month heatmap shows whale wall, $4B OI wiped = clean reset, just basis trade unwind, target $19K!"
        ids = {f["id"] for f in audit_narrative_text(claim, self.rules)["flags"]}
        self.assertTrue({"trap_06", "trap_08", "trap_09", "trap_12", "b1_regime"}.issubset(ids))

    def test_trap_16_ema_operator(self):
        # Explicit boundary values per spec
        ev_lt = _format_trap_16_evidence(45550.0, 45831.0, 41.9, -212.3, 51.1, 42507.0, 47478.0, 42, False)
        self.assertIn("EMA9(45,550)<EMA21(45,831)", ev_lt)
        self.assertNotIn(">", ev_lt)
        self.assertEqual(_ema_operator(45550.0, 45831.0), "<")

        ev_gt = _format_trap_16_evidence(46000.0, 45831.0, 60.0, 100.0, 65.0, 42507.0, 47478.0, 42, False)
        self.assertIn("EMA9(46,000)>EMA21(45,831)", ev_gt)
        self.assertEqual(_ema_operator(46000.0, 45831.0), ">")

        ev_eq = _format_trap_16_evidence(45831.0, 45831.0, 50.0, 0.0, 50.0, 42507.0, 47478.0, 42, False)
        self.assertIn("EMA9(45,831)==EMA21(45,831)", ev_eq)
        self.assertEqual(_ema_operator(45831.0, 45831.0), "==")

        # End-to-end detect_trap_16 on falling, rising, and flat 65-bar series
        cfg = {"lookback_range_bars": 42, "ema_fast": 9, "ema_slow": 21, "rsi_period": 14, "rsi_confirm_level": 55.0, "swing_spent_pct_min": 70.0}
        r_fall = detect_trap_16(_mk_candles([50000 - i * 100 for i in range(65)]), cfg)
        self.assertIn("<", r_fall["evidence"])
        self.assertNotIn(">", r_fall["evidence"])
        self.assertFalse(r_fall["metrics"]["all_green"])
        self.assertEqual(r_fall["metrics"]["ema_operator"], "<")
        self.assertLess(r_fall["metrics"]["ema9"], r_fall["metrics"]["ema21"])

        r_rise = detect_trap_16(_mk_candles([40000 + i * 100 for i in range(65)]), cfg)
        self.assertIn(">", r_rise["evidence"])
        self.assertEqual(r_rise["metrics"]["ema_operator"], ">")
        self.assertGreater(r_rise["metrics"]["ema9"], r_rise["metrics"]["ema21"])

        r_flat = detect_trap_16(_mk_candles([45831.0] * 65), cfg)
        self.assertIn("==", r_flat["evidence"])
        self.assertEqual(r_flat["metrics"]["ema_operator"], "==")
        self.assertEqual(r_flat["metrics"]["ema9"], r_flat["metrics"]["ema21"])

    def test_trap_12_nyse_t1_lag(self):
        cfg = {
            "red_streak_days": 3,
            "heavy_outflow_usd": -250e6,
            "settlement_cutoff_hour_et": 20,
            "settlement_cutoff_minute_et": 0,
            "early_close_cutoff_hour_et": 17,
            "early_close_cutoff_minute_et": 0,
        }
        etf_fri = {
            "ok": True,
            "pending_t1": False,
            "newest_date": "2026-12-18",
            "settled_rows": [{"date": "2026-12-18", "total_net_inflow": 12551830.03}],
        }
        # Tue 2026-12-22 01:24 UTC = Mon 2026-12-21 20:24 EST (after Monday cutoff)
        reg_lag = compute_etf_regime(etf_fri, cfg, cal_data=self.cal, now_utc=datetime(2026, 12, 22, 1, 24, tzinfo=timezone.utc))
        self.assertTrue(reg_lag["pending_t1"])
        self.assertEqual(reg_lag["expected_latest_trading_day"], "2026-12-21")
        self.assertEqual(reg_lag["lag_trading_days"], 1)
        self.assertAlmostEqual(reg_lag["latest_settled_flow_usd"], 12551830.03, places=2)
        t12_lag = detect_trap_12(reg_lag)
        self.assertIn("lag=1 trading day", t12_lag["evidence"])
        self.assertEqual(t12_lag["metrics"]["lag_trading_days"], 1)
        self.assertEqual(t12_lag["metrics"]["expected_latest_trading_day"], "2026-12-21")

        # Weekend Sat 2026-12-19 12:00 UTC with Friday 2026-12-18 => NOT pending
        reg_wknd = compute_etf_regime(etf_fri, cfg, cal_data=self.cal, now_utc=datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc))
        self.assertFalse(reg_wknd["pending_t1"])
        self.assertEqual(reg_wknd["lag_trading_days"], 0)

        # Pre-close Mon 2026-12-21 15:00 UTC (10:00 EST) with Friday 2026-12-18 => NOT pending
        reg_pre = compute_etf_regime(etf_fri, cfg, cal_data=self.cal, now_utc=datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc))
        self.assertFalse(reg_pre["pending_t1"])
        self.assertEqual(reg_pre["lag_trading_days"], 0)

        # Post-NYSE-holiday morning: Tue 2027-01-19 01:24 UTC (Mon 2027-01-18 = MLK Day closed)
        etf_jan = {
            "ok": True,
            "pending_t1": False,
            "newest_date": "2027-01-15",
            "settled_rows": [{"date": "2027-01-15", "total_net_inflow": 50e6}],
        }
        reg_hol = compute_etf_regime(etf_jan, cfg, cal_data=self.cal, now_utc=datetime(2027, 1, 19, 1, 24, tzinfo=timezone.utc))
        self.assertFalse(reg_hol["pending_t1"])
        self.assertEqual(reg_hol["expected_latest_trading_day"], "2027-01-15")
        self.assertEqual(reg_hol["lag_trading_days"], 0)

        # Late-Dec 2026 NYSE sessions: Dec 24 early close + Dec 25 Christmas closed
        etf_xmas = {
            "ok": True,
            "pending_t1": False,
            "newest_date": "2026-12-24",
            "settled_rows": [{"date": "2026-12-24", "total_net_inflow": 25e6}],
        }
        reg_xmas = compute_etf_regime(etf_xmas, cfg, cal_data=self.cal, now_utc=datetime(2026, 12, 26, 1, 0, tzinfo=timezone.utc))
        self.assertFalse(reg_xmas["pending_t1"])
        self.assertEqual(reg_xmas["expected_latest_trading_day"], "2026-12-24")
        self.assertEqual(reg_xmas["lag_trading_days"], 0)

    def _build_pack2_like_snapshot(self, etf_override=None, oi_override=None, funding_override=None):
        c4h = _mk_candles([45047.52] * 65)
        # Create equal-low pocket near 44673-44712 below 45047.52 and ceiling 47478 in trap_03 slice
        for i in range(65):
            c4h[i]["high"] = 47478.0 if i == 30 else (48745.12 if i == 10 else 45500.0)
            c4h[i]["low"] = 42507.0 if i == 25 else 44800.0
        c4h[-3]["low"] = 44673.05
        c4h[-2]["low"] = 44712.33
        c4h[-1]["open"] = 44814.0
        c4h[-1]["close"] = 45047.52
        c4h[-1]["low"] = 44800.0
        c4h[-1]["high"] = 45200.0

        c1d = _mk_candles([68000.0] * 150 + [85000.0] * 20 + [50000.0] * 29 + [45047.52])
        c1d[160]["high"] = 87278.54

        return {
            "collected_at_utc": "2026-12-22T01:24:53Z",
            "candles_4h": {"ok": True, "candles": c4h},
            "candles_1d": {"ok": True, "candles": c1d},
            "okx_oi_4h": {"ok": bool(oi_override), "rows": oi_override or []},
            "okx_funding": {"ok": bool(funding_override), "rows": funding_override or []},
            "sosovalue_etf": etf_override or {
                "ok": True,
                "pending_t1": False,
                "newest_date": "2026-12-18",
                "settled_rows": [{"date": "2026-12-18", "total_net_inflow": 12551830.03}],
            },
        }

    def test_verdict_split_and_transitions(self):
        snap = self._build_pack2_like_snapshot()
        rep = run_all_detectors(snap, self.rules, self.cal)
        self.assertEqual(rep["verdict"]["macro_regime_posture"], "BEAR_CAUTION")
        self.assertEqual(rep["verdict"]["tactical_4h_verdict"], "CLEAR")
        self.assertIn("trap_15", rep["triggered_ids"])
        self.assertIn("trap_07", rep["triggered_ids"])

        # Active mechanic flag (trap_10 persistent upper tail + rising OI => WARN) escalates tactical_4h_verdict
        hot_fr = [{"funding_time": 1, "funding_rate": 0.0004}, {"funding_time": 2, "funding_rate": 0.0005}]
        hot_oi = [{"ts": i, "oi_contracts": 1, "oi_coin": 30000 + i * 500, "oi_usd": 1.3e9} for i in range(6)]
        rep_mech = run_all_detectors(self._build_pack2_like_snapshot(oi_override=hot_oi, funding_override=hot_fr), self.rules, self.cal)
        self.assertEqual(rep_mech["verdict"]["tactical_4h_verdict"], "CAUTION")
        self.assertEqual(rep_mech["verdict"]["macro_regime_posture"], "BEAR_CAUTION")

        # Transition check: persistent identical BEAR_CAUTION + CLEAR suppresses duplicate pings
        d1 = compute_diff({}, rep)
        self.assertTrue(d1["should_notify"])
        d2 = compute_diff(d1["next_state"], rep)
        self.assertFalse(d2["should_notify"])
        # Tactical escalation MUST notify
        d3 = compute_diff(d1["next_state"], rep_mech)
        self.assertTrue(d3["should_notify"])
        self.assertTrue(d3["tactical_changed"])
        # Legacy string verdict state migrates cleanly
        legacy_prev = {"pack_number": 2, "verdict": "CAUTION / TRAP WARNING", "active_severities": {"trap_15": "WARN"}, "sources_ok": rep["sources_ok"]}
        d_leg = compute_diff(legacy_prev, rep)
        self.assertEqual(d_leg["pack_number"], 3)
        self.assertIsInstance(d_leg["next_state"]["verdict"], dict)

    def test_resistance_lookback_labels(self):
        c4h = _mk_candles([45000.0] * 65)
        r01 = detect_trap_01(c4h, {"lookback_4h_bars": 60, "wall_proximity_pct": 1.8, "min_room_to_risk_ratio": 1.5})
        self.assertEqual(r01["metrics"]["res_4h_lookback_bars"], 60)
        self.assertEqual(r01["metrics"]["sup_4h_lookback_bars"], 60)
        self.assertIn("60-bar", r01["evidence"])

        r03 = detect_trap_03(c4h, {"lookback_range_bars": 42, "reentry_bars_max": 3})
        self.assertEqual(r03["metrics"]["ceiling_lookback_bars"], 42)
        self.assertEqual(r03["metrics"]["range_offset_bars"], 4)
        self.assertIn("42-bar", r03["evidence"])

        r04 = detect_trap_04(c4h, {"lookback_range_bars": 42, "reclaim_bars_max": 3, "volume_spike_mult": 1.6})
        self.assertEqual(r04["metrics"]["floor_lookback_bars"], 42)
        self.assertEqual(r04["metrics"]["range_offset_bars"], 4)
        self.assertIn("42-bar", r04["evidence"])

        r16 = detect_trap_16(c4h, {"lookback_range_bars": 42, "ema_fast": 9, "ema_slow": 21, "rsi_period": 14, "rsi_confirm_level": 55.0, "swing_spent_pct_min": 70.0})
        self.assertEqual(r16["metrics"]["range_lookback_bars"], 42)
        self.assertIn("42-bar", r16["evidence"])

    def test_upgrade_conditions_deterministic(self):
        rep = run_all_detectors(self._build_pack2_like_snapshot(), self.rules, self.cal)
        uc = rep["upgrade_conditions"]
        self.assertIn("tactical_4h", uc)
        self.assertIn("macro_regime", uc)

        tac_ids = {item["flag_id"] for item in uc["tactical_4h"]}
        mac_ids = {item["flag_id"] for item in uc["macro_regime"]}
        self.assertIn("trap_07", tac_ids)
        self.assertIn("trap_15", mac_ids)

        t15_uc = next(x for x in uc["macro_regime"] if x["flag_id"] == "trap_15")
        subs = {sc["check"]: sc for sc in t15_uc["sub_conditions"]}
        self.assertTrue(subs["etf_outflows_halted"]["already_met"])
        self.assertEqual(subs["etf_outflows_halted"]["current"], 0)
        self.assertFalse(subs["etf_regime_upgrade"]["already_met"])
        self.assertEqual(subs["etf_regime_upgrade"]["required"], "GREEN")
        self.assertEqual(subs["etf_regime_upgrade"]["current"], "AMBER")
        self.assertFalse(subs["closed_4h_reclaim"]["already_met"])
        self.assertEqual(subs["closed_4h_reclaim"]["level"], 47478.0)
        self.assertEqual(subs["closed_4h_reclaim"]["lookback_bars"], 42)

        t15_res = next(r for r in rep["results"] if r["id"] == "trap_15")
        self.assertNotIn("outflows halt", t15_res["falsifier"].lower())
        self.assertIn("47,478.00", t15_res["falsifier"])
        self.assertIn("GREEN", t15_res["falsifier"])

        # Directional edge check: dip to $44,820 (-0.40% below $45,000) MUST keep trap_07 TRIGGERED
        c4h_dip = _mk_candles([45500.0] * 25)
        c4h_dip[-3]["low"] = 44673.05
        c4h_dip[-2]["low"] = 44712.33
        c4h_dip[-1]["close"] = 44820.0
        c4h_dip[-1]["low"] = 44800.0
        r07_dip = detect_trap_07_crowd_pocket(
            c4h_dip,
            {"equal_low_tolerance_pct": 0.20, "round_number_step_usd": 1000, "round_proximity_pct": 0.35, "cluster_proximity_pct": 1.0, "lookback_4h_bars": 18},
        )
        self.assertTrue(r07_dip["triggered"])
        t07_uc = next(x for x in uc["tactical_4h"] if x["flag_id"] == "trap_07")
        self.assertIn("AND dist_to_cluster_pct > cluster_proximity_pct", t07_uc["target_condition"])
        self.assertIsNotNone(t07_uc["numeric_reference"]["dist_to_cluster_pct"])

        # HTML Upgrade / Clear Conditions uses <code> tags, never raw markdown backticks
        from scripts.render_summary import build_html
        html_out = build_html(rep)
        self.assertIn("<code>trap_07</code>", html_out)
        uc_section = html_out.split('aria-label="Upgrade and clear conditions"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("`", uc_section)


if __name__ == "__main__":
    unittest.main()
