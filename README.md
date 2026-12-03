# burnrate: dollars per 1% of your Claude Code weekly limit

Claude Max and Ultra subscribers are reporting that the weekly limit runs out much faster than
it used to with the same workflow. Nobody outside Anthropic can see the meter, but you can
build your own baseline: price your local Claude Code logs at API list prices, divide by the
weekly-limit percentage that work consumed, and watch **dollars per 1%** day by day.

Why it matters: if your spend holds steady and dollars-per-1% drops, the limit is draining
faster for the same work, and you have numbers to attach to a bug report. If instead cost jumps
because cache writes spiked, the burn is on your side (model switches, resumed sessions,
subagent fan-out) and you can fix it today.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and Python 3.12+. No API key, no network.

```bash
uv run burnrate demo
```

This runs on bundled **synthetic** data and writes `burnrate-report.html`. You should see steady
work at about $20 per 1%, a cache-write spike on Nov 28 (cost up, ratio unchanged), and a
flagged drop to about $12 per 1% from Dec 1:

```
2026-11-30        176.00       8.8     20.00
2026-12-01        176.00      14.7     11.97
! 2026-11-28 cache-write spike: 69% of cost vs 27% baseline; look for model switches, ...
! 2026-12-01 possible metering shift: $11.97 per 1% vs $20.00 baseline (-40%); same spend drains faster
```

## Use it on your own logs

The logs are already on disk (`~/.claude/projects`). What is missing is a history of the weekly
percentage, so start collecting it. Pick one:

**Automatic.** Claude Code passes `rate_limits.seven_day.used_percentage` to
[status line commands](https://code.claude.com/docs/en/statusline). Install the tool and point
your status line at it in `~/.claude/settings.json`:

```bash
uv tool install .
```

```json
{ "statusLine": { "type": "command", "command": "burnrate statusline" } }
```

Each time the percentage changes it appends a row to `~/.burnrate/readings.csv`. If you already
have a status line, call `burnrate statusline` from inside your script with the same stdin.

**Manual.** Run `/usage` in Claude Code and save the weekly number a few times a day:

```bash
uv run burnrate record 42
```

After a few days:

```bash
uv run burnrate report            # last 30 days, writes burnrate-report.html
```

Flags need three earlier days with readings before they fire. A day needs at least 1% of
movement in the weekly number to get a ratio.

## How to read it

| You see | Likely meaning | What to do |
|---|---|---|
| $ per 1% drops, daily cost steady | The limit drains faster for the same work | Send `/feedback` with session IDs and your numbers |
| Cost spikes, cache-write share up, ratio steady | Client-side burn | Pick the model at session start, `/clear` instead of resuming big sessions, cap subagents |
| Ratio moves with your model mix | Limits are weighted by model and effort | Compare days with a similar mix |

## Caveats

- This measures a ratio. It cannot tell you why the ratio moved, and it is not proof that
  Anthropic changed anything. As of 2026-12-03 there is no vendor statement.
- API list prices are a yardstick. The subscription meter is weighted by model, effort and
  features, and Anthropic does not publish the weights.
- Only this machine's Claude Code logs are counted. Usage in claude.ai chat, the desktop app or
  another computer drains the same weekly limit and makes dollars-per-1% look lower.
- Prices live in `src/burnrate/prices.py`, copied from the pricing page on 2026-12-03. Requests
  on models missing from the table are skipped and counted in the report. Fast mode and
  US-only inference premiums are not applied.
- The log format is not a documented interface and may change between Claude Code versions.
  Tested against 2.1.333.
- Days are UTC. The 5-hour window is not analysed.
- Scope cut: no OpenTelemetry ingestion, local JSONL only.

## Tests

```bash
uv run pytest
uv run ruff check .
```

## Sources and credit

- The complaint thread: https://x.com/akshdeeps_001/status/2128131731752693847
- The dollars-per-1% idea comes from a reply that priced logs at API rates:
  https://x.com/yikong654/status/2128426883796893850
- Same-symptom report with token counts: https://github.com/anthropics/claude-code/issues/113511
- How limits work: https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work
- Status line fields: https://code.claude.com/docs/en/statusline
- Prices: https://platform.claude.com/docs/en/about-claude/pricing
- [ccusage](https://github.com/ryoppippi/ccusage) is the established tool for pricing Claude
  Code logs. This demo is independent and much smaller; use ccusage for anything serious.

Not affiliated with Anthropic. MIT license.
