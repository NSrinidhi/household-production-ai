"""Construct-validity checks for S_j.

These are **pre-registered**: every prediction below was written before any
scores existed, and the file's git history proves it. That is the point — a
face-validity check invented after seeing the numbers tests nothing.

To be clear about what this is not: CLAUDE.md §4.4 forbids pre-answering the
project's *empirical* questions — whether uptake tracks suitability, whether
gains accrue to the baseline task performer, how they are distributed within
the household. None of those appear here. What is pre-registered here is only
whether the *measuring instrument* behaves like a measure of technical
suitability at all. If S_j cannot separate household management from lawn
mowing, it is not measuring what it claims to, and no amount of downstream
econometrics fixes that.

A failed check is a finding about the instrument, not a reason to retune the
rubric until it passes. If you do revise the rubric in response, say so in the
commit and re-run everything: the scores are then a different coding run.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# A priori activity groupings
#
# Grouped by the mechanism expected to govern suitability, not by ATUS major
# category. The whole question is whether S_j recovers these groupings from
# activity labels alone.
# ---------------------------------------------------------------------------

GROUPS: dict[str, tuple[str, ...]] = {
    # Information search, planning, drafting, administrative navigation.
    # Should score highest: the work is symbolic and the output is text.
    "information_coordination": (
        "0209",  # Household Management
        "0702",  # Researching Purchases
        "0802",  # Financial Services and Banking
        "0803",  # Legal Services
        "1001",  # Using Government Services
        "1601",  # Telephone Calls
        "0603",  # Research/Homework
        "0504",  # Job Search and Interviewing
        "0604",  # Registration/Administrative Activities
    ),
    # Hands moving objects. Planning help exists but is a small time share.
    "physical_maintenance": (
        "0201",  # Housework
        "0202",  # Food and Drink Preparation
        "0203",  # Interior Maintenance, Repair, and Decoration
        "0204",  # Exterior Maintenance, Repair, and Decoration
        "0205",  # Lawn, Garden, and Houseplants
        "0207",  # Vehicles
        "0208",  # Appliances, Tools, and Toys
    ),
    # Bodily presence is the service being produced.
    "direct_care": (
        "0301",  # Caring For and Helping Household Children
        "0304",  # Caring For Household Adults
        "0305",  # Helping Household Adults
        "0401",  # Caring For and Helping Nonhousehold Children
        "0404",  # Caring For Nonhousehold Adults
    ),
    # The doing is the point; there is no output to speed up.
    "embodied_or_intrinsic": (
        "0101",  # Sleeping
        "0102",  # Grooming
        "1101",  # Eating and Drinking
        "1203",  # Relaxing and Leisure
        "1301",  # Participating in Sports, Exercise, or Recreation
    ),
    # Time spent in situ. An LLM may prevent the wait; it cannot compress it.
    # These are every Tier 2 code in the 2025 lexicon whose label begins
    # "Waiting Associated with".
    "waiting": (
        "1003",  # Waiting Associated w/Govt Svcs or Civic Obligations
        "1102",  # Waiting associated with eating & drinking
        "1205",  # Waiting Associated with Socializing, Relaxing, and Leisure
        "1303",  # Waiting Associated with Sports, Exercise, & Recreation
        "1507",  # Waiting Associated with Volunteer Activities
        "1602",  # Waiting Associated with Telephone Calls
    ),
}

# Expected ordering of group means, highest first. Only the top position is
# strongly predicted; the low groups are not expected to separate from each
# other and the check does not require them to.
EXPECTED_GROUP_ORDER = (
    "information_coordination",
    "physical_maintenance",
    "direct_care",
    "waiting",
    "embodied_or_intrinsic",
)


@dataclass(frozen=True)
class Prediction:
    """S_j[high] is expected to exceed S_j[low]."""

    high: str
    low: str
    rationale: str


# Pairwise ordinal predictions. Each pair is chosen so that the two activities
# are comparable in kind but differ in the symbolic/physical mix — a pair that
# is obvious for a reason other than suitability tests nothing.
PREDICTIONS: tuple[Prediction, ...] = (
    Prediction("0209", "0201", "Household management is planning; housework is scrubbing."),
    Prediction("0702", "0202", "Researching purchases is information search; cooking is knife work."),
    Prediction("0802", "0205", "Banking is document and form work; gardening is not."),
    Prediction("1001", "0204", "Navigating government services is text; exterior repair is physical."),
    Prediction("0603", "0301", "Homework is symbolic output; child care is presence."),
    Prediction("0803", "0207", "Legal services are drafting-heavy; vehicle work is manual."),
    Prediction("0209", "1102", "Management is compressible; waiting for a table is time in situ."),
    Prediction("0604", "0102", "Registration is form-filling; grooming is bodily."),
    Prediction("0504", "1101", "Job search is drafting and search; eating is not a task to speed up."),
)


# ---------------------------------------------------------------------------
# Statistics — stdlib only, so this stays runnable with no extra dependencies
# ---------------------------------------------------------------------------


def _ranks(xs: list[float]) -> list[float]:
    """Ranks with ties averaged."""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def pearson(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3 or len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    return statistics.correlation(xs, ys)


def spearman(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    if len(set(rx)) < 2 or len(set(ry)) < 2:
        return None
    return statistics.correlation(rx, ry)


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


# Identifier columns look numeric but are not. Coercing "02" to 2.0 silently
# breaks every downstream group-by on the ATUS major category.
_ID_COLUMNS = frozenset({"tier2_code", "tier1_code", "modal_label", "scope"})


def _scored(rows: list[dict]) -> dict[str, dict]:
    out = {}
    for r in rows:
        if r.get("S_j") in ("", None):
            continue
        out[r["tier2_code"]] = {
            k: (v if k in _ID_COLUMNS else float(v) if _isnum(v) else v)
            for k, v in r.items()
        }
    return out


def _isnum(v) -> bool:
    try:
        float(v)
        return True
    except (TypeError, ValueError):
        return False


def check_internal_consistency(rows: list[dict]) -> dict:
    """Do the score's own components hang together?

    Predicted: S_j is strongly negatively rank-correlated with the physical
    execution share, and strongly positively with the addressable share. If
    these are near zero, the coder is not using the mechanism the rubric asks
    it to use.
    """
    s = _scored(rows)
    codes = sorted(s)
    sj = [s[c]["S_j"] for c in codes]

    return {
        "n": len(codes),
        "spearman_S_j__physical_execution_share": _round(
            spearman(sj, [s[c]["physical_execution_share"] for c in codes])
        ),
        "predicted_physical": "strongly negative (< -0.5)",
        "spearman_S_j__share_addressable": _round(
            spearman(sj, [s[c]["share_addressable"] for c in codes])
        ),
        "predicted_addressable": "strongly positive (> 0.5)",
        "spearman_S_j__beta_j": _round(spearman(sj, [s[c]["beta_j"] for c in codes])),
        "predicted_beta": (
            "strongly positive (> 0.7): the continuous score and the Eloundou "
            "label aggregation are two routes to the same construct; if they "
            "disagree the instrument is incoherent"
        ),
        "spearman_S_j__confidence": _round(
            spearman(sj, [s[c]["confidence"] for c in codes])
        ),
        "predicted_confidence": "no strong prediction; reported to detect a confidence-tracks-score artifact",
    }


def check_group_separation(rows: list[dict]) -> dict:
    """Does S_j recover the a priori groupings from labels alone?

    This is the 'similar activities should look similar' check. Predicted:
    mean within-group spread is smaller than the overall spread, and
    information_coordination sits clearly above the rest.
    """
    s = _scored(rows)
    overall = [s[c]["S_j"] for c in sorted(s)]
    overall_sd = statistics.pstdev(overall) if len(overall) > 1 else 0.0

    per_group = {}
    for name, codes in GROUPS.items():
        vals = [s[c]["S_j"] for c in codes if c in s]
        missing = [c for c in codes if c not in s]
        if len(vals) < 2:
            per_group[name] = {"n": len(vals), "missing": missing}
            continue
        per_group[name] = {
            "n": len(vals),
            "mean_S_j": round(statistics.fmean(vals), 4),
            "sd_S_j": round(statistics.pstdev(vals), 4),
            "min": round(min(vals), 4),
            "max": round(max(vals), 4),
            "missing": missing,
        }

    ranked = [
        g for g, _ in sorted(
            ((g, d["mean_S_j"]) for g, d in per_group.items() if "mean_S_j" in d),
            key=lambda kv: -kv[1],
        )
    ]
    within = [d["sd_S_j"] for d in per_group.values() if "sd_S_j" in d]

    return {
        "overall_sd_S_j": round(overall_sd, 4),
        "mean_within_group_sd": round(statistics.fmean(within), 4) if within else None,
        "separation_ratio": (
            round(statistics.fmean(within) / overall_sd, 4)
            if within and overall_sd > 0
            else None
        ),
        "predicted_separation_ratio": "< 0.8; groups should be tighter than the lexicon as a whole",
        "groups": per_group,
        "observed_order": ranked,
        "expected_order": list(EXPECTED_GROUP_ORDER),
        "top_group_as_predicted": bool(ranked) and ranked[0] == EXPECTED_GROUP_ORDER[0],
    }


def check_predictions(rows: list[dict]) -> dict:
    """Score the pre-registered pairwise orderings."""
    s = _scored(rows)
    results = []
    for p in PREDICTIONS:
        if p.high not in s or p.low not in s:
            results.append(
                {"pair": f"{p.high}>{p.low}", "outcome": "skipped", "reason": "unscored code"}
            )
            continue
        hi, lo = s[p.high]["S_j"], s[p.low]["S_j"]
        results.append(
            {
                "pair": f"{p.high}>{p.low}",
                "outcome": "pass" if hi > lo else "FAIL",
                "S_j_high": round(hi, 4),
                "S_j_low": round(lo, 4),
                "margin": round(hi - lo, 4),
                "rationale": p.rationale,
            }
        )

    tested = [r for r in results if r["outcome"] in ("pass", "FAIL")]
    passed = [r for r in tested if r["outcome"] == "pass"]
    return {
        "n_tested": len(tested),
        "n_passed": len(passed),
        "pass_rate": round(len(passed) / len(tested), 4) if tested else None,
        "predicted_pass_rate": ">= 0.8",
        "results": results,
    }


def check_split_half(records: list[dict]) -> dict:
    """Replicate reliability: do odd and even replicates agree?

    Predicted: rank correlation above 0.8 across activities. Low reliability
    means the instrument is noisy at this grain, which for Tier 2 would most
    likely be the bundling rather than the model.
    """
    from collections import defaultdict

    halves: dict[str, dict[str, list[float]]] = defaultdict(lambda: {"odd": [], "even": []})
    for rec in records:
        coding = rec.get("coding")
        if not coding:
            continue
        side = "odd" if rec["replicate"] % 2 else "even"
        halves[rec["tier2_code"]][side].append(coding["suitability_0_100"] / 100)

    codes = sorted(c for c, h in halves.items() if h["odd"] and h["even"])
    if len(codes) < 3:
        return {"n": len(codes), "note": "too few activities with both halves populated"}

    odd = [statistics.fmean(halves[c]["odd"]) for c in codes]
    even = [statistics.fmean(halves[c]["even"]) for c in codes]

    return {
        "n": len(codes),
        "spearman_odd_even": _round(spearman(odd, even)),
        "pearson_odd_even": _round(pearson(odd, even)),
        "mean_abs_half_difference": round(
            statistics.fmean(abs(a - b) for a, b in zip(odd, even)), 4
        ),
        "predicted": "spearman >= 0.8",
    }


def check_major_category_variance(rows: list[dict]) -> dict:
    """How much S_j variation survives inside an ATUS major category?

    Diagnostic rather than a prediction. High within-major spread at Tier 2 is
    the signature of heterogeneous bundles — the codes flagged here are the
    candidates for a Tier 3 pass.
    """
    from collections import defaultdict

    s = _scored(rows)
    by_major: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for code, r in s.items():
        by_major[str(r["tier1_code"]).zfill(2)].append((code, r["S_j"]))

    out = {}
    for major in sorted(by_major):
        vals = [v for _, v in by_major[major]]
        if len(vals) < 2:
            continue
        out[major] = {
            "n": len(vals),
            "mean_S_j": round(statistics.fmean(vals), 4),
            "sd_S_j": round(statistics.pstdev(vals), 4),
            "range": round(max(vals) - min(vals), 4),
        }
    return out


def _round(v: float | None) -> float | None:
    return None if v is None else round(v, 4)
