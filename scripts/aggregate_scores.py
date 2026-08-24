#!/usr/bin/env python3
"""Collapse the raw per-call log into coding/scores.csv.

    python scripts/aggregate_scores.py

Reads data/derived/suitability_raw.jsonl, writes coding/scores.csv, and
prints the coding-quality diagnostics. Does not call the API.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suitability import aggregate, config  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, default=config.RAW_RESPONSES_JSONL)
    p.add_argument("--out", type=Path, default=config.SCORES_CSV)
    args = p.parse_args(argv)

    records = aggregate.load_raw(args.raw)
    rows = aggregate.aggregate(records)
    path = aggregate.write_scores(rows, args.out)

    print(f"read {len(records)} call records from {args.raw}")
    print(f"wrote {len(rows)} activity scores to {path}\n")
    print(json.dumps(aggregate.diagnostics(rows), indent=2))

    low = [r for r in rows if r.get("label_agreement") not in ("", None) and r["label_agreement"] < 0.6]
    if low:
        print(
            f"\n{len(low)} activities had replicate label agreement below 0.6. "
            "These are the codings to read by hand — they are usually Tier 2 "
            "bundles heterogeneous enough that the grain rule is the problem, "
            "not the model."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
