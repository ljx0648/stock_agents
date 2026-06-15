"""
Options market data tools:
- Put/Call ratio per ticker
- Implied Volatility vs Historical Volatility
- Unusual options activity (high OI + volume spikes)
- VIX is already in technical_tools.py
"""
import math
import numpy as np
import yfinance as yf
from datetime import datetime


def _historical_volatility(close_series, window=30) -> float:
    """Annualised HV from log returns over `window` days."""
    if len(close_series) < window + 1:
        return 0.0
    log_returns = np.log(close_series / close_series.shift(1)).dropna()
    hv = float(log_returns.tail(window).std() * math.sqrt(252) * 100)
    return round(hv, 2)


def get_options_sentiment(tickers: list) -> dict:
    """
    For each ticker return:
    - put_call_ratio: total put OI / total call OI across nearest expiry
    - avg_call_iv: average implied vol across ATM calls (nearest expiry)
    - avg_put_iv: average implied vol across ATM puts  (nearest expiry)
    - historical_vol_30d: realised 30-day HV
    - iv_vs_hv: ratio of avg IV to HV (>1.2 = elevated premium, <0.8 = cheap options)
    - sentiment: BEARISH / NEUTRAL / BULLISH based on put/call ratio
    """
    results = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            hist = t.history(period="3mo")
            hv = _historical_volatility(hist["Close"])

            exps = t.options
            if not exps:
                results[symbol] = {"error": "No options data"}
                continue

            # Use the nearest expiry with data
            chain = None
            for exp in exps[:3]:
                try:
                    chain = t.option_chain(exp)
                    if not chain.calls.empty:
                        break
                except Exception:
                    continue

            if chain is None or chain.calls.empty:
                results[symbol] = {"error": "Options chain unavailable"}
                continue

            calls = chain.calls
            puts  = chain.puts

            # Put/Call open interest ratio
            total_call_oi = int(calls["openInterest"].fillna(0).sum())
            total_put_oi  = int(puts["openInterest"].fillna(0).sum())
            pc_ratio = round(total_put_oi / total_call_oi, 3) if total_call_oi else None

            # ATM implied vol: filter strikes within 5% of spot
            spot = round(float(hist["Close"].iloc[-1]), 2)
            atm_calls = calls[abs(calls["strike"] - spot) / spot <= 0.05]
            atm_puts  = puts[abs(puts["strike"]  - spot) / spot <= 0.05]

            avg_call_iv = round(float(atm_calls["impliedVolatility"].mean()) * 100, 1) if not atm_calls.empty else None
            avg_put_iv  = round(float(atm_puts["impliedVolatility"].mean())  * 100, 1) if not atm_puts.empty else None
            avg_iv = round((avg_call_iv + avg_put_iv) / 2, 1) if avg_call_iv and avg_put_iv else (avg_call_iv or avg_put_iv)
            iv_vs_hv = round(avg_iv / hv, 2) if avg_iv and hv else None

            if pc_ratio is None:
                sentiment = "UNKNOWN"
            elif pc_ratio > 1.2:
                sentiment = "BEARISH (elevated put buying)"
            elif pc_ratio < 0.7:
                sentiment = "BULLISH (call-heavy flow)"
            else:
                sentiment = "NEUTRAL"

            results[symbol] = {
                "spot": spot,
                "put_call_ratio": pc_ratio,
                "avg_call_iv_pct": avg_call_iv,
                "avg_put_iv_pct": avg_put_iv,
                "historical_vol_30d_pct": hv,
                "iv_vs_hv": iv_vs_hv,
                "iv_status": "ELEVATED" if iv_vs_hv and iv_vs_hv > 1.2 else ("CHEAP" if iv_vs_hv and iv_vs_hv < 0.8 else "NORMAL"),
                "options_sentiment": sentiment,
                "nearest_expiry": exps[0],
            }
        except Exception as e:
            results[symbol] = {"error": str(e)}
    return results


def get_unusual_options_activity(tickers: list) -> dict:
    """
    Flag unusual options activity: contracts where today's volume is >3x open interest
    or where volume is unusually high in absolute terms. Returns top flags per ticker.
    """
    results = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            exps = t.options
            if not exps:
                results[symbol] = {"flags": []}
                continue

            flags = []
            for exp in exps[:2]:  # check nearest 2 expiries
                try:
                    chain = t.option_chain(exp)
                    for side, df in [("CALL", chain.calls), ("PUT", chain.puts)]:
                        df = df.copy()
                        df = df[df["volume"].notna() & df["openInterest"].notna()]
                        df = df[df["openInterest"] > 100]  # filter low OI noise
                        df["vol_oi_ratio"] = df["volume"] / df["openInterest"]
                        unusual = df[df["vol_oi_ratio"] > 3].nlargest(3, "volume")
                        for _, row in unusual.iterrows():
                            flags.append({
                                "type": side,
                                "strike": row["strike"],
                                "expiry": exp,
                                "volume": int(row["volume"]),
                                "open_interest": int(row["openInterest"]),
                                "vol_oi_ratio": round(row["vol_oi_ratio"], 1),
                                "implied_vol_pct": round(row["impliedVolatility"] * 100, 1),
                            })
                except Exception:
                    continue

            flags.sort(key=lambda x: x["volume"], reverse=True)
            results[symbol] = {"unusual_activity": flags[:5]}
        except Exception as e:
            results[symbol] = {"error": str(e)}
    return results


OPTIONS_TOOL_SCHEMAS = [
    {
        "name": "get_options_sentiment",
        "description": (
            "For each ticker, fetch the put/call OI ratio, ATM implied volatility for calls and puts, "
            "30-day historical volatility, and IV vs HV ratio. Returns an options sentiment reading "
            "(BULLISH/NEUTRAL/BEARISH) per ticker."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "tickers": {"type": "array", "items": {"type": "string"},
                            "description": "List of ticker symbols"}
            },
            "required": ["tickers"],
        },
    },
    {
        "name": "get_unusual_options_activity",
        "description": (
            "Flag unusual options activity — contracts where today's volume is more than 3x open interest. "
            "Returns top flagged contracts per ticker across the two nearest expiries."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "tickers": {"type": "array", "items": {"type": "string"},
                            "description": "List of ticker symbols"}
            },
            "required": ["tickers"],
        },
    },
]

OPTIONS_TOOL_MAP = {
    "get_options_sentiment": get_options_sentiment,
    "get_unusual_options_activity": get_unusual_options_activity,
}
