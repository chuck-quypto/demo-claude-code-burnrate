"""Self-contained HTML report: two inline-SVG charts, the flags, and a table."""

from html import escape
from statistics import median

from .prices import CATEGORIES

LABELS = {
    "input": "Input",
    "output": "Output",
    "cache_write": "Cache write",
    "cache_read": "Cache read",
}
W, H, L, R, T, B = 760, 230, 52, 12, 14, 26

CSS = """
.viz{color-scheme:light;--surface:#fff;--ink:#191919;--ink2:#666;--grid:#e7e7e7;--axis:#c2c2c2;
--input:#257de0;--output:#f47230;--cache_write:#00b894;--cache_read:#f2a600;--line:#257de0;
--flag:#dc3c3d;background:var(--surface);color:var(--ink);max-width:800px;margin:0 auto;
padding:24px;font:14px/1.45 system-ui,sans-serif}
@media (prefers-color-scheme:dark){.viz{color-scheme:dark;--surface:#191919;--ink:#efefef;
--ink2:#9c9c9c;--grid:#303030;--axis:#474747;--input:#338ced;--output:#e76624;
--cache_write:#00a888;--cache_read:#d28e05;--line:#338ced}}
body{margin:0;background:#fff}@media (prefers-color-scheme:dark){body{background:#191919}}
h1{font-size:20px;margin:0 0 4px}h2{font-size:15px;margin:28px 0 2px}.sub{color:var(--ink2)}
.tiles{display:flex;gap:32px;margin:18px 0}.tiles b{display:block;font-size:26px}
svg{width:100%;height:auto;display:block}svg text{fill:var(--ink2);font-size:11px}
.legend span{margin-right:14px;color:var(--ink2)}.legend i{display:inline-block;width:10px;
height:10px;border-radius:2px;margin-right:5px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
td,th{padding:4px 8px;text-align:right;border-bottom:1px solid var(--grid)}
td:first-child,th:first-child,td:last-child,th:last-child{text-align:left}
.flag{color:var(--flag);font-weight:600}li{margin:4px 0}
"""


def _frame(n, top, unit):
    """Gridlines, y labels and an x scale shared by both charts."""
    band = (W - L - R) / max(n, 1)
    y = lambda v: T + (H - T - B) * (1 - v / top)
    x = lambda i: L + band * (i + 0.5)
    grid = "".join(
        f'<line x1="{L}" x2="{W - R}" y1="{y(top * f):.1f}" y2="{y(top * f):.1f}" '
        f'stroke="var(--grid)"/><text x="{L - 6}" y="{y(top * f) + 4:.1f}" text-anchor="end">'
        f"{unit}{top * f:,.0f}</text>"
        for f in (0.5, 1)
    )
    grid += f'<line x1="{L}" x2="{W - R}" y1="{y(0)}" y2="{y(0)}" stroke="var(--axis)"/>'
    return band, x, y, grid


def _xlabels(days, x):
    step = max(1, len(days) // 10)
    return "".join(
        f'<text x="{x(i):.1f}" y="{H - 8}" text-anchor="middle">{d.day:%b %d}</text>'
        for i, d in enumerate(days)
        if i % step == 0
    )


def _cost_chart(days):
    top = max((d.total for d in days), default=0) * 1.1 or 1
    band, x, y, body = _frame(len(days), top, "$")
    bw = min(28, band * 0.62)
    for i, d in enumerate(days):
        acc = 0.0
        for k in CATEGORIES:
            v = d.cost[k]
            h = max(0.0, y(acc) - y(acc + v) - 2)  # 2px surface gap between segments
            body += (
                f'<rect x="{x(i) - bw / 2:.1f}" y="{y(acc + v):.1f}" width="{bw:.1f}" '
                f'height="{h:.1f}" rx="1.5" fill="var(--{k})"><title>{d.day:%b %d} '
                f"{LABELS[k]}: ${v:,.2f} of ${d.total:,.2f}</title></rect>"
            )
            acc += v
    return f'<svg viewBox="0 0 {W} {H}" role="img">{body}{_xlabels(days, x)}</svg>'


def _ratio_chart(days, flagged, base):
    pts = [(i, d) for i, d in enumerate(days) if d.usd_per_pct is not None]
    top = max([d.usd_per_pct for _, d in pts] + [base or 0]) * 1.2 or 1
    _, x, y, body = _frame(len(days), top, "$")
    if base:
        body += (
            f'<line x1="{L}" x2="{W - R}" y1="{y(base):.1f}" y2="{y(base):.1f}" '
            f'stroke="var(--axis)" stroke-dasharray="4 4"/><text x="{W - R}" '
            f'y="{y(base) - 5:.1f}" text-anchor="end">baseline median ${base:.2f}</text>'
        )
    path = " ".join(f"{x(i):.1f},{y(d.usd_per_pct):.1f}" for i, d in pts)
    body += f'<polyline points="{path}" fill="none" stroke="var(--line)" stroke-width="2"/>'
    for i, d in pts:
        hit = d.day in flagged
        color = "var(--flag)" if hit else "var(--line)"
        body += (
            f'<circle cx="{x(i):.1f}" cy="{y(d.usd_per_pct):.1f}" r="5" fill="{color}" '
            f'stroke="var(--surface)" stroke-width="2"><title>{d.day:%b %d}: '
            f"${d.usd_per_pct:.2f} per 1% ({d.pct:.1f}% used, ${d.covered:,.2f})"
            "</title></circle>"
        )
        if hit:
            body += (
                f'<text x="{x(i):.1f}" y="{y(d.usd_per_pct) + 18:.1f}" text-anchor="middle" '
                f'style="fill:var(--ink)">&#9888; ${d.usd_per_pct:.0f}</text>'
            )
    return f'<svg viewBox="0 0 {W} {H}" role="img">{body}{_xlabels(days, x)}</svg>'


def render(days, flags, unpriced=0, note="") -> str:
    shift_days = {f.day for f in flags if f.kind == "metering-shift"}
    by_day = {}
    for f in flags:
        by_day.setdefault(f.day, []).append(f.kind)
    ratios = [d.usd_per_pct for d in days if d.usd_per_pct is not None]
    calm = [d.usd_per_pct for d in days if d.usd_per_pct is not None and d.day not in shift_days]
    base = median(calm) if calm else None
    latest = ratios[-1] if ratios else None
    change = f"{latest / base - 1:+.0%}" if latest and base else "n/a"
    money = lambda v: "n/a" if v is None else f"${v:,.2f}"
    legend = "".join(
        f'<span><i style="background:var(--{k})"></i>{LABELS[k]}</span>' for k in CATEGORIES
    )
    rows = "".join(
        f"<tr><td>{d.day}</td><td>{money(d.total)}</td><td>{d.write_share:.0%}</td>"
        f"<td>{d.pct:.1f}%</td><td>{money(d.usd_per_pct)}</td>"
        f'<td class="flag">{escape(", ".join(by_day.get(d.day, [])))}</td></tr>'
        for d in days
    )
    items = "".join(f"<li><b>{f.day}</b> &#9888; {escape(f.text)}</li>" for f in flags)
    extra = f" {unpriced} requests used models missing from the price table." if unpriced else ""
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>burnrate: dollars per 1% of weekly limit</title><style>{CSS}</style>
<body><div class="viz"><h1>Dollars of API-rate usage per 1% of weekly limit</h1>
<div class="sub">{escape(note)} Days are UTC.{extra}</div>
<div class="tiles"><div><b>{money(latest)}</b>latest day, per 1%</div>
<div><b>{money(base)}</b>baseline median, per 1%</div>
<div><b>{change}</b>latest vs baseline</div></div>
<h2>Flags</h2><ul>{items or "<li>Nothing flagged.</li>"}</ul>
<h2>$ per 1% of weekly limit, by day</h2>
<div class="sub">A drop with steady spend means the limit drains faster for the same work.</div>
{_ratio_chart(days, shift_days, base)}
<h2>Daily cost at API list prices, by token type</h2><div class="legend">{legend}</div>
{_cost_chart(days)}
<h2>Table</h2><table><tr><th>Day</th><th>API-rate cost</th><th>Cache-write share</th>
<th>Weekly % used</th><th>$ per 1%</th><th>Flags</th></tr>{rows}</table></div></body></html>"""
