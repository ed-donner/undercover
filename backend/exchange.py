"""Euros for costs billed in US dollars, at the European Central Bank's daily rate."""

import re
from datetime import date

import httpx

ECB_DAILY = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
USD = re.compile(r"currency='USD' rate='([0-9.]+)'")
RATES: dict[str, float] = {}


def fetch() -> str:
    """Fetch the ECB's daily reference rates, which are quoted against the euro."""
    return httpx.get(ECB_DAILY, timeout=10).raise_for_status().text


def usd_per_eur() -> float | None:
    """Return how many US dollars a euro buys today, or None if the ECB is unreachable.

    The rate is fetched once a day. A cost recorded without a rate stays in dollars.
    """
    today = date.today().isoformat()
    if today not in RATES:
        try:
            match = USD.search(fetch())
        except httpx.HTTPError:
            return None
        if match is None:
            return None
        RATES[today] = float(match.group(1))
    return RATES[today]
