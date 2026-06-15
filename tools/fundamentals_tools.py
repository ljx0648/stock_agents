"""
Fundamentals tools:
- Valuation ratios: P/E, Forward P/E, P/S, PEG, EV/EBITDA
- Earnings: next earnings date, expected move, EPS/revenue growth trend
- Insider activity: recent buys/sells from SEC filings (via yfinance)
"""
import yfinance as yf
from datetime import datetime, timedelta


def get_valuation_ratios(tickers: list) -> dict:
    """
    Fetch key valuation metrics for each ticker:
    P/E (trailing & forward), P/S, PEG, EV/EBITDA, P/B,
    revenue growth YoY, EPS growth YoY, profit margin, debt/equity.
    """
    results = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            info = t.info

            def safe(key, default=None):
                v = info.get(key)
                return round(v, 2) if isinstance(v, float) else (v if v is not None else default)

            results[symbol] = {
                "price":               safe("currentPrice") or safe("regularMarketPrice"),
                "market_cap_B":        round(info.get("marketCap", 0) / 1e9, 1) if info.get("marketCap") else None,
                "pe_trailing":         safe("trailingPE"),
                "pe_forward":          safe("forwardPE"),
                "peg_ratio":           safe("pegRatio"),
                "price_to_sales":      safe("priceToSalesTrailing12Months"),
                "price_to_book":       safe("priceToBook"),
                "ev_to_ebitda":        safe("enterpriseToEbitda"),
                "revenue_growth_yoy":  safe("revenueGrowth"),   # decimal e.g. 0.12 = 12%
                "earnings_growth_yoy": safe("earningsGrowth"),
                "profit_margin":       safe("profitMargins"),
                "debt_to_equity":      safe("debtToEquity"),
                "return_on_equity":    safe("returnOnEquity"),
                "free_cashflow_B":     round(info.get("freeCashflow", 0) / 1e9, 2) if info.get("freeCashflow") else None,
            }
        except Exception as e:
            results[symbol] = {"error": str(e)}
    return results


def get_earnings_calendar(tickers: list) -> dict:
    """
    For each ticker, fetch the next earnings date and the analyst consensus
    EPS estimate. Also compute the implied expected move from options (if available).
    """
    results = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            info = t.info
            cal = t.calendar

            next_earnings = None
            if cal is not None and not cal.empty:
                # calendar is a DataFrame with dates as columns
                try:
                    dates = cal.columns.tolist()
                    if dates:
                        next_earnings = str(dates[0])[:10]
                except Exception:
                    pass

            # Fallback: earnings dates from info
            if not next_earnings:
                ts = info.get("earningsTimestamp") or info.get("earningsTimestampStart")
                if ts:
                    next_earnings = datetime.fromtimestamp(ts).strftime("%Y-%m-%d")

            # EPS estimates
            eps_estimate = None
            rev_estimate_B = None
            try:
                if cal is not None and not cal.empty:
                    row_eps = cal[cal.index == "EPS Estimate"]
                    row_rev = cal[cal.index == "Revenue Estimate"]
                    if not row_eps.empty:
                        eps_estimate = round(float(row_eps.iloc[0, 0]), 3)
                    if not row_rev.empty:
                        rev_estimate_B = round(float(row_rev.iloc[0, 0]) / 1e9, 2)
            except Exception:
                pass

            # Days until earnings
            days_until = None
            if next_earnings:
                try:
                    diff = (datetime.strptime(next_earnings, "%Y-%m-%d") - datetime.now()).days
                    days_until = diff
                except Exception:
                    pass

            # Historical earnings surprises (last 4 quarters)
            surprises = []
            try:
                hist = t.earnings_history
                if hist is not None and not hist.empty:
                    for _, row in hist.head(4).iterrows():
                        actual = row.get("epsActual")
                        est    = row.get("epsEstimate")
                        if actual is not None and est is not None and est != 0:
                            surprise_pct = round((actual - est) / abs(est) * 100, 1)
                            surprises.append({
                                "quarter": str(row.get("quarter", ""))[:10] if row.get("quarter") else "",
                                "actual_eps": round(actual, 3),
                                "estimate_eps": round(est, 3),
                                "surprise_pct": surprise_pct,
                            })
            except Exception:
                pass

            results[symbol] = {
                "next_earnings_date":     next_earnings,
                "days_until_earnings":    days_until,
                "eps_estimate":           eps_estimate,
                "revenue_estimate_B":     rev_estimate_B,
                "last_4_surprises":       surprises,
                "avg_surprise_pct":       round(sum(s["surprise_pct"] for s in surprises) / len(surprises), 1) if surprises else None,
            }
        except Exception as e:
            results[symbol] = {"error": str(e)}
    return results


def get_insider_activity(tickers: list) -> dict:
    """
    Fetch recent insider transactions (buys/sells) for each ticker.
    Returns last 10 transactions with insider name, role, transaction type, shares, and value.
    """
    results = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            ins = t.insider_transactions

            if ins is None or ins.empty:
                results[symbol] = {"transactions": [], "summary": "No recent insider data"}
                continue

            transactions = []
            for _, row in ins.head(10).iterrows():
                shares = row.get("shares") or row.get("Shares")
                value  = row.get("value")  or row.get("Value")
                txn_type = str(row.get("transaction") or row.get("Transaction") or "")
                insider  = str(row.get("insider")     or row.get("Insider") or "")
                position = str(row.get("position")    or row.get("Position") or "")
                date_val = row.get("startDate") or row.get("date") or row.get("Date")
                date_str = str(date_val)[:10] if date_val is not None else ""

                transactions.append({
                    "date":        date_str,
                    "insider":     insider,
                    "position":    position,
                    "transaction": txn_type,
                    "shares":      int(shares) if shares and str(shares) != "nan" else None,
                    "value_USD":   int(value)  if value  and str(value)  != "nan" else None,
                })

            # Summarise net bias
            buys  = sum(1 for tx in transactions if "buy"  in tx["transaction"].lower() or "purchase" in tx["transaction"].lower())
            sells = sum(1 for tx in transactions if "sell" in tx["transaction"].lower() or "sale"     in tx["transaction"].lower())

            if buys > sells * 2:
                bias = "BULLISH (insider buying dominates)"
            elif sells > buys * 2:
                bias = "BEARISH (insider selling dominates)"
            else:
                bias = "MIXED"

            results[symbol] = {
                "transactions": transactions,
                "recent_buys":  buys,
                "recent_sells": sells,
                "insider_bias": bias,
            }
        except Exception as e:
            results[symbol] = {"error": str(e)}
    return results


FUNDAMENTALS_TOOL_SCHEMAS = [
    {
        "name": "get_valuation_ratios",
        "description": (
            "Fetch P/E (trailing & forward), P/S, PEG, EV/EBITDA, P/B, revenue growth YoY, "
            "EPS growth YoY, profit margin, debt/equity, ROE, and free cash flow for a list of tickers."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"tickers": {"type": "array", "items": {"type": "string"}}},
            "required": ["tickers"],
        },
    },
    {
        "name": "get_earnings_calendar",
        "description": (
            "For each ticker, fetch the next earnings date, days until earnings, EPS and revenue consensus estimates, "
            "and the last 4 quarters of EPS surprises (actual vs estimate %)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"tickers": {"type": "array", "items": {"type": "string"}}},
            "required": ["tickers"],
        },
    },
    {
        "name": "get_insider_activity",
        "description": (
            "Fetch recent SEC insider transactions (buys/sells) for each ticker. "
            "Returns last 10 transactions with insider name, role, date, shares, and value. "
            "Summarises overall insider bias as BULLISH, BEARISH, or MIXED."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"tickers": {"type": "array", "items": {"type": "string"}}},
            "required": ["tickers"],
        },
    },
]

FUNDAMENTALS_TOOL_MAP = {
    "get_valuation_ratios":  get_valuation_ratios,
    "get_earnings_calendar": get_earnings_calendar,
    "get_insider_activity":  get_insider_activity,
}
