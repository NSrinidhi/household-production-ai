"""Run configuration for the S_j suitability-coding pipeline.

Every knob that could change a score lives here, and every knob that could
change a score is written into the output rows. If you change something in
this file, the scores it produces are a different coding run, not a revision
of the old one.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, asdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]

CODING_DIR = REPO_ROOT / "coding"
DATA_DIR = REPO_ROOT / "data"

ROSTER_CSV = CODING_DIR / "atus_tier2_roster.csv"
RUBRIC_MD = CODING_DIR / "rubric.md"

# Per-call records, one JSON object per line. Gitignored: this is the raw
# API log and it gets large. The aggregate is what gets committed.
RAW_RESPONSES_JSONL = DATA_DIR / "derived" / "suitability_raw.jsonl"

# Committed outputs.
SCORES_CSV = CODING_DIR / "scores.csv"
RUN_MANIFEST_JSON = DATA_DIR / "derived" / "suitability_run_manifest.json"


# ---------------------------------------------------------------------------
# Scope
# ---------------------------------------------------------------------------

# Values of the `scope` column in the roster CSV. `household_production` is
# the set this project is actually about; the others are carried in the roster
# so the instrument can be extended without re-deriving it.
ALL_SCOPES = (
    "household_production",
    "nonmarket_other",
    "personal_or_leisure",
    "market_work",
    "travel",
    "data_code",
)

SCOPE_PRESETS = {
    # DEFAULT. Every Tier 2 code an ATUS respondent can actually spend time
    # on, scored raw with no collapsing. Excludes only the 18xx travel block
    # and the 50xx data codes ("gap/can't remember" is not an activity).
    #
    # Scoring the whole lexicon rather than a household subset is deliberate:
    # restricting to household_production would be a researcher judgment
    # applied before measurement, and it would remove the contrast — office
    # work, leisure, personal care — that the construct-validity checks in
    # scripts/validate_scores.py need in order to say anything.
    "all_activities": (
        "household_production",
        "nonmarket_other",
        "personal_or_leisure",
        "market_work",
    ),
    # Majors 02, 03, 07, 08, 09, 10, 16 — own-household production, consumer
    # purchases, service use, coordination. A post-hoc filter for analysis,
    # not a sampling frame for coding.
    "household": ("household_production",),
    # Adds volunteer work and care for nonhousehold members.
    "nonmarket": ("household_production", "nonmarket_other"),
    # Adds the travel block. Travel is real time use and scores as a useful
    # low-suitability anchor, but the 18xx labels are the least verified rows
    # in the roster.
    "with_travel": (
        "household_production",
        "nonmarket_other",
        "personal_or_leisure",
        "market_work",
        "travel",
    ),
    # Literally every row, data codes included. Almost certainly not what you
    # want — data codes are not activities and cannot be coherently scored.
    "everything": ALL_SCOPES,
}


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------

# Pinned deliberately. The whole instrument is "what does this specific model
# think", so the model ID is part of the instrument's identity, not an
# implementation detail. Do not float this to an alias.
DEFAULT_MODEL = "claude-opus-5"

# `high` is the API default; stated explicitly so the manifest records it.
DEFAULT_EFFORT = "high"

# The response is a small JSON object plus a short rationale. Thinking tokens
# are billed against max_tokens on top of that, so this is not as generous as
# it looks.
DEFAULT_MAX_TOKENS = 4000

# Independent codings per activity. The spread across replicates is the
# instrument's uncertainty estimate — it is reported, not averaged away.
#
# Note: there is no temperature knob on Opus 5 (the parameter was removed and
# returns a 400). Replicate variation comes from ordinary sampling
# nondeterminism, which is what we want to measure anyway.
DEFAULT_REPLICATES = 5


@dataclass(frozen=True)
class RunConfig:
    """A single coding run. Serialized into the run manifest verbatim."""

    model: str = DEFAULT_MODEL
    effort: str = DEFAULT_EFFORT
    max_tokens: int = DEFAULT_MAX_TOKENS
    replicates: int = DEFAULT_REPLICATES

    scope_preset: str = "all_activities"
    scopes: tuple[str, ...] = field(default_factory=lambda: SCOPE_PRESETS["all_activities"])

    # Ordered list of Tier 2 codes; empty means "whatever the scope selects".
    only_codes: tuple[str, ...] = ()

    # "batch" uses the Message Batches API: half price, results within 24h.
    # "sequential" issues one request per call with a thread pool. Use
    # sequential when iterating on the rubric, batch for a full production run.
    transport: str = "batch"

    # Sequential transport only.
    max_concurrency: int = 4

    # Sanity switch. Nothing in this pipeline calls the API unless this is
    # True; the default is a dry run that writes the exact request payloads to
    # disk for inspection without spending anything.
    live: bool = False

    def __post_init__(self) -> None:
        if self.transport not in ("batch", "sequential"):
            raise ValueError(f"unknown transport: {self.transport!r}")
        if self.effort not in ("low", "medium", "high", "xhigh", "max"):
            raise ValueError(f"unknown effort: {self.effort!r}")
        if self.replicates < 1:
            raise ValueError("replicates must be >= 1")
        for s in self.scopes:
            if s not in ALL_SCOPES:
                raise ValueError(f"unknown scope: {s!r}")

    @classmethod
    def from_preset(cls, preset: str, **overrides) -> "RunConfig":
        if preset not in SCOPE_PRESETS:
            raise ValueError(
                f"unknown scope preset {preset!r}; "
                f"choose from {sorted(SCOPE_PRESETS)}"
            )
        return cls(scope_preset=preset, scopes=SCOPE_PRESETS[preset], **overrides)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["scopes"] = list(self.scopes)
        d["only_codes"] = list(self.only_codes)
        return d


def api_key_present() -> bool:
    """Whether an API key is set in the environment.

    Note the SDK also resolves credentials from ANTHROPIC_AUTH_TOKEN and from
    an `ant auth login` profile, so a False here does not mean the run will
    fail — it just means we cannot confirm credentials ahead of time.
    """
    return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
