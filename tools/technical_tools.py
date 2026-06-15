"""
Technical analysis tools: RSI, MACD, Moving Averages, Bollinger Bands, Volume signals.
Uses the `ta` library on top of yfinance historical data.
"""
import yfinance as yf
import pandas as pd
from ta.momentum import RSIIndicator
from ta.trend import MACD, EMAIndicator, SMAIndicator
from ta.volatility import BollingerBands


def get_technical_signals(tickers: list) -> dict:
    """
    For each ticker, compute:
    - RSI(14): overbought >70, oversold <30
    - MACD line, signal line, histogram, and crossover direction
    - 50-day and 200-day SMA; golden/death cross status
    - Price vs 20-day Bollinger Band (upper/mid/lower)
    - Overall signal: BULLISH / BEARISH / NEUTRAL
    """
    results = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            hist = t.history(period="1y")
            if len(hist) < 50:
                results[symbol] = {"error": "Insufficient history"}
                continue

            close = hist["Close"]
            high  = hist["High"]
            low   = hist["Low"]

            # --- RSI(14) ---
            rsi_val = round(float(RSIIndicator(close, window=14).rsi().iloc[-1]), 1)
            if rsi_val >= 70:
                rsi_signal = "OVERBOUGHT"
            elif rsi_val <= 30:
                rsi_signal = "OVERSOLD"
            else:
                rsi_signal = "NEUTRAL"

            # --- MACD (12, 26, 9) ---
            macd_ind  = MACD(close, window_slow=26, window_fast=12, window_sign=9)
            macd_line = round(float(macd_ind.macd().iloc[-1]), 3)
            macd_sig  = round(float(macd_ind.macd_signal().iloc[-1]), 3)
            macd_hist = round(float(macd_ind.macd_diff().iloc[-1]), 3)
            macd_prev_hist = float(macd_ind.macd_diff().iloc[-2])
            if macd_hist > 0 and macd_prev_hist <= 0:
                macd_cross = "BULLISH CROSSOVER"
            elif macd_hist < 0 and macd_prev_hist >= 0:
                macd_cross = "BEARISH CROSSOVER"
            elif macd_hist > 0:
                macd_cross = "ABOVE SIGNAL (bullish)"
            else:
                macd_cross = "BELOW SIGNAL (bearish)"

            # --- Moving Averages ---
            sma50  = round(float(SMAIndicator(close, window=50).sma_indicator().iloc[-1]), 2)
            sma200 = round(float(SMAIndicator(close, window=200).sma_indicator().iloc[-1]), 2)
            price  = round(float(close.iloc[-1]), 2)

            prev_sma50  = float(SMAIndicator(close, window=50).sma_indicator().iloc[-2])
            prev_sma200 = float(SMAIndicator(close, window=200).sma_indicator().iloc[-2])

            if prev_sma50 <= prev_sma200 and sma50 > sma200:
                ma_cross = "GOLDEN CROSS (bullish)"
            elif prev_sma50 >= prev_sma200 and sma50 < sma200:
                ma_cross = "DEATH CROSS (bearish)"
            elif sma50 > sma200:
                ma_cross = "50 > 200 (bullish trend)"
            else:
                ma_cross = "50 < 200 (bearish trend)"

            pct_above_50  = round((price - sma50)  / sma50  * 100, 2)
            pct_above_200 = round((price - sma200) / sma200 * 100, 2)

            # --- Bollinger Bands (20, 2) ---
            bb = BollingerBands(close, window=20, window_dev=2)
            bb_upper = round(float(bb.bollinger_hband().iloc[-1]), 2)
            bb_mid   = round(float(bb.bollinger_mavg().iloc[-1]), 2)
            bb_lower = round(float(bb.bollinger_lband().iloc[-1]), 2)
            bb_width = round(float(bb.bollinger_wband().iloc[-1]), 3)

            if price >= bb_upper:
                bb_position = "AT/ABOVE UPPER BAND (extended)"
            elif price <= bb_lower:
                bb_position = "AT/BELOW LOWER BAND (oversold)"
            elif price > bb_mid:
                bb_position = "UPPER HALF (momentum)"
            else:
                bb_position = "LOWER HALF (weak)"

            # --- Overall Signal ---
            bull_signals = 0
            bear_signals = 0
            if rsi_signal == "OVERSOLD":   bull_signals += 1
            if rsi_signal == "OVERBOUGHT": bear_signals += 1
            if "bullish" in macd_cross.lower(): bull_signals += 1
            if "bearish" in macd_cross.lower(): bear_signals += 1
            if "bullish" in ma_cross.lower():   bull_signals += 1
            if "bearish" in ma_cross.lower():   bear_signals += 1

            if bull_signals >= 2:
                overall = "BULLISH"
            elif bear_signals >= 2:
                overall = "BEARISH"
            else:
                overall = "NEUTRAL / MIXED"

            results[symbol] = {
                "price": price,
                "rsi_14": rsi_val,
                "rsi_signal": rsi_signal,
                "macd_line": macd_line,
                "macd_signal": macd_sig,
                "macd_histogram": macd_hist,
                "macd_status": macd_cross,
                "sma_50": sma50,
                "sma_200": sma200,
                "pct_above_sma50": pct_above_50,
                "pct_above_sma200": pct_above_200,
                "ma_cross_status": ma_cross,
                "bb_upper": bb_upper,
                "bb_mid": bb_mid,
                "bb_lower": bb_lower,
                "bb_width": bb_width,
                "bb_position": bb_position,
                "overall_signal": overall,
            }
        except Exception as e:
            results[symbol] = {"error": str(e)}
    return results


def get_vix() -> dict:
    """Fetch the VIX (fear index) current level and interpret it."""
    try:
        t = yf.Ticker("^VIX")
        hist = t.history(period="5d")
        if hist.empty:
            return {"error": "No VIX data"}
        vix = round(float(hist["Close"].iloc[-1]), 2)
        prev = round(float(hist["Close"].iloc[-2]), 2)
        change = round(vix - prev, 2)
        if vix < 15:
            regime = "LOW FEAR — complacent market"
        elif vix < 20:
            regime = "CALM — normal volatility"
        elif vix < 30:
            regime = "ELEVATED — moderate fear"
        else:
            regime = "HIGH FEAR — risk-off / panic"
        return {"vix": vix, "prev_vix": prev, "change": change, "regime": regime}
    except Exception as e:
        return {"error": str(e)}


# Tool schemas for Claude API
TECHNICAL_TOOL_SCHEMAS = [
    {
        "name": "get_technical_signals",
        "description": (
            "Compute RSI(14), MACD(12/26/9), 50/200-day SMA with golden/death cross detection, "
            "Bollinger Bands(20,2), and an overall BULLISH/BEARISH/NEUTRAL signal for a list of tickers."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "tickers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of ticker symbols e.g. ['AAPL', 'SPY']",
                }
            },
            "required": ["tickers"],
        },
    },
    {
        "name": "get_vix",
        "description": "Fetch the current VIX (CBOE Volatility Index) level and interpret the market fear regime.",
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
]

TECHNICAL_TOOL_MAP = {
    "get_technical_signals": get_technical_signals,
    "get_vix": get_vix,
}
