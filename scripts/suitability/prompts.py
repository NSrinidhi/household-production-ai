"""Prompt construction.

The rubric is not written here. It lives in `coding/rubric.md` and is loaded
verbatim, so that the human-readable methods document and the thing the model
actually reads cannot drift apart. The rubric's SHA-256 goes onto every output
row: if the rubric changed, the scores it produced are identifiable.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

from . import config
from .roster import Activity
from .schema import CORE_QUESTION


@lru_cache(maxsize=4)
def load_rubric(path: Path | None = None) -> tuple[str, str]:
    """Return (rubric_text, sha256_hex)."""
    path = path or config.RUBRIC_MD
    text = path.read_text(encoding="utf-8")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return text, digest


PREAMBLE = """\
You are coding a research instrument. You are estimating the technical
suitability of household activities for large language models, following the
method of Eloundou, Manning, Mishkin and Rock (2023), adapted to the ATUS
activity lexicon.

You are not being asked whether people currently do this, or whether they
would want to. You are being asked what is technically possible.

The rubric below is the specification. Follow it exactly. Where it and your
own intuition disagree, the rubric wins.
"""


def system_prompt(rubric_text: str) -> list[dict]:
    """System prompt as content blocks, with a cache breakpoint at the end.

    Preamble and rubric are stable across every call in a run, so the whole
    system block is one cached prefix. Everything that varies per activity
    goes in the user turn, after the breakpoint.
    """
    return [
        {
            "type": "text",
            "text": PREAMBLE + "\n\n---\n\n" + rubric_text,
            "cache_control": {"type": "ephemeral"},
        }
    ]


def user_prompt(activity: Activity) -> str:
    """The per-activity turn. Everything volatile lives here.

    The activity is presented with nothing but its official ATUS code and
    label. In particular the roster's `notes` column is NOT injected: those
    notes are researcher bookkeeping, and several of them state what score is
    expected. Feeding them to the coder would prime the measurement and would
    pre-answer questions the design exists to test (CLAUDE.md §4.4, §4.5).
    """
    lines = [
        "Code the following ATUS Tier 2 activity.",
        "",
        f"ATUS Tier 1 major category: {activity.tier1_code} {activity.tier1_label}",
        f"ATUS Tier 2 code:           {activity.tier2_code}",
        f"ATUS Tier 2 activity:       {activity.tier2_label}",
        "",
        "Remember that this is a Tier 2 code and therefore bundles several "
        "Tier 3 sub-activities with different suitabilities. Enumerate them, "
        "weight them by the time they typically consume, and let that weighting "
        "drive the score.",
        "",
        "The question you are answering is:",
        "",
        CORE_QUESTION,
        "",
        "Return the JSON object required by the rubric.",
    ]
    return "\n".join(lines)


def build_request_body(
    activity: Activity,
    cfg: config.RunConfig,
    rubric_text: str,
    output_format: dict,
) -> dict:
    """The Messages API request body for one coding.

    Shared by both transports so the batch path and the sequential path cannot
    diverge into two subtly different instruments.

    Thinking is left unconfigured: it is on by default and adaptive on Opus 5,
    which is what a judgment task wants. Sampling parameters are not set
    because Opus 5 does not accept them.
    """
    return {
        "model": cfg.model,
        "max_tokens": cfg.max_tokens,
        "system": system_prompt(rubric_text),
        "messages": [{"role": "user", "content": user_prompt(activity)}],
        "output_config": {
            "format": output_format,
            "effort": cfg.effort,
        },
    }


def custom_id(activity: Activity, replicate: int) -> str:
    """Batch custom_id. Results come back unordered and are keyed by this."""
    return f"S-{activity.tier2_code}-r{replicate:02d}"


def parse_custom_id(cid: str) -> tuple[str, int]:
    _, code, rep = cid.split("-", 2)
    return code, int(rep.lstrip("r"))
