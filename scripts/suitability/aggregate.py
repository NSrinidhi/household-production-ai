"""Collapse per-call codings into one S_j per ATUS Tier 2 activity.

Reads the raw JSONL log, writes `coding/scores.csv`.

S_j is the mean continuous score across replicates, on [0, 1]. The Eloundou
aggregations are carried alongside it so this instrument can be compared
against the published one:

    alpha_j = Pr(E1)
    beta_j  = Pr(E1) + 0.5 * Pr(E2)
    zeta_j  = Pr(E1) + Pr(E2)

Across replicates these are proportions, so they come out continuous even
though each individual label is discrete. That is a different route to
continuity than `suitability_0_100`, and the two are reported separately
rather than blended — if they disagree, that is a finding about the
instrument, not noise to be smoothed.
"""

from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import config
from .schema import threshold_disagreement

SCORE_COLUMNS = [
    "tier2_code",
    "tier2_label",
    "tier1_code",
    "scope",
    "S_j",
    "S_j_sd",
    "S_j_min",
    "S_j_max",
    "alpha_j",
    "beta_j",
    "zeta_j",
    "modal_label",
    "label_agreement",
    "share_addressable",
    "physical_execution_share",
    "modal_binding_constraint",
    "confidence",
    "n_valid",
    "n_failed",
    "threshold_disagreement_rate",
    "model",
    "rubric_sha256",
    "rationale",
    "illustrative_subactivities",
]


def load_raw(path: Path | None = None) -> list[dict]:
    path = path or config.RAW_RESPONSES_JSONL
    if not path.exists():
        raise FileNotFoundError(
            f"no raw log at {path}. Run scripts/score_suitability.py --live first."
        )
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _mode(values: list[Any]) -> Any:
    """Most common value; ties broken by first appearance, not arbitrarily."""
    counts: dict[Any, int] = defaultdict(int)
    for v in values:
        counts[v] += 1
    best = max(counts.values())
    for v in values:
        if counts[v] == best:
            return v
    return None


def _longest_rationale(codings: list[dict]) -> str:
    """Keep one rationale per activity in the committed CSV.

    The longest is a crude but honest proxy for the most fully reasoned; every
    replicate's rationale survives in the raw log, which is where anyone
    auditing the coding should look.
    """
    return max((c["rationale"] for c in codings), key=len, default="")


def aggregate(records: list[dict]) -> list[dict]:
    by_code: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        by_code[rec["tier2_code"]].append(rec)

    rows: list[dict] = []
    for code in sorted(by_code):
        recs = by_code[code]
        valid = [r for r in recs if r.get("coding")]
        failed = [r for r in recs if not r.get("coding")]

        first = recs[0]
        row: dict[str, Any] = {
            "tier2_code": code,
            "tier2_label": first["tier2_label"],
            "tier1_code": first["tier1_code"],
            "scope": first["scope"],
            "n_valid": len(valid),
            "n_failed": len(failed),
            "model": first["model"],
            "rubric_sha256": first["rubric_sha256"],
        }

        if not valid:
            # Emit the row anyway. A silently absent activity is worse than a
            # visibly empty one.
            rows.append({**{c: "" for c in SCORE_COLUMNS}, **row})
            continue

        codings = [r["coding"] for r in valid]
        scores = [c["suitability_0_100"] / 100 for c in codings]
        labels = [c["eloundou_label"] for c in codings]
        n = len(codings)

        pr_e1 = labels.count("E1") / n
        pr_e2 = labels.count("E2") / n
        modal = _mode(labels)

        row.update(
            {
                "S_j": round(statistics.fmean(scores), 4),
                "S_j_sd": round(statistics.stdev(scores), 4) if n > 1 else 0.0,
                "S_j_min": round(min(scores), 4),
                "S_j_max": round(max(scores), 4),
                "alpha_j": round(pr_e1, 4),
                "beta_j": round(pr_e1 + 0.5 * pr_e2, 4),
                "zeta_j": round(pr_e1 + pr_e2, 4),
                "modal_label": modal,
                "label_agreement": round(labels.count(modal) / n, 4),
                "share_addressable": round(
                    statistics.fmean(c["share_of_activity_addressable_0_100"] for c in codings) / 100,
                    4,
                ),
                "physical_execution_share": round(
                    statistics.fmean(c["physical_execution_share_0_100"] for c in codings) / 100,
                    4,
                ),
                "modal_binding_constraint": _mode([c["binding_constraint"] for c in codings]),
                "confidence": round(
                    statistics.fmean(c["confidence_0_100"] for c in codings) / 100, 4
                ),
                "threshold_disagreement_rate": round(
                    sum(threshold_disagreement(c) for c in codings) / n, 4
                ),
                "rationale": _longest_rationale(codings),
                "illustrative_subactivities": "; ".join(
                    dict.fromkeys(s for c in codings for s in c["illustrative_subactivities"])
                ),
            }
        )
        rows.append(row)

    return rows


def write_scores(rows: list[dict], path: Path | None = None) -> Path:
    path = path or config.SCORES_CSV
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=SCORE_COLUMNS, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({c: row.get(c, "") for c in SCORE_COLUMNS})
    return path


def diagnostics(rows: list[dict]) -> dict:
    """Run-level coding-quality summary. Printed, not committed."""
    scored = [r for r in rows if r.get("S_j") not in ("", None)]
    if not scored:
        return {"activities": len(rows), "scored": 0}

    return {
        "activities": len(rows),
        "scored": len(scored),
        "failed_calls": sum(int(r.get("n_failed") or 0) for r in rows),
        "mean_S_j": round(statistics.fmean(r["S_j"] for r in scored), 4),
        "mean_replicate_sd": round(statistics.fmean(r["S_j_sd"] for r in scored), 4),
        "mean_label_agreement": round(
            statistics.fmean(r["label_agreement"] for r in scored), 4
        ),
        "mean_threshold_disagreement": round(
            statistics.fmean(r["threshold_disagreement_rate"] for r in scored), 4
        ),
        "activities_with_low_agreement": [
            r["tier2_code"] for r in scored if r["label_agreement"] < 0.6
        ],
    }
