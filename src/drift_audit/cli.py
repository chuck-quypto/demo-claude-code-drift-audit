"""drift-audit: per-day table of what your Claude Code sessions actually ran on."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from drift_audit.audit import Day, aggregate, iter_replies

COLUMNS = [
    "day",
    "replies",
    "top_model",
    "other_models",
    "switched",
    "effort",
    "median_out",
    "cache_read%",
    "subagent%",
    "advisor%",
    "refusals",
]


def _row(day: str, d: Day) -> list[str]:
    (top, _n), *rest = d.models.most_common()
    others = ",".join(f"{m}:{n}" for m, n in rest) or "-"
    effort = ",".join(f"{e}:{n}" for e, n in d.efforts.most_common())
    pct = lambda n: f"{100 * n / d.replies:.0f}"
    return [
        day,
        str(d.replies),
        top,
        others,
        str(d.switched),
        effort,
        f"{d.median_output:.0f}",
        f"{100 * d.cache_read_share:.0f}",
        pct(d.subagent),
        pct(d.advisor_on),
        str(d.refusals),
    ]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--root",
        type=Path,
        default=Path.home() / ".claude" / "projects",
        help="transcript folder (default: ~/.claude/projects)",
    )
    p.add_argument("--since", help="only days on or after YYYY-MM-DD")
    p.add_argument("--csv", type=Path, help="also write the table to this CSV file")
    args = p.parse_args(argv)

    if not args.root.is_dir():
        print(f"no transcripts at {args.root}", file=sys.stderr)
        return 1
    days = aggregate(iter_replies(args.root), since=args.since)
    if not days:
        print("no assistant replies found", file=sys.stderr)
        return 1
    rows = [COLUMNS] + [_row(k, v) for k, v in days.items()]
    widths = [max(len(r[i]) for r in rows) for i in range(len(COLUMNS))]
    for r in rows:
        print("  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip())
    if args.csv:
        with args.csv.open("w", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerows(rows)
        print(f"\nwrote {args.csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
