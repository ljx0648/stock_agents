"""
Minimal Anthropic API client using requests.
Replaces the anthropic SDK to avoid Python 3.8 / httpx compatibility issues.
"""
import json
import requests

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"


class AnthropicClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({
            "x-api-key": api_key,
            "anthropic-version": ANTHROPIC_VERSION,
            "content-type": "application/json",
        })

    def create_message(self, model: str, max_tokens: int, system: str,
                       messages: list, tools: list = None) -> dict:
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": messages,
        }
        if tools:
            payload["tools"] = tools

        resp = self.session.post(ANTHROPIC_API_URL, json=payload, timeout=120)
        resp.raise_for_status()
        return resp.json()
