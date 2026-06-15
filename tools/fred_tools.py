import requests
from config import FRED_API_KEY, FRED_SERIES, YIELD_CURVE_SERIES

FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"


def _fetch_series(series_id: str, limit: int = 2) -> list:
    resp = requests.get(
        FRED_BASE,
        params={
            "series_id": series_id,
            "api_key": FRED_API_KEY,
            "file_type": "json",
            "sort_order": "desc",
            "limit": limit,
        },
        timeout=10,
    )
    resp.raise_for_status()
    observations = resp.json().get("observations", [])
    return [o for o in observations if o.get("value") != "."]


def get_macro_indicators(series_dict: dict = None) -> dict:
    """Fetch the latest value (and prior value for change) for each FRED series."""
    if series_dict is None:
        series_dict = FRED_SERIES

    results = {}
    for label, series_id in series_dict.items():
        try:
            obs = _fetch_series(series_id, limit=13)  # up to 13 for YoY
            if not obs:
                results[label] = {"error": "No data"}
                continue

            latest = float(obs[0]["value"])
            latest_date = obs[0]["date"]
            prior = float(obs[1]["value"]) if len(obs) > 1 else None
            year_ago = float(obs[12]["value"]) if len(obs) > 12 else None

            entry = {"value": latest, "date": latest_date}
            if prior is not None:
                entry["change_vs_prior"] = round(latest - prior, 3)
            if year_ago is not None:
                entry["yoy_change"] = round(latest - year_ago, 3)

            results[label] = entry
        except Exception as e:
            results[label] = {"error": str(e)}
    return results


def get_yield_curve() -> dict:
    """Fetch 3M, 2Y, 10Y, 30Y Treasury yields and compute key spreads."""
    yields = {}
    for label, series_id in YIELD_CURVE_SERIES.items():
        try:
            obs = _fetch_series(series_id, limit=1)
            if obs:
                yields[label] = float(obs[0]["value"])
        except Exception as e:
            yields[label] = {"error": str(e)}

    result = {"yields": yields}

    # Key spreads
    try:
        spread_10_2 = round(yields["10Y"] - yields["2Y"], 3)
        spread_10_3m = round(yields["10Y"] - yields["3M"], 3)
        result["spread_10Y_2Y"] = spread_10_2
        result["spread_10Y_3M"] = spread_10_3m
        result["curve_status"] = (
            "Inverted (recession signal)" if spread_10_2 < 0 else "Normal"
        )
    except Exception:
        pass

    return result


# Tool schemas for Claude API
FRED_TOOL_SCHEMAS = [
    {
        "name": "get_macro_indicators",
        "description": "Fetch the latest macroeconomic indicators from FRED including Fed Funds Rate, CPI, Unemployment, 10Y Treasury yield, and GDP growth rate. Returns current value, prior value change, and year-over-year change.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
    {
        "name": "get_yield_curve",
        "description": "Fetch current US Treasury yields (3M, 2Y, 10Y, 30Y) and compute the 10Y-2Y and 10Y-3M spreads. Indicates whether the yield curve is normal or inverted.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
]

FRED_TOOL_MAP = {
    "get_macro_indicators": get_macro_indicators,
    "get_yield_curve": get_yield_curve,
}
