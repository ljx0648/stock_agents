"""
Commodities price tools:
- WTI Crude Oil, Brent Crude, Natural Gas
- Gold, Silver, Copper
- USD Index, Bitcoin (as risk sentiment proxies)
"""
import yfinance as yf

COMMODITIES = {
    "WTI Crude Oil":  "CL=F",
    "Brent Crude":    "BZ=F",
    "Natural Gas":    "NG=F",
    "Gold":           "GC=F",
    "Silver":         "SI=F",
    "Copper":         "HG=F",
    "USD Index":      "DX-Y.NYB",
    "Bitcoin":        "BTC-USD",
}

COMMODITY_UNITS = {
    "WTI Crude Oil": "$/bbl",
    "Brent Crude":   "$/bbl",
    "Natural Gas":   "$/MMBtu",
    "Gold":          "$/oz",
    "Silver":        "$/oz",
    "Copper":        "$/lb",
    "USD Index":     "index",
    "Bitcoin":       "USD",
}


def get_commodity_prices() -> dict:
    """
    Fetch current prices, 1-day and 5-day % change for key commodities
    and macro proxies (USD Index, Bitcoin).
    Returns a dict keyed by commodity name.
    """
    results = {}
    for name, ticker in COMMODITIES.items():
        try:
            t = yf.Ticker(ticker)
            hist = t.history(period="7d")
            if hist.empty or len(hist) < 2:
                results[name] = {"error": "No data"}
                continue

            price = round(float(hist["Close"].iloc[-1]), 4)
            prev  = round(float(hist["Close"].iloc[-2]), 4)
            pct_1d = round((price - prev) / prev * 100, 2) if prev else 0

            week_ago = round(float(hist["Close"].iloc[0]), 4) if len(hist) >= 5 else prev
            pct_5d   = round((price - week_ago) / week_ago * 100, 2) if week_ago else 0

            # Determine direction signal
            if pct_1d > 1.5:
                direction = "STRONG UP"
            elif pct_1d > 0.3:
                direction = "UP"
            elif pct_1d < -1.5:
                direction = "STRONG DOWN"
            elif pct_1d < -0.3:
                direction = "DOWN"
            else:
                direction = "FLAT"

            results[name] = {
                "price":    price,
                "unit":     COMMODITY_UNITS.get(name, ""),
                "pct_1d":   pct_1d,
                "pct_5d":   pct_5d,
                "direction":direction,
                "ticker":   ticker,
            }
        except Exception as e:
            results[name] = {"error": str(e)}
    return results


COMMODITIES_TOOL_SCHEMAS = [
    {
        "name": "get_commodity_prices",
        "description": (
            "Fetch current prices and 1-day / 5-day % change for key commodities "
            "(WTI Crude, Brent, Natural Gas, Gold, Silver, Copper) and macro proxies "
            "(USD Index, Bitcoin). Use to assess commodity-driven macro themes and "
            "inflation/deflation signals."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
]

COMMODITIES_TOOL_MAP = {
    "get_commodity_prices": get_commodity_prices,
}
