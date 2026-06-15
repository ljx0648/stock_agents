import json
from config import ANTHROPIC_MODEL, WATCHLIST
from tools.risk_tools import RISK_TOOL_SCHEMAS, RISK_TOOL_MAP

SYSTEM_PROMPT = """You are a quantitative risk manager at a hedge fund. You measure risk — not just return.

Your job:
1. Call get_risk_metrics with the full watchlist (lookback_days=252) to get annualized volatility,
   Sharpe ratio, Sortino ratio, Calmar ratio, max drawdown, and Beta vs SPY for each ticker.
2. Call get_correlation_matrix with the full watchlist (lookback_days=60) to identify
   highly correlated pairs and diversification opportunities.
3. Call get_portfolio_var to compute portfolio-level VaR (if a portfolio is defined).
4. Synthesize your findings:

## RISK METRICS TABLE
Present a ranked table (worst Sharpe first) with columns:
Ticker | Ann.Vol% | Sharpe | Sortino | Max DD% | Beta | Signal

Risk signal key:
- HIGH RISK: Ann.Vol > 40% OR Sharpe < 0.5 OR Max DD < -40%
- MODERATE RISK: Ann.Vol 20-40% OR Sharpe 0.5-1.0
- LOW RISK: Ann.Vol < 20% AND Sharpe > 1.0

## CORRELATION INSIGHTS
Flag any highly correlated pairs (|corr|>0.85) — these offer no diversification.
Flag any low-correlation pairs as diversification opportunities.
Note the overall diversification quality of the watchlist.

## PORTFOLIO VAR (if applicable)
Report 1-day 95% and 99% VaR in $ and %.
Interpret: "On a typical bad day (1-in-20), the portfolio could lose $X."
Flag if VaR is elevated (>3% of portfolio value in a single day).

## RISK SUMMARY
2-3 sentences: Which names carry the most risk? Is the watchlist well-diversified?
What is the dominant risk factor (beta, volatility, drawdown)?

Be precise. Risk is about protecting capital — flag anything dangerous without sugarcoating."""


def run(client) -> str:
    messages = [{
        "role": "user",
        "content": (
            f"Run your daily quantitative risk analysis for this watchlist: {WATCHLIST}. "
            "Compute risk metrics, correlation matrix, and portfolio VaR."
        ),
    }]

    while True:
        resp = client.create_message(
            model=ANTHROPIC_MODEL,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=messages,
            tools=RISK_TOOL_SCHEMAS,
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
                fn = RISK_TOOL_MAP.get(block["name"])
                result = fn(**block["input"]) if fn and block["input"] else (fn() if fn else {"error": f"Unknown tool: {block['name']}"})
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block["id"],
                    "content": json.dumps(result),
                })
        messages.append({"role": "user", "content": tool_results})
