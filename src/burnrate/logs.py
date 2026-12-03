"""Read per-request token usage from Claude Code session logs (~/.claude/projects)."""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class Record:
    ts: datetime
    model: str
    tokens: dict  # input, output, write_5m, write_1h, read


def read_logs(root: Path) -> list[Record]:
    """All assistant responses under root, one per API request, oldest first."""
    seen, out = set(), []
    for path in sorted(Path(root).rglob("*.jsonl")):
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                try:
                    d = json.loads(raw)
                    msg = d["message"]
                    u, model = msg["usage"], msg["model"]
                    ts = datetime.fromisoformat(d["timestamp"])
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
                if d.get("type") != "assistant" or model.startswith("<"):
                    continue
                # Streaming writes one line per content block and resumed sessions copy
                # history, so the same response appears many times.
                key = (msg.get("id"), d.get("requestId"))
                if key in seen:
                    continue
                seen.add(key)
                written = u.get("cache_creation_input_tokens") or 0
                ttl = u.get("cache_creation") or {}
                w1h = ttl.get("ephemeral_1h_input_tokens") or 0
                out.append(
                    Record(
                        ts,
                        model,
                        {
                            "input": u.get("input_tokens") or 0,
                            "output": u.get("output_tokens") or 0,
                            "write_5m": ttl.get("ephemeral_5m_input_tokens", written - w1h),
                            "write_1h": w1h,
                            "read": u.get("cache_read_input_tokens") or 0,
                        },
                    )
                )
    return sorted(out, key=lambda r: r.ts)
