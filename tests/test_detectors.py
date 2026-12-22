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
    audit_narrative_text,
    compute_etf_regime,
    detect_trap_09,
    detect_trap_10,
    detect_trap_11,
    detect_trap_13,
    detect_trap_14,
    detect_trap_15,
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


if __name__ == "__main__":
    unittest.main()
