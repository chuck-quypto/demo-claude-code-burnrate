"""Join API-rate cost with weekly-limit readings: dollars per 1% of the weekly limit."""

import csv
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from itertools import pairwise
from pathlib import Path
from statistics import median

from .prices import CATEGORIES, cost

MIN_PCT = 1.0  # a day needs at least this much weekly-% movement to get a ratio
MIN_HISTORY = 3  # days of baseline before anything is flagged
SHIFT_DROP = 0.25  # flag when $ per 1% falls this far below the prior median
SPIKE_RATIO = 1.5  # flag when the cache-write share of cost is this many times the median


@dataclass
class Reading:
    ts: datetime
    pct: float
    resets_at: int | None = None


@dataclass
class Day:
    day: date
    cost: dict = field(default_factory=lambda: dict.fromkeys(CATEGORIES, 0.0))
    covered: float = 0.0  # dollars that fall between two usable readings
    pct: float = 0.0  # weekly-% consumed between those readings

    @property
    def total(self) -> float:
        return sum(self.cost.values())

    @property
    def usd_per_pct(self) -> float | None:
        return self.covered / self.pct if self.pct >= MIN_PCT else None

    @property
    def write_share(self) -> float:
        return self.cost["cache_write"] / self.total if self.total else 0.0


@dataclass
class Flag:
    day: date
    kind: str  # metering-shift | cache-write-spike
    text: str


def load_readings(path: Path) -> list[Reading]:
    """CSV rows of: ISO timestamp, weekly % used, optional window reset (epoch seconds)."""
    out = []
    if Path(path).exists():
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                try:
                    ts = datetime.fromisoformat(row[0])
                    resets = int(row[2]) if len(row) > 2 and row[2] else None
                    out.append(Reading(ts.astimezone(UTC), float(row[1]), resets))
                except (ValueError, IndexError):
                    continue  # header or junk
    return sorted(out, key=lambda r: r.ts)


def daily(records, readings) -> list[Day]:
    """Per UTC day: cost by token type, and cost / weekly-% between consecutive readings."""
    days: dict[date, Day] = {}
    times, running, total = [], [0.0], 0.0
    for r in records:
        c = cost(r.model, r.tokens)
        if c is None:
            continue
        d = days.setdefault(r.ts.astimezone(UTC).date(), Day(r.ts.astimezone(UTC).date()))
        for k in CATEGORIES:
            d.cost[k] += c[k]
        total += sum(c.values())
        times.append(r.ts)
        running.append(total)
    for a, b in pairwise(readings):
        same_window = a.resets_at is None or b.resets_at is None or a.resets_at == b.resets_at
        if not same_window or b.pct < a.pct:
            continue  # the weekly window reset in between
        d = days.setdefault(b.ts.date(), Day(b.ts.date()))
        d.pct += b.pct - a.pct
        d.covered += running[bisect_right(times, b.ts)] - running[bisect_right(times, a.ts)]
    return [days[k] for k in sorted(days)]


def flags(days: list[Day]) -> list[Flag]:
    out = []
    for i, d in enumerate(days):
        prior = days[max(0, i - 7) : i]
        ratios = [p.usd_per_pct for p in prior if p.usd_per_pct is not None]
        if d.usd_per_pct is not None and len(ratios) >= MIN_HISTORY:
            base = median(ratios)
            if d.usd_per_pct < base * (1 - SHIFT_DROP):
                out.append(
                    Flag(
                        d.day,
                        "metering-shift",
                        (
                            f"possible metering shift: ${d.usd_per_pct:.2f} per 1% vs ${base:.2f} "
                            f"baseline ({d.usd_per_pct / base - 1:+.0%}); same spend drains faster"
                        ),
                    )
                )
        shares = [p.write_share for p in prior if p.total]
        if len(shares) >= MIN_HISTORY and d.cost["cache_write"] >= 1:
            base = median(shares)
            if base and d.write_share >= base * SPIKE_RATIO:
                out.append(
                    Flag(
                        d.day,
                        "cache-write-spike",
                        (
                            f"cache-write spike: {d.write_share:.0%} of cost vs {base:.0%} baseline; "
                            "look for model switches, resumed sessions or subagent fan-out"
                        ),
                    )
                )
    return out
