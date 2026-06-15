"""
Portfolio tracking tools:
- P&L per position and total portfolio
- Sector/concentration exposure
- Rebalancing drift alerts
- Position-level signal flags (cross-referenced from other agents)
"""
import yfinance as yf
from config import PORTFOLIO, PORTFOLIO_TARGETS, SECTOR_NAMES


# Sector ETF -> sector name mapping (for classifying individual stocks)
_SECTOR_ETF_TO_NAME = SECTOR_NAMES  # e.g. {"XLK": "Technology", ...}


def _get_sector(info: dict) -> str:
    """Extract sector from yfinance info dict."""
    return info.get("sector") or "Unknown"


def get_portfolio_pnl() -> dict:
    """
    For each holding in PORTFOLIO, fetch the current price and compute:
    - Current market value
    - Unrealized gain/loss ($ and %)
    - 1-day change in market value
    Also returns total portfolio value, total cost, total P&L, and day change.
    """
    if not PORTFOLIO:
        return {"error": "No portfolio defined. Add positions to PORTFOLIO in config.py."}

    positions = {}
    total_cost = 0.0
    total_value = 0.0
    total_day_change = 0.0

    for symbol, holding in PORTFOLIO.items():
        shares = holding.get("shares", 0)
        cost_basis = holding.get("cost_basis", 0)

        try:
            t = yf.Ticker(symbol)
            hist = t.history(period="2d")
            if hist.empty or len(hist) < 1:
                positions[symbol] = {"error": "No price data"}
                continue

            price = round(float(hist["Close"].iloc[-1]), 2)
            prev_price = round(float(hist["Close"].iloc[-2]), 2) if len(hist) >= 2 else price

            market_value  = round(shares * price, 2)
            cost_value    = round(shares * cost_basis, 2)
            unrealized_pnl= round(market_value - cost_value, 2)
            pnl_pct       = round((price - cost_basis) / cost_basis * 100, 2) if cost_basis else 0
            day_change    = round(shares * (price - prev_price), 2)
            day_pct       = round((price - prev_price) / prev_price * 100, 2) if prev_price else 0

            total_cost        += cost_value
            total_value       += market_value
            total_day_change  += day_change

            positions[symbol] = {
                "shares":          shares,
                "cost_basis":      cost_basis,
                "current_price":   price,
                "market_value":    market_value,
                "unrealized_pnl":  unrealized_pnl,
                "pnl_pct":         pnl_pct,
                "day_change_usd":  day_change,
                "day_change_pct":  day_pct,
                "signal":          "WINNER" if pnl_pct > 10 else ("LOSER" if pnl_pct < -10 else "FLAT"),
            }
        except Exception as e:
            positions[symbol] = {"error": str(e)}

    total_pnl     = round(total_value - total_cost, 2)
    total_pnl_pct = round(total_pnl / total_cost * 100, 2) if total_cost else 0

    return {
        "positions":          positions,
        "total_market_value": round(total_value, 2),
        "total_cost":         round(total_cost, 2),
        "total_unrealized_pnl": total_pnl,
        "total_pnl_pct":      total_pnl_pct,
        "total_day_change":   round(total_day_change, 2),
    }


def get_portfolio_exposure() -> dict:
    """
    Compute sector and single-name concentration of the portfolio.
    Returns:
    - weight_pct per ticker (% of total market value)
    - sector breakdown (% of total per sector)
    - concentration risk flags (any single name > 20%, any sector > 40%)
    """
    if not PORTFOLIO:
        return {"error": "No portfolio defined."}

    values = {}
    sectors = {}
    total_value = 0.0

    for symbol, holding in PORTFOLIO.items():
        shares = holding.get("shares", 0)
        try:
            t = yf.Ticker(symbol)
            hist = t.history(period="1d")
            price = float(hist["Close"].iloc[-1]) if not hist.empty else 0
            info = t.info
            sector = _get_sector(info)
        except Exception:
            price = 0
            sector = "Unknown"

        val = shares * price
        values[symbol] = {"value": round(val, 2), "sector": sector}
        sectors[sector] = sectors.get(sector, 0) + val
        total_value += val

    weights = {}
    for sym, data in values.items():
        pct = round(data["value"] / total_value * 100, 1) if total_value else 0
        weights[sym] = {"market_value": data["value"], "weight_pct": pct, "sector": data["sector"]}

    sector_weights = {s: round(v / total_value * 100, 1) for s, v in sectors.items()} if total_value else {}

    # Concentration flags
    flags = []
    for sym, w in weights.items():
        if w["weight_pct"] > 20:
            flags.append(f"{sym} is {w['weight_pct']}% of portfolio — high single-name concentration")
    for sector, pct in sector_weights.items():
        if pct > 40:
            flags.append(f"{sector} sector is {pct}% of portfolio — high sector concentration")

    return {
        "total_market_value": round(total_value, 2),
        "position_weights":   weights,
        "sector_weights":     sector_weights,
        "concentration_flags": flags,
    }


def get_rebalancing_alerts() -> dict:
    """
    Compare current position weights to PORTFOLIO_TARGETS.
    Flag any position that has drifted more than 5 percentage points from its target.
    Returns drift table and suggested rebalancing actions.
    """
    if not PORTFOLIO:
        return {"error": "No portfolio defined."}
    if not PORTFOLIO_TARGETS:
        return {"note": "No target weights defined in PORTFOLIO_TARGETS. Add them to config.py to enable rebalancing alerts."}

    # Get current weights
    exposure = get_portfolio_exposure()
    if "error" in exposure:
        return exposure

    current_weights = {sym: data["weight_pct"] for sym, data in exposure["position_weights"].items()}
    total_value = exposure["total_market_value"]

    alerts = []
    drift_table = {}

    all_tickers = set(list(current_weights.keys()) + list(PORTFOLIO_TARGETS.keys()))
    for sym in all_tickers:
        current = current_weights.get(sym, 0)
        target  = PORTFOLIO_TARGETS.get(sym, 0)
        drift   = round(current - target, 1)
        drift_table[sym] = {"current_pct": current, "target_pct": target, "drift_pct": drift}

        if abs(drift) >= 5:
            direction = "OVERWEIGHT" if drift > 0 else "UNDERWEIGHT"
            usd_to_rebalance = round(abs(drift / 100) * total_value, 0)
            alerts.append({
                "ticker":    sym,
                "status":    direction,
                "drift_pct": drift,
                "action":    f"{'Trim' if drift > 0 else 'Add'} ~${usd_to_rebalance:,.0f}",
            })

    return {
        "drift_table":         drift_table,
        "rebalancing_alerts":  alerts,
        "alert_count":         len(alerts),
    }


# ── Tool schemas ───────────────────────────────────────────────────────────────

PORTFOLIO_TOOL_SCHEMAS = [
    {
        "name": "get_portfolio_pnl",
        "description": (
            "Fetch current prices for all portfolio holdings and compute unrealized P&L "
            "($ and %), day change, and total portfolio value vs cost. "
            "Flags big winners (>+10%) and losers (<-10%)."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_portfolio_exposure",
        "description": (
            "Compute each position's weight as % of total portfolio value, and aggregate "
            "by sector. Flags high single-name concentration (>20%) and sector concentration (>40%)."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_rebalancing_alerts",
        "description": (
            "Compare current position weights to target weights defined in PORTFOLIO_TARGETS. "
            "Flags any position that has drifted >5 percentage points from its target, "
            "and suggests a dollar amount to trim or add."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
]

PORTFOLIO_TOOL_MAP = {
    "get_portfolio_pnl":        get_portfolio_pnl,
    "get_portfolio_exposure":   get_portfolio_exposure,
    "get_rebalancing_alerts":   get_rebalancing_alerts,
}
