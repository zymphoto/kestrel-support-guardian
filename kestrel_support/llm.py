"""Thin OpenAI-compatible client wrapper with retries."""
import time
from openai import OpenAI
from .config import SETTINGS

_client = None


def client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=SETTINGS.llm_base_url, api_key=SETTINGS.llm_api_key,
                         timeout=SETTINGS.llm_timeout_s, max_retries=2)
    return _client


def chat(messages, tools=None, temperature=None, max_completion_tokens=None, retries=3):
    kwargs = dict(model=SETTINGS.llm_model, messages=messages,
                  temperature=SETTINGS.llm_temperature if temperature is None else temperature,
                  max_completion_tokens=max_completion_tokens or SETTINGS.llm_max_completion_tokens)
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    last = None
    for attempt in range(retries):
        try:
            return client().chat.completions.create(**kwargs)
        except Exception as exc:  # network / 5xx / rate limit
            last = exc
            time.sleep(2 * (attempt + 1))
    raise last
