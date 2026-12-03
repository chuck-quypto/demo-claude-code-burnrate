"""Synthetic logs and readings for `burnrate demo`. Not real usage data.

Fourteen days of steady work on one model. On 2026-11-28 cache writes spike (client-side
burn: cost and weekly % rise together). From 2026-12-01 the same spend drains the weekly
limit faster: $20 per 1% becomes $12 per 1%, the size of drop one user reported.
"""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .prices import cost

START = datetime(2026, 11, 20, tzinfo=UTC)


def write(root: Path) -> None:
    proj = Path(root) / "projects" / "sample-project"
    proj.mkdir(parents=True, exist_ok=True)
    lines, readings, pct = [], [], 0.0
    for n in range(14):
        day = START + timedelta(days=n)
        if n % 7 == 0:
            pct = 0.0
        resets = int((START + timedelta(days=7 * (n // 7 + 1))).timestamp())
        spike = day.date().isoformat() == "2026-11-28"
        usd_per_pct = 12.0 if day >= datetime(2026, 12, 1, tzinfo=UTC) else 20.0
        for i in range(40):
            ts = day + timedelta(hours=9, minutes=15 * i)
            wobble = 1 + ((n * 40 + i) % 5 - 2) / 20
            u = {
                "input_tokens": int(50_000 * wobble),
                "output_tokens": int(60_000 * wobble),
                "cache_creation_input_tokens": 900_000 if spike else 150_000,
                "cache_read_input_tokens": int(9_000_000 * wobble),
            }
            u["cache_creation"] = {
                "ephemeral_5m_input_tokens": 0,
                "ephemeral_1h_input_tokens": u["cache_creation_input_tokens"],
            }
            stamp = ts.strftime("%Y-%m-%dT%H:%M:%S.000Z")
            lines.append(
                json.dumps(
                    {
                        "type": "assistant",
                        "timestamp": stamp,
                        "requestId": f"req_{n}_{i}",
                        "message": {"id": f"msg_{n}_{i}", "model": "claude-opus-5-5", "usage": u},
                    }
                )
            )
            c = cost(
                "claude-opus-5-5",
                {
                    "input": u["input_tokens"],
                    "output": u["output_tokens"],
                    "write_5m": 0,
                    "write_1h": u["cache_creation_input_tokens"],
                    "read": u["cache_read_input_tokens"],
                },
            )
            if i == 0:
                readings.append(f"{stamp},{pct:.1f},{resets}")
            pct += sum(c.values()) / usd_per_pct
            readings.append(f"{(ts + timedelta(minutes=5)).isoformat()},{pct:.1f},{resets}")
    (proj / "session.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (Path(root) / "readings.csv").write_text("\n".join(readings) + "\n", encoding="utf-8")
