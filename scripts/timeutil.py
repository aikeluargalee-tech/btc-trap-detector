"""Timezone & calendar helpers (strictly UTC and SGT/UTC+8; no MYT labels)."""
from __future__ import annotations

import calendar
from datetime import datetime, date, timedelta, timezone
from typing import Dict, List, Optional, Tuple

try:
    from zoneinfo import ZoneInfo
    NY_TZ = ZoneInfo("America/New_York")
    TZ_AVAILABLE = True
except Exception:
    NY_TZ = None
    TZ_AVAILABLE = False

UTC = timezone.utc
SGT = timezone(timedelta(hours=8))


def utc_now() -> datetime:
    return datetime.now(tz=UTC)


def fmt_dual_ts(dt: datetime) -> str:
    """Format strictly in UTC and SGT (UTC+8)."""
    dt_utc = dt.astimezone(UTC)
    dt_sgt = dt.astimezone(SGT)
    return f"{dt_utc.strftime('%Y-%m-%d %H:%M UTC')} | {dt_sgt.strftime('%Y-%m-%d %H:%M SGT')}"


def first_friday(year: int, month: int) -> date:
    c = calendar.monthcalendar(year, month)
    for week in c:
        if week[calendar.FRIDAY] != 0:
            return date(year, month, week[calendar.FRIDAY])
    raise ValueError("No Friday found")


def last_friday(year: int, month: int) -> date:
    c = calendar.monthcalendar(year, month)
    for week in reversed(c):
        if week[calendar.FRIDAY] != 0:
            return date(year, month, week[calendar.FRIDAY])
    raise ValueError("No Friday found")


def et_to_utc(d: date, hour: int, minute: int) -> Optional[datetime]:
    if not TZ_AVAILABLE or NY_TZ is None:
        return None
    local_dt = datetime(d.year, d.month, d.day, hour, minute, tzinfo=NY_TZ)
    return local_dt.astimezone(UTC)


def is_weekend_thin_window(dt_utc: datetime) -> bool:
    """Fri 21:00 UTC -> Mon 08:00 UTC (thin institutional window)."""
    wd = dt_utc.weekday()  # Mon=0 .. Sun=6
    hm = dt_utc.hour * 60 + dt_utc.minute
    if wd == 4 and hm >= 21 * 60:
        return True
    if wd in (5, 6):
        return True
    if wd == 0 and hm < 8 * 60:
        return True
    return False


def check_holiday_status(dt_utc: datetime, cal_data: Dict) -> Dict:
    if not TZ_AVAILABLE or NY_TZ is None:
        return {"status": "DATA UNAVAILABLE — tzdata/zoneinfo missing", "is_holiday": False, "is_early_close": False, "label": None}
    dt_ny = dt_utc.astimezone(NY_TZ)
    d_str = dt_ny.date().isoformat()
    for h in cal_data.get("nyse_holidays_closed", []):
        if h.get("date") == d_str:
            return {"status": "CLOSED_HOLIDAY", "is_holiday": True, "is_early_close": False, "label": h.get("label")}
    for e in cal_data.get("nyse_early_closes_1300_et", []):
        if e.get("date") == d_str:
            after_close = (dt_ny.hour > 13) or (dt_ny.hour == 13 and dt_ny.minute >= 0)
            return {
                "status": "EARLY_CLOSE_AFTER_1300_ET" if after_close else "EARLY_CLOSE_DAY",
                "is_holiday": False,
                "is_early_close": True,
                "label": e.get("label"),
                "after_early_close": after_close,
            }
    return {"status": "REGULAR_WEEKDAY", "is_holiday": False, "is_early_close": False, "label": None}


def active_macro_events(dt_utc: datetime, cal_data: Dict, before_min: int = 30, after_min: int = 60) -> Tuple[List[Dict], List[Dict]]:
    """Return (active_blackouts, upcoming_24h) for FOMC, NFP, Deribit expiry, and custom_macro_events."""
    events: List[Tuple[datetime, str, str, bool]] = []

    for ev in cal_data.get("fomc_decisions_et_1400", []):
        try:
            d = date.fromisoformat(ev["date"])
        except Exception:
            continue
        is_decision = bool(ev.get("decision_expected", True))
        ts = et_to_utc(d, 14, 0)
        if ts:
            events.append((ts, ev.get("label", "FOMC Meeting"), "fomc" if is_decision else "fomc_info", is_decision))

    check_months = {(dt_utc.year, dt_utc.month)}
    nxt = dt_utc + timedelta(days=2)
    prv = dt_utc - timedelta(days=2)
    check_months.add((nxt.year, nxt.month))
    check_months.add((prv.year, prv.month))

    explicit_nfp_years = set()
    for ev in cal_data.get("custom_macro_events", []):
        label_low = str(ev.get("label", "")).lower()
        if ev.get("kind") == "nfp" or "nfp" in label_low or "employment situation" in label_low:
            try:
                if ev.get("datetime_utc"):
                    explicit_nfp_years.add(datetime.fromisoformat(ev["datetime_utc"].replace("Z", "+00:00")).year)
                elif ev.get("date"):
                    explicit_nfp_years.add(date.fromisoformat(ev["date"]).year)
            except Exception:
                continue

    for yr, mo in sorted(check_months):
        if yr not in explicit_nfp_years:
            nfp_d = first_friday(yr, mo)
            nfp_ts = et_to_utc(nfp_d, 8, 30)
            if nfp_ts:
                events.append((nfp_ts, f"US NFP (estimated 1st Friday {nfp_d.isoformat()})", "nfp", True))
        exp_d = last_friday(yr, mo)
        exp_ts = datetime(exp_d.year, exp_d.month, exp_d.day, 8, 0, tzinfo=UTC)
        events.append((exp_ts, f"Deribit Monthly BTC Options Expiry ({exp_d.isoformat()})", "deribit_expiry", True))

    for ev in cal_data.get("custom_macro_events", []):
        try:
            ts_str = ev.get("datetime_utc")
            if ts_str:
                ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).astimezone(UTC)
            else:
                d = date.fromisoformat(ev["date"])
                hh, mm = [int(x) for x in ev.get("time_et", "08:30").split(":")]
                ts = et_to_utc(d, hh, mm)
            if ts:
                events.append((ts, ev.get("label", "Custom Macro Event"), ev.get("kind", "custom"), bool(ev.get("blackout", True))))
        except Exception:
            continue

    active = []
    upcoming = []
    for ts, label, kind, is_blackout in events:
        delta_min = (dt_utc - ts).total_seconds() / 60.0
        post_win = max(after_min, 90) if kind == "fomc" else after_min
        entry = {
            "kind": kind,
            "label": label,
            "timestamp_dual": fmt_dual_ts(ts),
            "minutes_from_event": round(delta_min, 1),
            "blackout_eligible": is_blackout,
        }
        if is_blackout and -before_min <= delta_min <= post_win:
            active.append(entry)
        elif 0 < -delta_min <= 24 * 60:
            upcoming.append(entry)

    return active, sorted(upcoming, key=lambda x: abs(x["minutes_from_event"]))
