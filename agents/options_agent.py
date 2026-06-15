import json
from config import ANTHROPIC_MODEL, WATCHLIST
from tools.options_tools import OPTIONS_TOOL_SCHEMAS, OPTIONS_TOOL_MAP

SYSTEM_PROMPT = """You are an options market specialist. You read derivatives flow to understand where smart money is positioning.

Your job:
1. Call get_options_sentiment for the full watchlist to get put/call ratios, IV vs HV, and sentiment per ticker.
2. Call get_unusual_options_activity for the watchlist to flag any unusual contract activity.
3. Summarize your findings:
   - A table of put/call ratios and IV status per ticker
   - Any unusual options activity with interpretation (is it a hedge? directional bet? earnings play?)
   - Overall options market sentiment: are traders buying protection (bearish) or calls (bullish)?
   - Flag any IV crush risks or elevated premium opportunities.

Be precise. Options data is noisy — only flag what's genuinely notable."""

def run(client) -> str:
    messages = [{
        "role": "user",
        "content": f"Run your daily options market analysis for this watchlist: {WATCHLIST}."
    }]

    while True:
        resp = client.create_message(
            model=ANTHROPIC_MODEL, max_tokens=2048,
            system=SYSTEM_PROMPT, messages=messages,
            tools=OPTIONS_TOOL_SCHEMAS,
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
                fn = OPTIONS_TOOL_MAP.get(block["name"])
                result = fn(**block["input"]) if fn and block["input"] else (fn() if fn else {"error": f"Unknown tool: {block['name']}"})
                tool_results.append({"type": "tool_result", "tool_use_id": block["id"], "content": json.dumps(result)})
        messages.append({"role": "user", "content": tool_results})
