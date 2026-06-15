import json
from config import ANTHROPIC_MODEL, WATCHLIST
from tools.sentiment_tools import SENTIMENT_TOOL_SCHEMAS, SENTIMENT_TOOL_MAP

SYSTEM_PROMPT = """You are a market sentiment and alternative data analyst.
You read what the crowd is feeling and what Wall Street professionals are saying.

Your job:
1. Call get_fear_and_greed to get the CNN Fear & Greed Index reading.
2. Call get_short_interest for the watchlist — flag any heavily shorted names.
3. Call get_analyst_ratings for the watchlist — note large upside/downside vs current price and recent upgrades/downgrades.
4. Call get_news_sentiment for the watchlist — identify which names have the most negative or positive news flow.
5. Synthesize:
   - Overall market sentiment reading (Fear & Greed + news tone combined)
   - Short squeeze candidates (high short interest + positive price momentum)
   - Analyst vs market divergence (e.g. high upside target but stock falling = potential catalyst setup OR analysts behind the curve)
   - News sentiment vs price action divergence (positive news but selling off = distribution; negative news but holding up = accumulation)

Be contrarian where appropriate — extreme readings often signal reversals."""

def run(client) -> str:
    messages = [{
        "role": "user",
        "content": f"Run your daily sentiment and alternative data analysis for: {WATCHLIST}."
    }]

    while True:
        resp = client.create_message(
            model=ANTHROPIC_MODEL, max_tokens=2048,
            system=SYSTEM_PROMPT, messages=messages,
            tools=SENTIMENT_TOOL_SCHEMAS,
        )
        stop_reason = resp.get("stop_reason")
        content = resp.get("content", [])
        text_blocks = [b["text"] for b in content if b["type"] == "text"]

        if stop_reason == "end_turn":
            return "\n".join(text_blocks)

        if stop_reason != "tool_use":
            return "\n".join(text_blocks)

        messages.append({"role": "assistant", "content": content})
        tool_results = []
        for block in content:
            if block["type"] == "tool_use":
                fn = SENTIMENT_TOOL_MAP.get(block["name"])
                result = fn(**block["input"]) if fn and block["input"] else (fn() if fn else {"error": f"Unknown tool: {block['name']}"})
                tool_results.append({"type": "tool_result", "tool_use_id": block["id"], "content": json.dumps(result)})
        messages.append({"role": "user", "content": tool_results})
