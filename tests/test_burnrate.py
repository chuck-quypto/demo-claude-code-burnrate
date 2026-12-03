import json
from datetime import UTC, datetime, timedelta

import pytest

from burnrate import baseline, cli, logs, prices, sample


def usage(**kw):
    base = {"input": 0, "output": 0, "write_5m": 0, "write_1h": 0, "read": 0}
    return base | kw


def test_cost_splits_by_token_type_at_list_prices():
    c = prices.cost("claude-opus-5-5", usage(input=1e6, output=1e6, write_1h=1e6, read=1e6))
    assert c == {"input": 4.0, "output": 20.0, "cache_write": 8.0, "cache_read": 0.20}


def test_cost_matches_longest_model_prefix_and_haiku_long_prompt_tier():
    assert prices.cost("claude-opus-5-5[1m]", usage(input=1e6))["input"] == 4.0
    assert prices.cost("claude-opus-5", usage(input=1e6))["input"] == 5.0
    assert prices.cost("claude-haiku-5-5", usage(input=50_000))["input"] == pytest.approx(0.005)
    assert prices.cost("claude-haiku-5-5", usage(input=200_000))["input"] == pytest.approx(0.1)
    assert prices.cost("some-other-model", usage(input=1e6)) is None


def line(ts, mid="msg_1", rid="req_1", model="claude-opus-5-5", **u):
    u = {"input_tokens": 10, "output_tokens": 5} | u
    msg = {"id": mid, "model": model, "usage": u}
    return json.dumps({"type": "assistant", "timestamp": ts, "requestId": rid, "message": msg})


def test_read_logs_dedupes_and_reads_cache_ttl_split(tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    ttl = {"ephemeral_5m_input_tokens": 100, "ephemeral_1h_input_tokens": 300}
    rows = [
        line(
            "2026-12-01T10:00:00.000Z",
            cache_creation_input_tokens=400,
            cache_creation=ttl,
            cache_read_input_tokens=7,
        ),
        line("2026-12-01T10:00:00.000Z"),  # same message id + request id: streamed duplicate
        line(
            "2026-12-01T11:00:00.000Z", mid="msg_2", rid="req_2", cache_creation_input_tokens=50
        ),  # no ttl split: count as 5m
        line("2026-12-01T12:00:00.000Z", mid="msg_3", rid="req_3", model="<synthetic>"),
        "not json",
        json.dumps({"type": "user", "timestamp": "2026-12-01T10:00:00Z"}),
    ]
    (d / "a.jsonl").write_text("\n".join(rows), encoding="utf-8")
    recs = logs.read_logs(tmp_path)
    assert len(recs) == 2
    assert recs[0].ts == datetime(2026, 12, 1, 10, tzinfo=UTC)
    assert recs[0].tokens == usage(input=10, output=5, write_5m=100, write_1h=300, read=7)
    assert recs[1].tokens["write_5m"] == 50


def rec(ts, dollars):
    # opus-5-5 output is $20/MTok, so 50k output tokens = $1
    return logs.Record(ts, "claude-opus-5-5", usage(output=dollars * 50_000))


def test_daily_dollars_per_percent_skips_window_resets():
    t0 = datetime(2026, 12, 1, 9, tzinfo=UTC)
    recs = [rec(t0 + timedelta(hours=h), 10) for h in (1, 2, 25, 26)]
    readings = [
        baseline.Reading(t0, 10.0, 111),
        baseline.Reading(t0 + timedelta(hours=3), 12.0, 111),  # $20 for 2% on day 1
        baseline.Reading(t0 + timedelta(hours=24), 0.0, 222),  # weekly reset: skipped
        baseline.Reading(t0 + timedelta(hours=27), 4.0, 222),  # $20 for 4% on day 2
    ]
    days = baseline.daily(recs, readings)
    assert [d.day.isoformat() for d in days] == ["2026-12-01", "2026-12-02"]
    assert days[0].usd_per_pct == pytest.approx(10.0)
    assert days[1].usd_per_pct == pytest.approx(5.0)
    assert days[0].cost["output"] == pytest.approx(20.0)


def test_day_without_a_full_percent_of_readings_has_no_ratio():
    t0 = datetime(2026, 12, 1, 9, tzinfo=UTC)
    readings = [baseline.Reading(t0, 10.0, 1), baseline.Reading(t0 + timedelta(hours=2), 10.4, 1)]
    days = baseline.daily([rec(t0 + timedelta(hours=1), 10)], readings)
    assert days[0].usd_per_pct is None


def test_sample_data_flags_metering_shift_and_cache_write_spike(tmp_path):
    sample.write(tmp_path)
    recs = logs.read_logs(tmp_path / "projects")
    days = baseline.daily(recs, baseline.load_readings(tmp_path / "readings.csv"))
    flags = baseline.flags(days)
    kinds = {(f.day.isoformat(), f.kind) for f in flags}
    assert ("2026-12-01", "metering-shift") in kinds
    assert ("2026-11-28", "cache-write-spike") in kinds
    assert not [f for f in flags if f.day.isoformat() < "2026-11-28"]
    assert days[0].usd_per_pct == pytest.approx(20, rel=0.05)
    assert days[-1].usd_per_pct == pytest.approx(12, rel=0.05)


def test_statusline_appends_reading_only_when_percent_changes(tmp_path):
    csv = tmp_path / "readings.csv"
    payload = {"rate_limits": {"seven_day": {"used_percentage": 41.2, "resets_at": 1738857600}}}
    assert "41.2%" in cli.statusline(json.dumps(payload), csv)
    cli.statusline(json.dumps(payload), csv)
    payload["rate_limits"]["seven_day"]["used_percentage"] = 42.0
    cli.statusline(json.dumps(payload), csv)
    cli.statusline("{}", csv)  # no rate_limits (API key user, or before first response)
    got = baseline.load_readings(csv)
    assert [(r.pct, r.resets_at) for r in got] == [(41.2, 1738857600), (42.0, 1738857600)]


def test_demo_command_writes_report(tmp_path, capsys):
    out = tmp_path / "r.html"
    assert cli.main(["demo", "--out", str(out)]) == 0
    html = out.read_text(encoding="utf-8")
    assert "<svg" in html and "metering-shift" in html
    assert "possible metering shift" in capsys.readouterr().out
