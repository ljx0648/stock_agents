import json
import requests
import yfinance as yf
from datetime import datetime


def get_fear_and_greed():
    try:
        url = "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        current = data.get("fear_and_greed", {})
        score = round(float(current.get("score", 0)), 1)
        rating = current.get("rating", "unknown").upper()
        history = data.get("fear_and_greed_historical", {}).get("data", [])
        week_ago_score = None
        if len(history) >= 7:
            week_ago_score = round(float(history[-7].get("y", history[-7].get("score", 0))), 1)
        change = round(score - week_ago_score, 1) if week_ago_score else None
        interp = (
            "Extreme greed -- contrarian sell signal" if score >= 75 else
            "Greed -- investors comfortable with risk" if score >= 55 else
            "Neutral" if score >= 45 else
            "Fear -- investors cautious" if score >= 25 else
            "Extreme fear -- contrarian buy signal"
        )
        return {"score": score, "rating": rating, "week_ago_score": week_ago_score,
                "change_vs_week_ago": change, "interpretation": interp}
    except Exception as e:
        return {"error": str(e)}


def get_short_interest(tickers):
    results = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            info = t.info
            short_pct = info.get("shortPercentOfFloat")
            short_ratio = info.get("shortRatio")
            shares_short = info.get("sharesShort")
            float_shares = info.get("floatShares")
            short_pct_display = round(short_pct * 100, 2) if short_pct is not None else None
            if short_pct_display and short_pct_display > 20:
                signal = "VERY HIGH -- squeeze risk"
            elif short_pct_display and short_pct_display > 10:
                signal = "HIGH -- notable bearish bet"
            elif short_pct_display and short_pct_display > 5:
                signal = "MODERATE"
            else:
                signal = "LOW"
            results[symbol] = {
                "short_pct_of_float": short_pct_display,
                "short_ratio_days_to_cover": round(short_ratio, 1) if short_ratio else None,
                "shares_short_M": round(shares_short / 1e6, 2) if shares_short else None,
                "float_M": round(float_shares / 1e6, 2) if float_shares else None,
                "short_signal": signal,
            }
        except Exception as e:
            results[symbol] = {"error": str(e)}
    return results


def get_analyst_ratings(tickers):
    results = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            info = t.info
            price = info.get("currentPrice") or info.get("regularMarketPrice")
            target = info.get("targetMeanPrice")
            target_high = info.get("targetHighPrice")
            target_low = info.get("targetLowPrice")
            n_analysts = info.get("numberOfAnalystOpinions")
            recommend = info.get("recommendationMean")
            recommend_key = info.get("recommendationKey", "").replace("_", " ").upper()
            upside = round((target - price) / price * 100, 1) if target and price else None
            if recommend:
                r = float(recommend)
                if r <= 1.5: rec_label = "STRONG BUY"
                elif r <= 2.5: rec_label = "BUY"
                elif r <= 3.5: rec_label = "HOLD"
                elif r <= 4.5: rec_label = "UNDERPERFORM"
                else: rec_label = "SELL"
            else:
                rec_label = recommend_key or "N/A"
            recent_changes = []
            try:
                recs = t.recommendations
                if recs is not None and not recs.empty:
                    for _, row in recs.head(5).iterrows():
                        recent_changes.append({
                            "firm": str(row.get("Firm", "")),
                            "action": str(row.get("Action", row.get("action", ""))),
                            "from": str(row.get("From Grade", row.get("fromGrade", ""))),
                            "to": str(row.get("To Grade", row.get("toGrade", ""))),
                            "date": str(row.name)[:10] if hasattr(row, "name") else "",
                        })
            except Exception:
                pass
            results[symbol] = {
                "current_price": round(price, 2) if price else None,
                "consensus": rec_label,
                "consensus_score": round(recommend, 2) if recommend else None,
                "price_target_mean": round(target, 2) if target else None,
                "price_target_high": round(target_high, 2) if target_high else None,
                "price_target_low": round(target_low, 2) if target_low else None,
                "upside_pct": upside,
                "num_analysts": n_analysts,
                "recent_changes": recent_changes,
            }
        except Exception as e:
            results[symbol] = {"error": str(e)}
    return results


def _score_headlines_with_claude(ticker_headlines):
    from config import ANTHROPIC_API_KEY, ANTHROPIC_MODEL
    from anthropic_client import AnthropicClient
    import os

    lines = []
    for symbol, items in ticker_headlines.items():
        for i, item in enumerate(items):
            lines.append(symbol + "[" + str(i) + "]: " + item["headline"])

    if not lines:
        return {}

    prompt = (
        "You are a financial news sentiment analyst. "
        "For each headline below, reply with exactly one word: POSITIVE, NEGATIVE, or NEUTRAL. "
        "Consider sentiment from a stock investor perspective -- "
        "earnings beats/upgrades/buybacks=POSITIVE; misses/lawsuits/downgrades=NEGATIVE. "
        "Reply format: TICKER[INDEX]: LABEL\n\nHeadlines:\n" + "\n".join(lines)
    )

    try:
        api_key = ANTHROPIC_API_KEY or os.getenv("ANTHROPIC_API_KEY", "")
        client = AnthropicClient(api_key=api_key)
        resp = client.create_message(
            model=ANTHROPIC_MODEL,
            max_tokens=512,
            system="You are a financial news sentiment classifier. Reply only in the requested format.",
            messages=[{"role": "user", "content": prompt}],
        )
        raw = "\n".join(b["text"] for b in resp.get("content", []) if b["type"] == "text")
        scores = {}
        for line in raw.strip().splitlines():
            line = line.strip()
            if not line or ":" not in line:
                continue
            key, label = line.rsplit(":", 1)
            label = label.strip().upper()
            if label not in ("POSITIVE", "NEGATIVE", "NEUTRAL"):
                continue
            if "[" in key and "]" in key:
                sym = key[:key.index("[")]
                idx = int(key[key.index("[") + 1:key.index("]")])
                scores.setdefault(sym, {})[idx] = label
        return scores
    except Exception:
        return {}


def get_news_sentiment(tickers):
    ticker_headlines = {}
    ticker_news_meta = {}
    for symbol in tickers:
        try:
            t = yf.Ticker(symbol)
            news = t.news or []
            items = []
            for item in news[:8]:
                content = item.get("content", {})
                title = content.get("title") or item.get("title", "")
                pub = content.get("pubDate") or item.get("providerPublishTime", "")
                if isinstance(pub, int):
                    pub = datetime.fromtimestamp(pub).strftime("%Y-%m-%d")
                if title:
                    items.append({"headline": title, "date": str(pub)})
            ticker_headlines[symbol] = items
            ticker_news_meta[symbol] = items
        except Exception:
            ticker_news_meta[symbol] = []

    claude_scores = _score_headlines_with_claude(ticker_headlines)

    results = {}
    for symbol in tickers:
        items = ticker_news_meta.get(symbol, [])
        if not items:
            results[symbol] = {"headlines": [], "avg_sentiment": None, "overall": "NO DATA"}
            continue
        ticker_scores = claude_scores.get(symbol, {})
        scored = []
        for i, item in enumerate(items):
            label = ticker_scores.get(i, "NEUTRAL")
            scored.append({"headline": item["headline"], "date": item["date"], "label": label})
        pos = sum(1 for s in scored if s["label"] == "POSITIVE")
        neg = sum(1 for s in scored if s["label"] == "NEGATIVE")
        neu = sum(1 for s in scored if s["label"] == "NEUTRAL")
        avg_polarity = round((pos * 1.0 + neg * -1.0) / len(scored), 3) if scored else 0
        if pos > neg and pos > neu:
            overall = "POSITIVE"
        elif neg > pos and neg > neu:
            overall = "NEGATIVE"
        else:
            overall = "NEUTRAL"
        results[symbol] = {
            "headlines": scored, "avg_sentiment": avg_polarity, "overall": overall,
            "positive_count": pos, "negative_count": neg, "neutral_count": neu,
        }
    return results


SENTIMENT_TOOL_SCHEMAS = [
    {
        "name": "get_fear_and_greed",
        "description": "Fetch the CNN Fear & Greed Index (0-100). Returns score, rating, week-ago comparison, and contrarian interpretation.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_short_interest",
        "description": "Fetch short interest as % of float and days-to-cover per ticker. High short interest (>10%) signals bearish positioning or squeeze risk.",
        "input_schema": {
            "type": "object",
            "properties": {"tickers": {"type": "array", "items": {"type": "string"}}},
            "required": ["tickers"],
        },
    },
    {
        "name": "get_analyst_ratings",
        "description": "Fetch Wall Street consensus rating, mean price target with % upside/downside, and last 5 rating changes per ticker.",
        "input_schema": {
            "type": "object",
            "properties": {"tickers": {"type": "array", "items": {"type": "string"}}},
            "required": ["tickers"],
        },
    },
    {
        "name": "get_news_sentiment",
        "description": "Fetch recent headlines per ticker and score sentiment using Claude (finance-aware). Returns POSITIVE/NEUTRAL/NEGATIVE label per ticker.",
        "input_schema": {
            "type": "object",
            "properties": {"tickers": {"type": "array", "items": {"type": "string"}}},
            "required": ["tickers"],
        },
    },
]

SENTIMENT_TOOL_MAP = {
    "get_fear_and_greed":  get_fear_and_greed,
    "get_short_interest":  get_short_interest,
    "get_analyst_ratings": get_analyst_ratings,
    "get_news_sentiment":  get_news_sentiment,
}
