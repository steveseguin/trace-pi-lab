"""Standard OpenAI text rates, https://developers.openai.com/api/docs/pricing.

A dollar per million tokens is 1,000 nanodollars per token. Use integers until
presentation. Pi separates fresh input, cache reads, cache writes and output.
"""

AS_OF = "2026-12-21"
# Fresh input, cache read, 30-minute write, output. Older profiles have no
# separate write price. Decline to guess if one reports a cache write.
RATES = {
    "gpt-4o-mini-2024-07-18": (150, 75, None, 600),
    "gpt-4.1-mini-2025-04-14": (400, 100, None, 1600),
    "gpt-5.4-nano-2026-03-17": (200, 20, None, 1250),
    "gpt-5.6-luna": (200, 20, 250, 1200),
    "gpt-6-luna": (100, 10, 125, 500),
    "gpt-6.1-terra": (1000, 50, 1250, 5000),
}


def estimate(model, metrics):
    """Return estimated nanodollars for a single text request, or unknown."""
    if model not in RATES:
        return None
    counts = [
        metrics.get(k)
        for k in ("inputTokens", "cached", "cacheWriteTokens", "outputTokens")
    ]
    if (
        any(type(n) is not int or n < 0 for n in counts)
        or not sum(counts)
        or sum(counts) != metrics.get("tokens")
    ):
        return None
    fresh, read, write, output = RATES[model]
    if write is None and counts[2]:
        return None
    inputs = counts[0] * fresh + counts[1] * read + counts[2] * (write or 0)
    completion = counts[3] * output
    if write and sum(counts[:3]) > 272000:
        return 2 * inputs + 3 * completion // 2
    return inputs + completion


def recorded(profile, metrics):
    """Keep the rate used at capture. Project older meters without changing the ledger."""
    if profile.get("provider") != "openai":
        return None
    if "pricingAsOf" in metrics:
        return metrics.get("estimatedNanoUsd")
    return estimate(profile.get("model"), metrics)
