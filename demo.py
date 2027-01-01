"""GrowPilot AI demo. Run python demo.py with the standard library only."""

import argparse
import csv
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from math import isfinite
from pathlib import Path
from statistics import mean
from typing import NamedTuple

START = date(2025, 1, 1)
DAYS = 80
GUIDE = "/guides/trail-shoes"
CATEGORY = "/collections/trail-shoes"
SIZING = "/guides/sizing"
SPECIFIC = "trail shoes for rocky terrain"
BROAD = "running shoes"
THRESHOLD = 60_000


class Row(NamedTuple):
    date: str
    query: str
    page: str
    clicks: int
    impressions: int
    position: int


def fixture():
    """Two equal periods, constant within-query CTRs and a changing mix."""
    for day in range(DAYS):
        stamp = (START + timedelta(days=day)).isoformat()
        specific = 800 if day < DAYS // 2 else 200
        broad = 1000 - specific
        yield Row(stamp, SPECIFIC, GUIDE, specific // 20, specific, 3)
        yield Row(stamp, BROAD, GUIDE, broad // 100, broad, 9)
        # Alternating blocks give the 14-day training target both classes.
        clicks = 16 if (day // 10) % 2 == 0 else 24
        yield Row(stamp, "shop trail shoes", CATEGORY, clicks, 1000, 6)
        # Exactly 60,000 impressions over 80 days, testing the strict cutoff.
        yield Row(stamp, "trail shoe size chart", SIZING, 15, 750, 5)


def rate(clicks, impressions):
    if not 0 <= clicks <= impressions or impressions <= 0:
        raise ValueError("Expected 0 <= clicks <= impressions and positive volume")
    return (Decimal(clicks) / impressions).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )


def shortlist(rows):
    """Mirror SQL 03 and 07 on positive-volume rows, aggregating queries first."""
    daily = defaultdict(lambda: [0, 0])
    for row in rows:
        counts = daily[row.page, row.date]
        counts[0] += row.clicks
        counts[1] += row.impressions

    volumes = defaultdict(int)
    rates = defaultdict(list)
    for (page, _), (clicks, impressions) in daily.items():
        volumes[page] += impressions
        rates[page].append(rate(clicks, impressions))

    scores = {
        page: volume * (1 - mean(rates[page]))
        for page, volume in volumes.items()
        if volume > THRESHOLD
    }
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))


def periods(rows):
    """Return specific-query share and pooled page CTR for each 40-day window."""
    midpoint = (START + timedelta(days=DAYS // 2)).isoformat()
    guide = [r for r in rows if r.page == GUIDE]
    for first in (True, False):
        group = [r for r in guide if (r.date < midpoint) == first]
        volume = sum(r.impressions for r in group)
        specific = sum(r.impressions for r in group if r.query == SPECIFIC)
        yield rate(specific, volume), rate(sum(r.clicks for r in group), volume)


def export(rows, path):
    """Write the column order expected by sql/02-import-csv.sql. Never replace data."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["date", "query", "page", "clicks", "impressions", "ctr", "position"])
        for row in rows:
            writer.writerow([*row[:5], rate(row.clicks, row.impressions), row.position])


# Extra examples are independent of the GSC fixture, CSV and model inputs.
# A conversion is one organic landing session with a qualified inquiry.
# Each simulated period contains (sessions, converting sessions) for the
# specific and broad intent groups. Real query attribution is unavailable.
SCENARIOS = {
    "unknown": None,
    "steady": (((1430, 29), (70, 1)), ((360, 20), (290, 10))),
    "loss": (((1430, 29), (70, 1)), ((360, 16), (290, 4))),
    "gain": (((1430, 29), (70, 1)), ((360, 22), (290, 17))),
}


def conversion_rate(sessions, conversions):
    """Distinguish unavailable tracking, no exposure and measured zero."""
    for n in (sessions, conversions):
        if n is not None and (type(n) is not int or n < 0):
            raise ValueError("Use non-negative integer counts or None")
    if sessions is None or conversions is None:
        return None
    if conversions > sessions:
        raise ValueError("Count each converting session only once")
    return conversions / sessions if sessions else None


def outcomes(scenario):
    groups = SCENARIOS[scenario]
    if groups is None:
        return [dict(sessions=None, conversions=None, cvr=None, broad=None)
                for _ in range(2)]
    result = []
    for period in groups:
        sessions = sum(s for s, _ in period)
        conversions = sum(c for _, c in period)
        result.append(dict(sessions=sessions, conversions=conversions,
                           cvr=conversion_rate(sessions, conversions),
                           broad=list(period[1])))
    return result


def pooled(rows):
    if any(type(r.clicks) is not int or type(r.impressions) is not int
           or not 0 <= r.clicks <= r.impressions for r in rows):
        raise ValueError("Invalid query counts")
    # Search positions start at one and may be fractional averages.
    if any(type(r.position) not in (int, float) or r.position < 1
           or (type(r.position) is float and not isfinite(r.position)) for r in rows):
        raise ValueError("Invalid query position. Check ranks before comparing periods")
    impressions = sum(r.impressions for r in rows)
    clicks = sum(r.clicks for r in rows)
    if impressions <= 0:
        raise ValueError("Each query needs impressions in both windows")
    return dict(impressions=impressions, clicks=clicks, ctr=clicks / impressions,
                position=sum(r.impressions * r.position for r in rows) / impressions)


def impact(rows):
    """Decompose guide clicks in order: volume, query mix, within-query CTR."""
    windows = []
    guide = [r for r in rows if r.page == GUIDE]
    for offset in (0, DAYS // 2):
        start = START + timedelta(days=offset)
        stop = start + timedelta(days=DAYS // 2)
        group = [r for r in guide if start.isoformat() <= r.date < stop.isoformat()]
        if {r.query for r in group} != {SPECIFIC, BROAD}:
            raise ValueError("Expected the two demo queries in each period")
        windows.append(dict(page=pooled(group),
                            specific=pooled([r for r in group if r.query == SPECIFIC]),
                            broad=pooled([r for r in group if r.query == BROAD])))
    old, new = windows
    fixed_mix = new["page"]["impressions"] * old["page"]["ctr"]
    expected = sum(new[q]["impressions"] * old[q]["ctr"] for q in ("specific", "broad"))
    effects = dict(volume=fixed_mix - old["page"]["clicks"], mix=expected - fixed_mix,
                   within=new["page"]["clicks"] - expected)
    return dict(windows=windows, effects=effects)


def segment_example(windows):
    """Illustrative equal impression splits. The source rows have no geography."""
    segments = []
    for q in ("specific", "broad"):
        for country, device, shift in (("DE", "Mobile", 1), ("DE", "Desktop", -1),
                                       ("US", "Mobile", 0), ("US", "Desktop", 0)):
            counts = [w[q]["impressions"] for w in windows]
            if any(n % 4 for n in counts):
                raise ValueError("Illustrative splits require equal whole quarters")
            before, after = [w[q]["position"] for w in windows]
            segments.append(dict(query=q, country=country, device=device,
                                 impressions=[n // 4 for n in counts],
                                 position=[before, after + (shift if q == "broad" else 0)]))
    return segments


def demo_data(rows):
    data = impact(rows)
    data["segments"] = segment_example(data["windows"])
    data["scenarios"] = {name: outcomes(name) for name in SCENARIOS}
    return data


def show_recommendation(default, recommendation):
    """Only render known copy for this observational demo. No free-text inference."""
    experiment = "Compare two guide headings in a controlled test."
    if recommendation is None:
        print(default)
    elif recommendation in (default, experiment):
        print(recommendation)
    else:
        print("Human review required: check the recommendation against the evidence.")
    print("These figures cannot establish a title effect.")


def show_query_review(data, *, recommendation=None):
    """Explain percentage-point changes within the population just printed."""
    old, new = data["windows"]
    effects = data["effects"]
    volume = new["page"]["impressions"]
    expected = (new["page"]["clicks"] - effects["within"]) / volume
    print(f"CTR at previous query rates: {expected:.2%} (current impressions)")
    print(f"CTR change: mix {100 * effects['mix'] / volume:+.2f} pp, "
          f"within {100 * effects['within'] / volume:+.2f} pp (percentage points)")

    # Opposite changes can cancel in the total. Compare exact counts per query.
    changed = []
    for key in ("specific", "broad"):
        a, b = old[key], new[key]
        if a["clicks"] * b["impressions"] != b["clicks"] * a["impressions"]:
            changed.append(key)
    if changed:
        print(f"Review CTR changes for: {', '.join(changed)}.")
        action = "Check positions, devices and countries before editing."
    else:
        specific = 100 * new["specific"]["ctr"]
        broad = 100 * new["broad"]["ctr"]
        print(f"Both query CTRs held steady at {specific:g}% and {broad:g}%.")
        action = "Check the mix before editing."
    show_recommendation(action, recommendation)


def page_controls(page_totals):
    """Read independent (clicks, impressions) pairs in period order."""
    if page_totals is None:
        return None
    before, after = page_totals
    pairs = []
    for clicks, impressions in (before, after):
        if (type(clicks) is not int or type(impressions) is not int
                or not 0 <= clicks <= impressions or impressions == 0):
            raise ValueError("Invalid page control counts")
        pairs.append((clicks, impressions))
    return pairs


def coverage_label(seen, total):
    """Keep a rounded percentage from hiding a nonzero count or gap."""
    value = f"{seen / total:.2%}"
    if seen < total and value == "100.00%":
        return "<100%"
    if seen > 0 and value == "0.00%":
        return "<0.01%"
    return value


def show_impact(rows, scenario, *, page_totals=None, comparable=False, recommendation=None):
    """Scope arithmetic to the two observed queries unless both windows reconcile.

    Set comparable=True only for consistent query definitions, filters and dates.
    Supply page_totals from a separate count, never by summing the query rows.
    """
    try:
        controls = page_controls(page_totals)
    except (TypeError, ValueError):
        print("Breakdown withheld. Human review required: invalid page controls.")
        return
    if controls:
        (c0, n0), (c1, n1) = controls
        print(f"Observed page clicks: {c0:,} -> {c1:,}  impressions {n0:,} -> {n1:,}  "
              f"CTR {c0 / n0:.2%} -> {c1 / n1:.2%}")
    try:
        if comparable is not True:
            raise ValueError("Query comparability has not been confirmed")
        data = impact(rows)
    except ValueError as exc:
        print(f"Breakdown withheld: {exc}.")
        print("Human review required: verify the source data before recommending edits.")
        return

    a, b = data["windows"]
    observed = [(w["page"]["clicks"], w["page"]["impressions"]) for w in (a, b)]
    reconciled = controls == observed
    if controls is not None:
        gaps = [(c - x, n - y) for (c, n), (x, y) in zip(controls, observed)]
        if any(not 0 <= clicks <= impressions for clicks, impressions in gaps):
            print("Matched queries only | Breakdown withheld: counts conflict with page totals.")
            print("Human review required: check the query export and page controls.")
            return
        coverage = [coverage_label(y, n) for (_, n), (_, y) in zip(controls, observed)]
        print(f"Matched impression coverage: {coverage[0]} -> {coverage[1]}")
        if not reconciled:
            (dc0, dn0), (dc1, dn1) = gaps
            print(f"Unmatched clicks: {dc0:,} -> {dc1:,}  "
                  f"unmatched impressions: {dn0:,} -> {dn1:,}")
            print("Page attribution undetermined. The missing rows can have different rates.")
    if reconciled:
        print("\nPage breakdown | two 40-day windows | counts reconcile")
    elif controls is None:
        print("\nMatched queries only | missing page controls | no page attribution")
    else:
        print("\nMatched queries only | partial coverage | no page attribution")
    for key in ("page", "specific", "broad"):
        x, y = a[key], b[key]
        label = "matched" if key == "page" and not reconciled else key
        print(f"  {label:9} impressions {x['impressions']:,} -> {y['impressions']:,}  "
              f"clicks {x['clicks']:,} -> {y['clicks']:,}  "
              f"CTR {x['ctr']:.1%} -> {y['ctr']:.1%}  "
              f"position {x['position']:.1f} -> {y['position']:.1f}")
    print("Click change by component:",
          ", ".join(f"{k} {v:+,.0f}" for k, v in data["effects"].items()))
    show_query_review(data, recommendation=recommendation)
    if scenario == "unknown":
        print("Sessions, conversions and conversion rates: unknown in both periods.")
        print("Check qualified inquiries before judging business impact.")
        print("Use --scenario steady, loss or gain for simulated outcomes and positions.")
        return
    print(f"\nSIMULATION ONLY | {scenario} | fictional intent labels and segments")
    old, new = outcomes(scenario)
    for label, item in zip(("Before", "After"), (old, new)):
        s, c = item["broad"]
        print(f"  {label}: {item['sessions']:,} organic sessions, "
              f"{item['conversions']} converting sessions ({item['cvr']:.2%}). "
              f"Illustrative broad group: {c}/{s} ({conversion_rate(s, c):.2%})")
    delta = new["conversions"] - old["conversions"]
    print(f"Change in converting sessions: {delta:+d}. No causal attribution.")
    print("Simulated positions (lower is better). Compare within each row:")
    for row in segment_example(data["windows"]):
        x, y = row["position"]
        print(f"  {row['query']:9} {row['country']} {row['device']:7} {x:g} -> {y:g}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Create a new synthetic input CSV")
    parser.add_argument("--scenario", choices=SCENARIOS, default="unknown",
                        help="Optional simulated landing sessions and conversions")
    args = parser.parse_args()
    rows = list(fixture())
    print(f"GrowPilot AI | {len(rows)} synthetic rows | {DAYS} days")
    print("Page review order (score, not expected clicks)")
    for page, score in shortlist(rows):
        print(f"  {score:,.0f}  {page}")
    print(f"\nQuery mix on {GUIDE} | page CTR uses only the synthetic rows shown")
    for label, (share, ctr) in zip(("Days 01-40", "Days 41-80"), periods(rows)):
        print(f"  {label}  specific share {share:.0%}  page CTR {ctr:.1%}")
    show_impact(rows, args.scenario, comparable=True)
    if args.csv:
        try:
            export(rows, args.csv)
        except FileExistsError:
            parser.error(f"Refusing to overwrite {args.csv}. Choose a new path.")
        print(f"Created {args.csv}")


if __name__ == "__main__":
    main()
