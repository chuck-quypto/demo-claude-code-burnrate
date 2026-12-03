"""Anthropic API list prices, USD per million tokens.

Source: https://platform.claude.com/docs/en/about-claude/pricing (copied 2026-12-03).
Edit this table when prices change. Columns: input, 5m cache write, 1h cache write,
cache read, output.
"""

PRICES = {
    "claude-fable-5-2": (8, 10, 16, 0.20, 40),
    "claude-mythos-5-2": (8, 10, 16, 0.20, 40),
    "claude-fable-5-1": (10, 12.5, 20, 0.25, 50),
    "claude-fable-5": (10, 12.5, 20, 1, 50),
    "claude-opus-5-5": (4, 5, 8, 0.20, 20),
    "claude-opus-5": (5, 6.25, 10, 0.50, 25),
    "claude-opus-4": (5, 6.25, 10, 0.50, 25),  # 4.5 to 4.8
    "claude-sonnet-5-5": (2, 2.5, 4, 0.10, 10),
    "claude-sonnet-5": (2, 2.5, 4, 0.20, 10),
    "claude-sonnet-4": (3, 3.75, 6, 0.30, 15),
    "claude-haiku-5-5": (0.10, 0.125, 0.20, 0.01, 0.50),
    "claude-haiku-4-5": (1, 1.25, 2, 0.10, 5),
}
HAIKU_55_LONG = (0.50, 0.625, 1, 0.05, 2.50)  # prompts over 100,000 tokens
CATEGORIES = ("input", "output", "cache_write", "cache_read")


def cost(model: str, tokens: dict) -> dict | None:
    """Dollar cost of one request split by token type, or None for an unknown model."""
    key = max((k for k in PRICES if model.startswith(k)), key=len, default=None)
    if key is None:
        return None
    p = PRICES[key]
    prompt = tokens["input"] + tokens["write_5m"] + tokens["write_1h"] + tokens["read"]
    if key == "claude-haiku-5-5" and prompt > 100_000:
        p = HAIKU_55_LONG
    return {
        "input": tokens["input"] * p[0] / 1e6,
        "output": tokens["output"] * p[4] / 1e6,
        "cache_write": (tokens["write_5m"] * p[1] + tokens["write_1h"] * p[2]) / 1e6,
        "cache_read": tokens["read"] * p[3] / 1e6,
    }
