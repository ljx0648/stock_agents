"""
Calendar tools:
- Economic calendar for the week (ForexFactory API - USD and CAD events)
- Earnings calendar for top S&P 500 / TSX names this week (yfinance)
"""
import requests
import yfinance as yf
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed


# ── Economic Calendar ──────────────────────────────────────────────────────────

def get_economic_calendar() -> dict:
    """
    Fetch this week's economic calendar from ForexFactory public JSON feed.
    Filters for USD (US) and CAD (Canada) events.
    Returns events grouped by day with time (ET), prior, forecast, and impact level.
    ForexFactory times are in New York time.
    """
    try:
        url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
        resp = requests.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        raw_events = resp.json()
    except Exception as e:
        return {"error": str(e), "events": []}

    events = []
    for ev in raw_events:
        country = ev.get("country", "")
        if country not in ("USD", "CAD"):
            continue

        # Parse ISO date string
        raw_date = ev.get("date", "")
        try:
            dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            # ForexFactory dates are in New York time (EST/EDT)
            date_str = dt.strftime("%Y-%m-%d")
            day_name = dt.strftime("%A")
            time_str = dt.strftime("%I:%M %p ET") if dt.hour != 0 or dt.minute != 0 else "All Day"
        except Exception:
            date_str = raw_date[:10] if raw_date else ""
            day_name = ""
            time_str = "TBD"

        events.append({
            "day":      day_name,
            "date":     date_str,
            "time":     time_str,
            "country":  country,
            "event":    ev.get("title", ""),
            "impact":   ev.get("impact", "Low"),
            "previous": ev.get("previous", ""),
            "estimate": ev.get("forecast", ""),
            "actual":   ev.get("actual", ""),
        })

    # Sort by date/time
    events.sort(key=lambda x: (x["date"], x["time"]))

    high   = [e for e in events if e["impact"] == "High"]
    medium = [e for e in events if e["impact"] == "Medium"]

    # Group all events by day for the full calendar view
    by_day = {}
    for ev in events:
        day = ev["day"] + " " + ev["date"]
        by_day.setdefault(day, []).append(ev)

    return {
        "high_impact":   high,
        "medium_impact": medium,
        "by_day":        by_day,
        "total_events":  len(events),
    }


# ── Earnings Calendar ──────────────────────────────────────────────────────────

# Top names commonly watched by investors (US + Canada)
EARNINGS_WATCHLIST = [
    # US Mega-caps
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "BRK-B",
    # US Financials
    "JPM", "GS", "MS", "BAC", "WFC", "C", "AXP", "V", "MA",
    # US Tech
    "AMD", "INTC", "AVGO", "QCOM", "CRM", "ORCL", "IBM", "AMAT", "MU",
    # US Consumer / Health
    "WMT", "COST", "HD", "TGT", "DIS", "NFLX", "PFE", "LLY", "JNJ", "MRK",
    # US Energy / Industrials
    "XOM", "CVX", "CAT", "DE", "GE", "RTX", "LMT",
    # Canadian names (TSX-listed via yfinance)
    "RY.TO", "TD.TO", "BNS.TO", "BMO.TO", "CM.TO",   # Big 5 banks
    "ENB.TO", "CNQ.TO", "SU.TO",                       # Energy
    "SHOP.TO", "CP.TO", "CNR.TO",                      # Tech + Rail
]


def _check_earnings(symbol):
    """Check if a ticker has earnings in the next 7 days. Returns event dict or None."""
    try:
        t = yf.Ticker(symbol)
        cal = t.calendar
        if cal is None or (hasattr(cal, "empty") and cal.empty):
            return None

        # calendar is a DataFrame; columns are dates
        dates = cal.columns.tolist()
        if not dates:
            return None

        next_date = dates[0]
        # Normalize to datetime
        if hasattr(next_date, "date"):
            next_dt = datetime.combine(next_date.date(), datetime.min.time())
        else:
            next_dt = datetime.strptime(str(next_date)[:10], "%Y-%m-%d")

        now = datetime.now()
        cutoff = now + timedelta(days=7)
        if not (now.date() <= next_dt.date() <= cutoff.date()):
            return None

        # Try to get EPS estimate
        eps_est = None
        try:
            row = cal[cal.index == "EPS Estimate"]
            if not row.empty:
                eps_est = round(float(row.iloc[0, 0]), 3)
        except Exception:
            pass

        # Try to infer pre/post market (yfinance doesn't always give this)
        # Convention: if time is in 'earningsTimestampStart' we can check
        info = {}
        try:
            info = t.info
        except Exception:
            pass

        timing = "Unknown"
        ts_start = info.get("earningsTimestampStart")
        if ts_start:
            try:
                ts_dt = datetime.fromtimestamp(ts_start)
                hour = ts_dt.hour
                if hour < 10:
                    timing = "Pre-Market"
                elif hour >= 16:
                    timing = "After-Hours"
                else:
                    timing = "During Market"
            except Exception:
                pass

        return {
            "ticker":      symbol,
            "date":        next_dt.strftime("%Y-%m-%d"),
            "day":         next_dt.strftime("%A"),
            "timing":      timing,
            "eps_estimate":eps_est,
        }
    except Exception:
        return None


def get_earnings_this_week() -> dict:
    """
    Return earnings reports from the EARNINGS_WATCHLIST scheduled in the next 7 days.
    Fetches in parallel, tagged with pre-market / after-hours timing where available.
    """
    results = []
    with ThreadPoolExecutor(max_workers=12) as executor:
        futures = {executor.submit(_check_earnings, sym): sym for sym in EARNINGS_WATCHLIST}
        for future in as_completed(futures):
            r = future.result()
            if r:
                results.append(r)

    results.sort(key=lambda x: x["date"])

    pre  = [r for r in results if r["timing"] == "Pre-Market"]
    post = [r for r in results if r["timing"] == "After-Hours"]
    other= [r for r in results if r["timing"] not in ("Pre-Market", "After-Hours")]

    return {
        "pre_market":   pre,
        "after_hours":  post,
        "other":        other,
        "all_earnings": results,
        "count":        len(results),
    }


# ── Tool schemas ───────────────────────────────────────────────────────────────

CALENDAR_TOOL_SCHEMAS = [
    {
        "name": "get_economic_calendar",
        "description": (
            "Fetch this week's economic calendar for USD (US) and CAD (Canada) events "
            "from ForexFactory. Returns each event with: day, date, time (ET), event name, "
            "impact level (High/Medium/Low), previous reading, current estimate, and actual "
            "result if released. Grouped by day for the full week view."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_earnings_this_week",
        "description": (
            "Return earnings reports for top US and Canadian companies scheduled in the "
            "next 7 days. Includes ticker, date, day of week, pre-market vs after-hours timing, "
            "and consensus EPS estimate where available."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
]

CALENDAR_TOOL_MAP = {
    "get_economic_calendar": get_economic_calendar,
    "get_earnings_this_week": get_earnings_this_week,
}
