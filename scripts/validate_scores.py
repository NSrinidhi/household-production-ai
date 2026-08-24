#!/usr/bin/env python3
"""Run the pre-registered construct-validity checks on S_j.

    python scripts/validate_scores.py
    python scripts/validate_scores.py --json > data/derived/validity.json

Reads coding/scores.csv (and data/derived/suitability_raw.jsonl for the
replicate split-half). Calls nothing. The predictions live in
scripts/suitability/validity.py and were written before any scores existed.

A FAIL is information about the instrument. Do not retune the rubric until the
checks pass and then report the passing run — if you revise, say so and re-run
the whole coding.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suitability import aggregate, config, validity  # noqa: E402


def load_scores(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(
            f"no scores at {path}. Run scripts/score_suitability.py --live "
            "then scripts/aggregate_scores.py first."
        )
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--scores", type=Path, default=config.SCORES_CSV)
    p.add_argument("--raw", type=Path, default=config.RAW_RESPONSES_JSONL)
    p.add_argument("--json", action="store_true", help="emit the full report as JSON")
    args = p.parse_args(argv)

    rows = load_scores(args.scores)

    report = {
        "internal_consistency": validity.check_internal_consistency(rows),
        "group_separation": validity.check_group_separation(rows),
        "pairwise_predictions": validity.check_predictions(rows),
        "within_major_variance": validity.check_major_category_variance(rows),
    }

    if args.raw.exists():
        report["split_half_reliability"] = validity.check_split_half(
            aggregate.load_raw(args.raw)
        )
    else:
        report["split_half_reliability"] = {"note": f"no raw log at {args.raw}"}

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    _print_human(report)

    failures = [
        r for r in report["pairwise_predictions"]["results"] if r["outcome"] == "FAIL"
    ]
    return 1 if failures else 0


def _print_human(report: dict) -> None:
    ic = report["internal_consistency"]
    print(f"=== internal consistency (n={ic['n']}) ===")
    for key, pred in (
        ("spearman_S_j__physical_execution_share", "predicted_physical"),
        ("spearman_S_j__share_addressable", "predicted_addressable"),
        ("spearman_S_j__beta_j", "predicted_beta"),
        ("spearman_S_j__confidence", "predicted_confidence"),
    ):
        print(f"  {key:45s} {ic[key]}")
        print(f"  {'':45s} predicted: {ic[pred]}")

    gs = report["group_separation"]
    print(f"\n=== group separation ===")
    print(f"  overall sd            {gs['overall_sd_S_j']}")
    print(f"  mean within-group sd  {gs['mean_within_group_sd']}")
    print(f"  separation ratio      {gs['separation_ratio']}  (predicted {gs['predicted_separation_ratio']})")
    print(f"  observed order        {' > '.join(gs['observed_order'])}")
    print(f"  expected order        {' > '.join(gs['expected_order'])}")
    print(f"  top group as predicted: {gs['top_group_as_predicted']}")
    for name, d in gs["groups"].items():
        if "mean_S_j" in d:
            print(f"    {name:26s} mean={d['mean_S_j']:.3f} sd={d['sd_S_j']:.3f} n={d['n']}")
        if d.get("missing"):
            print(f"    {'':26s} unscored: {', '.join(d['missing'])}")

    pp = report["pairwise_predictions"]
    print(f"\n=== pre-registered pairwise predictions ===")
    print(f"  {pp['n_passed']}/{pp['n_tested']} passed (predicted {pp['predicted_pass_rate']})")
    for r in pp["results"]:
        if r["outcome"] == "skipped":
            print(f"  SKIP {r['pair']:14s} {r['reason']}")
        else:
            print(f"  {r['outcome']:4s} {r['pair']:14s} {r['S_j_high']:.3f} vs {r['S_j_low']:.3f}  (margin {r['margin']:+.3f})")
            if r["outcome"] == "FAIL":
                print(f"       expected because: {r['rationale']}")

    sh = report["split_half_reliability"]
    print(f"\n=== split-half reliability ===")
    if "note" in sh:
        print(f"  {sh['note']}")
    else:
        print(f"  spearman(odd, even)   {sh['spearman_odd_even']}  (predicted {sh['predicted']})")
        print(f"  mean |half diff|      {sh['mean_abs_half_difference']}")

    wm = report["within_major_variance"]
    print(f"\n=== within-major spread (Tier 2 bundling diagnostic) ===")
    for major, d in sorted(wm.items(), key=lambda kv: -kv[1]["sd_S_j"]):
        print(f"  major {major}  mean={d['mean_S_j']:.3f}  sd={d['sd_S_j']:.3f}  range={d['range']:.3f}  n={d['n']}")
    print("  (high sd = heterogeneous bundle = candidate for a Tier 3 pass)")


if __name__ == "__main__":
    raise SystemExit(main())
