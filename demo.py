"""GrowPilot AI demo. Run python demo.py with the standard library only."""

import argparse
import csv
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="Create a new synthetic input CSV")
    args = parser.parse_args()
    rows = list(fixture())
    print(f"GrowPilot AI | {len(rows)} synthetic rows | {DAYS} days")
    print("Page review order (score, not expected clicks)")
    for page, score in shortlist(rows):
        print(f"  {score:,.0f}  {page}")
    print(f"\nQuery mix on {GUIDE}")
    for label, (share, ctr) in zip(("Days 01-40", "Days 41-80"), periods(rows)):
        print(f"  {label}  specific share {share:.0%}  page CTR {ctr:.1%}")
    print("Both query CTRs held steady at 5% and 1%. Check the mix before editing.")
    if args.csv:
        try:
            export(rows, args.csv)
        except FileExistsError:
            parser.error(f"Refusing to overwrite {args.csv}. Choose a new path.")
        print(f"Created {args.csv}")


if __name__ == "__main__":
    main()
