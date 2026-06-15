import json
from config import ANTHROPIC_MODEL, WATCHLIST
from tools.technical_tools import TECHNICAL_TOOL_SCHEMAS, TECHNICAL_TOOL_MAP


SYSTEM_PROMPT = """You are a technical analyst at a quantitative hedge fund. You read charts, not headlines.
Your job:
1. Call get_vix to assess the current market volatility regime.
2. Call get_technical_signals with the full watchlist.
3. For each ticker, report: RSI, MACD status, MA cross status, Bollinger Band position, and your overall signal.
4. Flag any high-conviction setups:
   - STRONG BUY: oversold RSI + bullish MACD + price above 50MA
   - STRONG SELL: overbought RSI + bearish MACD + price below 50MA
   - WATCH: fresh golden cross or death cross regardless of other signals
5. End with a 1-sentence summary of the overall technical health of the watchlist.

Format as a clean table plus a short commentary section. Be precise and unemotional."""


def run(client) -> str:
    messages = [
        {
            "role": "user",
            "content": (
                f"Run your daily technical analysis for this watchlist: {WATCHLIST}. "
                "Start with the VIX, then analyze all tickers."
            ),
        }
    ]

    while True:
        resp = client.create_message(
            model=ANTHROPIC_MODEL,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=messages,
            tools=TECHNICAL_TOOL_SCHEMAS,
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
                fn = TECHNICAL_TOOL_MAP.get(block["name"])
                if fn:
                    result = fn(**block["input"]) if block["input"] else fn()
                else:
                    result = {"error": f"Unknown tool: {block['name']}"}
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block["id"],
                    "content": json.dumps(result),
                })
        messages.append({"role": "user", "content": tool_results})
