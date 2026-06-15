"""
Quantitative risk management tools:
- Sharpe / Sortino / Calmar ratios
- Annualized volatility
- Maximum drawdown
- Value at Risk (historical simulation, 95% & 99%)
- Correlation matrix
- Beta vs SPY
"""
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta


def _get_returns(tickers: list, lookback_days: int = 252) -> dict:
    """Fetch daily close prices and compute % returns for each ticker."""
    end = datetime.today()
    start = end - timedelta(days=lookback_days + 30)  # buffer for trading days
    raw = yf.download(tickers, start=start, end=end, auto_adjust=True, progress=False)
    if raw.empty:
        return {}
    close = raw["Close"] if "Close" in raw else raw
    close = close.dropna(how="all")
    # Keep only the last `lookback_days` trading days
    close = close.tail(lookback_days)
    returns = close.pct_change().dropna()
    return returns


def get_risk_metrics(tickers: list, lookback_days: int = 252) -> dict:
    """
    For each ticker compute annualized risk metrics over `lookback_days` trading days:
    - Annualized volatility (%)
    - Sharpe ratio (rf = 4.5%)
    - Sortino ratio
    - Max drawdown (%)
    - Beta vs SPY
    - Calmar ratio (annualized return / |max drawdown|)
    """
    rf_daily = 0.045 / 252  # ~4.5% annual risk-free rate

    all_tickers = list(set(tickers + ["SPY"]))
    rets = _get_returns(all_tickers, lookback_days)
    if rets is None or rets.empty:
        return {"error": "Could not fetch price data."}

    spy_ret = rets["SPY"] if "SPY" in rets.columns else None
    results = {}

    for ticker in tickers:
        if ticker not in rets.columns:
            results[ticker] = {"error": "No data"}
            continue

        r = rets[ticker].dropna()
        if len(r) < 20:
            results[ticker] = {"error": "Insufficient history"}
            continue

        # Annualized vol
        ann_vol = round(float(r.std() * np.sqrt(252) * 100), 2)

        # Sharpe
        excess = r - rf_daily
        sharpe = round(float(excess.mean() / r.std() * np.sqrt(252)), 2) if r.std() > 0 else 0

        # Sortino (downside deviation only)
        downside = r[r < rf_daily]
        sortino_denom = downside.std() * np.sqrt(252) if len(downside) > 1 else 0
        sortino = round(float(excess.mean() * 252 / sortino_denom), 2) if sortino_denom > 0 else 0

        # Max drawdown
        cum = (1 + r).cumprod()
        rolling_max = cum.cummax()
        drawdown = (cum - rolling_max) / rolling_max
        max_dd = round(float(drawdown.min() * 100), 2)

        # Annualized return
        ann_ret = round(float(((1 + r.mean()) ** 252 - 1) * 100), 2)

        # Calmar
        calmar = round(ann_ret / abs(max_dd), 2) if max_dd != 0 else 0

        # Beta vs SPY
        beta = None
        if spy_ret is not None and ticker != "SPY":
            aligned = r.align(spy_ret, join="inner")
            t_r, s_r = aligned
            if len(t_r) > 20:
                cov = np.cov(t_r, s_r)[0][1]
                var_spy = np.var(s_r)
                beta = round(float(cov / var_spy), 2) if var_spy > 0 else None

        results[ticker] = {
            "ann_volatility_pct":  ann_vol,
            "ann_return_pct":      ann_ret,
            "sharpe_ratio":        sharpe,
            "sortino_ratio":       sortino,
            "calmar_ratio":        calmar,
            "max_drawdown_pct":    max_dd,
            "beta_vs_spy":         beta,
            "lookback_days":       len(r),
        }

    return {"metrics": results, "period_trading_days": lookback_days, "rf_rate_annual_pct": 4.5}


def get_portfolio_var(confidence: float = 0.95, lookback_days: int = 252) -> dict:
    """
    Historical-simulation Value at Risk for the portfolio defined in config.py.
    Returns 1-day VaR at the given confidence level in $ and %.
    Also returns 99% VaR and Expected Shortfall (CVaR).
    """
    from config import PORTFOLIO
    if not PORTFOLIO:
        return {"note": "No portfolio defined. Add positions to PORTFOLIO in config.py."}

    tickers = list(PORTFOLIO.keys())
    rets = _get_returns(tickers, lookback_days)
    if rets is None or rets.empty:
        return {"error": "Could not fetch price data."}

    # Get current prices to compute weights
    prices = {}
    for ticker in tickers:
        if ticker in rets.columns:
            # Use last available price from return series reconstruction
            t = yf.Ticker(ticker)
            hist = t.history(period="2d")
            if not hist.empty:
                prices[ticker] = float(hist["Close"].iloc[-1])

    total_value = sum(
        PORTFOLIO[t]["shares"] * prices.get(t, 0) for t in tickers
    )
    if total_value == 0:
        return {"error": "Could not compute portfolio value."}

    weights = {}
    for ticker in tickers:
        val = PORTFOLIO[ticker]["shares"] * prices.get(ticker, 0)
        weights[ticker] = val / total_value

    # Portfolio daily returns (weighted)
    port_ret = sum(
        weights[t] * rets[t] for t in tickers if t in rets.columns
    ).dropna()

    if len(port_ret) < 20:
        return {"error": "Insufficient return history for VaR calculation."}

    # Historical VaR
    var_95 = round(float(np.percentile(port_ret, (1 - 0.95) * 100)) * total_value, 0)
    var_99 = round(float(np.percentile(port_ret, (1 - 0.99) * 100)) * total_value, 0)
    cvar_95 = round(float(port_ret[port_ret <= np.percentile(port_ret, 5)].mean()) * total_value, 0)

    ann_vol = round(float(port_ret.std() * np.sqrt(252) * 100), 2)
    max_dd_series = (1 + port_ret).cumprod()
    max_dd = round(float(((max_dd_series / max_dd_series.cummax()) - 1).min() * 100), 2)

    return {
        "portfolio_value_usd":      round(total_value, 0),
        "var_95_1day_usd":          var_95,
        "var_99_1day_usd":          var_99,
        "cvar_95_1day_usd":         cvar_95,
        "var_95_pct":               round(var_95 / total_value * 100, 2),
        "var_99_pct":               round(var_99 / total_value * 100, 2),
        "portfolio_ann_vol_pct":    ann_vol,
        "portfolio_max_drawdown_pct": max_dd,
        "lookback_days":            len(port_ret),
        "method":                   "Historical Simulation",
    }


def get_correlation_matrix(tickers: list, lookback_days: int = 60) -> dict:
    """
    Compute pairwise correlation of daily returns for the given tickers
    over the last `lookback_days` trading days. Flags pairs with |corr| > 0.85
    (high concentration risk) and pairs with corr < 0.1 (good diversifiers).
    """
    rets = _get_returns(tickers, lookback_days)
    if rets is None or rets.empty:
        return {"error": "Could not fetch data."}

    available = [t for t in tickers if t in rets.columns]
    if len(available) < 2:
        return {"error": "Need at least 2 tickers for correlation."}

    corr = rets[available].corr().round(2)

    high_corr_pairs = []
    low_corr_pairs = []
    seen = set()
    for i in available:
        for j in available:
            if i == j or (j, i) in seen:
                continue
            seen.add((i, j))
            val = float(corr.loc[i, j])
            if abs(val) >= 0.85:
                high_corr_pairs.append({"pair": f"{i}/{j}", "corr": val,
                                         "note": "High correlation — limited diversification benefit"})
            elif val < 0.10:
                low_corr_pairs.append({"pair": f"{i}/{j}", "corr": val,
                                        "note": "Low correlation — good diversifier"})

    return {
        "correlation_matrix": corr.to_dict(),
        "high_correlation_pairs": high_corr_pairs,
        "low_correlation_pairs":  low_corr_pairs,
        "lookback_days":          lookback_days,
        "tickers":                available,
    }


# ── Tool schemas ───────────────────────────────────────────────────────────────

RISK_TOOL_SCHEMAS = [
    {
        "name": "get_risk_metrics",
        "description": (
            "Compute annualized quantitative risk metrics for a list of tickers over the past year: "
            "annualized volatility, Sharpe ratio, Sortino ratio, Calmar ratio, max drawdown, "
            "and Beta vs SPY. Use to identify high-risk names and rank by risk-adjusted returns."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "tickers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of ticker symbols to analyze.",
                },
                "lookback_days": {
                    "type": "integer",
                    "description": "Number of trading days to look back (default 252 = 1 year).",
                    "default": 252,
                },
            },
            "required": ["tickers"],
        },
    },
    {
        "name": "get_portfolio_var",
        "description": (
            "Compute portfolio-level Value at Risk (VaR) using historical simulation. "
            "Returns 1-day VaR at 95% and 99% confidence in $ and %, plus Expected Shortfall (CVaR), "
            "portfolio annualized volatility, and max drawdown. Requires PORTFOLIO defined in config.py."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "confidence": {
                    "type": "number",
                    "description": "Confidence level for VaR (default 0.95).",
                    "default": 0.95,
                },
                "lookback_days": {
                    "type": "integer",
                    "description": "Historical lookback window in trading days (default 252).",
                    "default": 252,
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_correlation_matrix",
        "description": (
            "Compute pairwise return correlations for a list of tickers over the last 60 trading days. "
            "Flags highly correlated pairs (|corr|>0.85, concentration risk) and "
            "low-correlation pairs (corr<0.10, good diversifiers)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "tickers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of ticker symbols.",
                },
                "lookback_days": {
                    "type": "integer",
                    "description": "Lookback window in trading days (default 60).",
                    "default": 60,
                },
            },
            "required": ["tickers"],
        },
    },
]

RISK_TOOL_MAP = {
    "get_risk_metrics":      get_risk_metrics,
    "get_portfolio_var":     get_portfolio_var,
    "get_correlation_matrix": get_correlation_matrix,
}
