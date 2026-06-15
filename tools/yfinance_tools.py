import json
import yfinance as yf
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

_SP500_CACHE = None

def _get_sp500_tickers():
    global _SP500_CACHE
    if _SP500_CACHE is not None:
        return _SP500_CACHE
    try:
        import pandas as pd
        tables = pd.read_html(
            "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
            attrs={"id": "constituents"},
        )
        tickers = [t.replace(".", "-") for t in tables[0]["Symbol"].tolist()]
        _SP500_CACHE = tickers
        return tickers
    except Exception:
        _SP500_CACHE = [
            "AAPL","MSFT","NVDA","GOOGL","AMZN","META","TSLA","BRK-B","JPM","V",
            "UNH","XOM","JNJ","WMT","PG","MA","HD","CVX","MRK","ABBV","LLY","PEP",
            "KO","BAC","PFE","AVGO","COST","TMO","CSCO","ACN","ABT","CRM","NFLX",
            "AMD","QCOM","TXN","NEE","HON","PM","RTX","T","VZ","AMGN","SBUX","GS",
            "MS","BLK","SPGI","MDT","DE","CAT","MMM","LMT","GE","SYK","ISRG","ADP",
            "BKNG","MO","ZTS","CI","GILD","ELV","CB","AXP","USB","SCHW","PLD",
            "AMT","CCI","EQIX","SO","DUK","AEP","EXC","SRE","D","ED","XEL","PCG",
            "WM","RSG","CTAS","PAYX","ROK","EMR","ETN","PH","FAST","IDXX","A",
            "DXCM","MRNA","REGN","VRTX","BIIB","IQV","MCK","CAH","ABC","HCA",
        ]
        return _SP500_CACHE


def get_price_summary(tickers):
    results = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            hist = t.history(period="1mo")
            if hist.empty:
                results[symbol] = {"error": "No data"}
                continue
            price = round(hist["Close"].iloc[-1], 2)
            prev_close = round(hist["Close"].iloc[-2], 2) if len(hist) >= 2 else price
            week_ago = round(hist["Close"].iloc[-6], 2) if len(hist) >= 6 else prev_close
            pct_1d = round((price - prev_close) / prev_close * 100, 2)
            pct_5d = round((price - week_ago) / week_ago * 100, 2)
            avg_vol = int(hist["Volume"].iloc[:-1].mean())
            today_vol = int(hist["Volume"].iloc[-1])
            vol_ratio = round(today_vol / avg_vol, 2) if avg_vol else 0
            hist_year = t.history(period="1y")
            high_52w = round(hist_year["High"].max(), 2)
            low_52w = round(hist_year["Low"].min(), 2)
            pct_from_high = round((price - high_52w) / high_52w * 100, 2)
            results[symbol] = {
                "price": price, "pct_1d": pct_1d, "pct_5d": pct_5d,
                "volume": today_vol, "volume_vs_avg": vol_ratio,
                "52w_high": high_52w, "52w_low": low_52w,
                "pct_from_52w_high": pct_from_high,
            }
        except Exception as e:
            results[symbol] = {"error": str(e)}
    return results


def _fetch_1d_change(symbol):
    try:
        t = yf.Ticker(symbol)
        hist = t.history(period="2d")
        if len(hist) >= 2:
            pct = round(
                (hist["Close"].iloc[-1] - hist["Close"].iloc[-2]) / hist["Close"].iloc[-2] * 100, 2
            )
            return symbol, pct
    except Exception:
        pass
    return None


def _fetch_name_sector(symbol):
    """Return (symbol, longName, sector) from yfinance info."""
    try:
        info = yf.Ticker(symbol).info
        return symbol, info.get("longName", symbol), info.get("sector", "N/A")
    except Exception:
        return symbol, symbol, "N/A"


def get_market_movers():
    """Return top 10 gainers/losers across the full S&P 500 with company name and sector."""
    tickers = _get_sp500_tickers()
    movers = {}
    with ThreadPoolExecutor(max_workers=20) as executor:
        futures = {executor.submit(_fetch_1d_change, sym): sym for sym in tickers}
        for future in as_completed(futures):
            result = future.result()
            if result is not None:
                symbol, pct = result
                movers[symbol] = pct
    sorted_movers = sorted(movers.items(), key=lambda x: x[1], reverse=True)
    top_gainers_raw = sorted_movers[:10]
    top_losers_raw  = sorted_movers[-10:][::-1]
    enriched_symbols = list({sym for sym, _ in top_gainers_raw + top_losers_raw})
    name_sector = {}
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(_fetch_name_sector, sym): sym for sym in enriched_symbols}
        for future in as_completed(futures):
            sym, name, sector = future.result()
            name_sector[sym] = {"name": name, "sector": sector}
    def enrich(pairs):
        return [
            {"symbol": sym, "pct_change": pct,
             "name": name_sector.get(sym, {}).get("name", sym),
             "sector": name_sector.get(sym, {}).get("sector", "N/A")}
            for sym, pct in pairs
        ]
    return {
        "universe_size": len(movers),
        "top_gainers": enrich(top_gainers_raw),
        "top_losers":  enrich(top_losers_raw),
    }


def get_ticker_news(ticker):
    try:
        t = yf.Ticker(ticker)
        news = t.news or []
        headlines = []
        for item in news[:3]:
            content = item.get("content", {})
            title = content.get("title") or item.get("title", "")
            pub = content.get("pubDate") or item.get("providerPublishTime", "")
            if isinstance(pub, int):
                pub = datetime.fromtimestamp(pub).strftime("%Y-%m-%d")
            headlines.append({"title": title, "date": pub})
        return headlines
    except Exception as e:
        return [{"error": str(e)}]


YFINANCE_TOOL_SCHEMAS = [
    {
        "name": "get_price_summary",
        "description": "Fetch latest price, 1-day and 5-day % change, volume vs average, and 52-week high/low for a list of tickers.",
        "input_schema": {
            "type": "object",
            "properties": {"tickers": {"type": "array", "items": {"type": "string"}}},
            "required": ["tickers"],
        },
    },
    {
        "name": "get_market_movers",
        "description": "Return today's top 10 gainers and top 10 losers from the full S&P 500 (fetched live, ~500 stocks), including each company's full name and sector.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_ticker_news",
        "description": "Return up to 3 recent news headlines for a given ticker symbol.",
        "input_schema": {
            "type": "object",
            "properties": {"ticker": {"type": "string"}},
            "required": ["ticker"],
        },
    },
]

YFINANCE_TOOL_MAP = {
    "get_price_summary": get_price_summary,
    "get_market_movers": get_market_movers,
    "get_ticker_news":   get_ticker_news,
}


# ── Canadian Market Snapshot ───────────────────────────────────────────────────

CANADIAN_TICKERS = {
    "TSX Composite":         "^GSPTSE",
    "TSX Venture Exchange":  "^CDNX",
    "TSX 60 (XIU)":          "XIU.TO",
    "CAD/USD":               "CADUSD=X",
    "USD/CAD":               "USDCAD=X",
}

US_INDEX_TICKERS = {
    "S&P 500 (SPY)":    "SPY",
    "Nasdaq 100 (QQQ)": "QQQ",
    "Dow Jones (DIA)":  "DIA",
    "Russell 2000 (IWM)": "IWM",
    "VIX":              "^VIX",
}


def get_canadian_snapshot() -> dict:
    """
    Fetch current prices and 1-day % change for Canadian major indexes and FX.
    Covers TSX Composite, TSX 60 ETF, and CAD/USD rate.
    """
    results = {}
    for name, ticker in CANADIAN_TICKERS.items():
        try:
            t = yf.Ticker(ticker)
            hist = t.history(period="5d")
            if hist.empty or len(hist) < 2:
                results[name] = {"error": "No data"}
                continue
            price = round(float(hist["Close"].iloc[-1]), 4)
            prev  = round(float(hist["Close"].iloc[-2]), 4)
            pct_1d = round((price - prev) / prev * 100, 2) if prev else 0
            results[name] = {"price": price, "pct_1d": pct_1d, "ticker": ticker}
        except Exception as e:
            results[name] = {"error": str(e)}
    return results


def get_us_index_snapshot() -> dict:
    """
    Fetch current levels and 1-day % change for major US indexes:
    S&P 500, Nasdaq 100, Dow Jones, Russell 2000, and VIX.
    """
    results = {}
    for name, ticker in US_INDEX_TICKERS.items():
        try:
            t = yf.Ticker(ticker)
            hist = t.history(period="5d")
            if hist.empty or len(hist) < 2:
                results[name] = {"error": "No data"}
                continue
            price = round(float(hist["Close"].iloc[-1]), 2)
            prev  = round(float(hist["Close"].iloc[-2]), 2)
            pct_1d = round((price - prev) / prev * 100, 2) if prev else 0
            results[name] = {"price": price, "pct_1d": pct_1d, "ticker": ticker}
        except Exception as e:
            results[name] = {"error": str(e)}
    return results


YFINANCE_TOOL_SCHEMAS += [
    {
        "name": "get_canadian_snapshot",
        "description": (
            "Fetch current prices and 1-day % change for Canadian major market indexes: "
            "TSX Composite, TSX Venture Exchange, TSX 60 ETF (XIU), and CAD/USD exchange rate."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_us_index_snapshot",
        "description": (
            "Fetch current levels and 1-day % change for major US indexes: "
            "S&P 500 (SPY), Nasdaq 100 (QQQ), Dow Jones (DIA), Russell 2000 (IWM), and VIX."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
]

YFINANCE_TOOL_MAP["get_canadian_snapshot"] = get_canadian_snapshot
YFINANCE_TOOL_MAP["get_us_index_snapshot"] = get_us_index_snapshot
