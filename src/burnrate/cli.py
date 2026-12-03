"""burnrate: price Claude Code logs at API rates, track dollars per 1% of the weekly limit."""

import argparse
import json
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import baseline, logs, prices, report, sample

READINGS = Path.home() / ".burnrate" / "readings.csv"
LOGS = Path.home() / ".claude" / "projects"


def append_reading(path: Path, pct: float, resets_at=None) -> bool:
    """Append a reading unless it repeats the last one. Returns True when written."""
    last = (baseline.load_readings(path) or [None])[-1]
    if last and last.pct == pct and last.resets_at == resets_at:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"{now},{pct},{'' if resets_at is None else resets_at}\n")
    return True


def statusline(stdin_text: str, path: Path) -> str:
    """Claude Code status line command: log the 7-day limit reading, print one line."""
    try:
        week = json.loads(stdin_text)["rate_limits"]["seven_day"]
        pct = float(week["used_percentage"])
    except (ValueError, KeyError, TypeError):
        return "weekly limit: n/a"
    resets = week.get("resets_at")
    append_reading(path, pct, int(resets) if resets is not None else None)
    return f"weekly limit: {pct}% used"


def run_report(logs_dir: Path, readings: Path, out: Path, days: int | None, note: str) -> int:
    recs = logs.read_logs(logs_dir)
    if days:
        cutoff = datetime.now(UTC) - timedelta(days=days)
        recs = [r for r in recs if r.ts >= cutoff]
    unpriced = sum(1 for r in recs if prices.cost(r.model, r.tokens) is None)
    rows = baseline.daily(recs, baseline.load_readings(readings))
    if days:
        rows = [d for d in rows if d.day >= cutoff.date()]
    found = baseline.flags(rows)
    print(f"{'day':<12}{'API-rate $':>12}{'weekly %':>10}{'$ per 1%':>10}")
    for d in rows:
        ratio = "n/a" if d.usd_per_pct is None else f"{d.usd_per_pct:.2f}"
        print(f"{d.day!s:<12}{d.total:>12,.2f}{d.pct:>10.1f}{ratio:>10}")
    for f in found:
        print(f"! {f.day} {f.text}")
    if not any(d.usd_per_pct is not None for d in rows):
        print(
            "No weekly-limit readings overlap these logs yet. See README: 'Use it on your "
            "own logs'."
        )
    out.write_text(report.render(rows, found, unpriced, note), encoding="utf-8")
    print(f"report: {out.resolve()}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="burnrate", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("demo", help="run on bundled synthetic data")
    s.add_argument("--out", type=Path, default=Path("burnrate-report.html"))
    s = sub.add_parser("report", help="run on your own logs and readings")
    s.add_argument("--logs", type=Path, default=LOGS)
    s.add_argument("--readings", type=Path, default=READINGS)
    s.add_argument("--out", type=Path, default=Path("burnrate-report.html"))
    s.add_argument("--days", type=int, default=30)
    s = sub.add_parser("record", help="save the weekly %% that /usage shows right now")
    s.add_argument("pct", type=float)
    s.add_argument("--readings", type=Path, default=READINGS)
    s = sub.add_parser("statusline", help="status line command that logs readings for you")
    s.add_argument("--readings", type=Path, default=READINGS)
    a = p.parse_args(argv)
    if a.cmd == "demo":
        with tempfile.TemporaryDirectory() as tmp:
            sample.write(Path(tmp))
            return run_report(
                Path(tmp) / "projects",
                Path(tmp) / "readings.csv",
                a.out,
                None,
                "SYNTHETIC SAMPLE DATA, not real usage.",
            )
    if a.cmd == "report":
        return run_report(
            a.logs,
            a.readings,
            a.out,
            a.days,
            f"Claude Code logs from {a.logs}, last {a.days} days.",
        )
    if a.cmd == "record":
        append_reading(a.readings, a.pct)
        print(f"saved {a.pct}% to {a.readings}")
        return 0
    print(statusline(sys.stdin.read(), a.readings))
    return 0


if __name__ == "__main__":
    sys.exit(main())
