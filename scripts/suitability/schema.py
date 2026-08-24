"""Response schema for a single suitability coding.

Passed to the API as `output_config.format` so the model is constrained to
emit exactly this object, and re-validated locally on the way in — a schema
the API enforces still needs checking for the cross-field consistency
conditions the rubric imposes, which JSON Schema cannot express.
"""

from __future__ import annotations

from typing import Any

ELOUNDOU_LABELS = ("E0", "E1", "E2")

BINDING_CONSTRAINTS = (
    "physical_execution",
    "in_person_presence",
    "intrinsic_value_of_doing",
    "judgment_or_trust",
    "information_access",
    "tool_integration",
    "none",
)

# The literal Eloundou question, kept as a named constant so it appears
# verbatim in the prompt, in the schema description, and in the write-up
# without three copies drifting apart.
CORE_QUESTION = (
    "Would access to a large language model reduce the time required for a "
    "person to complete this activity by at least 50 percent, while "
    "maintaining the quality of the result?"
)

CODING_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "time_reduction_ge_50pct": {
            "type": "boolean",
            "description": CORE_QUESTION,
        },
        "eloundou_label": {
            "type": "string",
            "enum": list(ELOUNDOU_LABELS),
            "description": (
                "E0 = no exposure. E1 = direct exposure, a text-in/text-out "
                "LLM alone meets the 50 percent threshold. E2 = exposure only "
                "via additional LLM-powered software built on top of the model."
            ),
        },
        "suitability_0_100": {
            "type": "integer",
            "minimum": 0,
            "maximum": 100,
            "description": (
                "Expected percentage reduction in time spent on this activity "
                "for a competent adult with good access to current LLM tools "
                "and no adoption friction, holding output quality fixed. "
                "50 is exactly the Eloundou threshold."
            ),
        },
        "share_of_activity_addressable_0_100": {
            "type": "integer",
            "minimum": 0,
            "maximum": 100,
            "description": (
                "Of the time typically spent inside this Tier 2 code, the "
                "percentage that sits in sub-activities an LLM could "
                "substantially compress. Weight by time, not by count of "
                "sub-activities."
            ),
        },
        "physical_execution_share_0_100": {
            "type": "integer",
            "minimum": 0,
            "maximum": 100,
            "description": (
                "Of the time typically spent inside this Tier 2 code, the "
                "percentage that is irreducibly physical — hands moving "
                "objects, or bodily presence that is itself the point."
            ),
        },
        "binding_constraint": {
            "type": "string",
            "enum": list(BINDING_CONSTRAINTS),
            "description": (
                "The single factor most responsible for holding the "
                "suitability score down. 'none' only when the score is high."
            ),
        },
        "illustrative_subactivities": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 2,
            "maxItems": 8,
            "description": (
                "The Tier 3 sub-activities actually reasoned over. This is the "
                "audit trail for the Tier 2 bundle, and the raw material for a "
                "later Tier 3 pass."
            ),
        },
        "rationale": {
            "type": "string",
            "description": (
                "Two to four sentences. Must state the binding constraint and "
                "the time-share reasoning behind the score."
            ),
        },
        "confidence_0_100": {
            "type": "integer",
            "minimum": 0,
            "maximum": 100,
            "description": (
                "How confident you are in this coding. Low confidence is a "
                "legitimate answer and is more useful than a confident guess."
            ),
        },
    },
    "required": [
        "time_reduction_ge_50pct",
        "eloundou_label",
        "suitability_0_100",
        "share_of_activity_addressable_0_100",
        "physical_execution_share_0_100",
        "binding_constraint",
        "illustrative_subactivities",
        "rationale",
        "confidence_0_100",
    ],
    "additionalProperties": False,
}

OUTPUT_CONFIG_FORMAT = {"type": "json_schema", "schema": CODING_SCHEMA}


class CodingValidationError(ValueError):
    """A response that the API accepted but the rubric does not."""


def validate_coding(obj: Any) -> dict:
    """Check a decoded response against the schema and the rubric's own rules.

    Returns the object unchanged on success. Raises CodingValidationError
    otherwise, so a bad row fails loudly at parse time rather than quietly
    contaminating an average.
    """
    if not isinstance(obj, dict):
        raise CodingValidationError(f"expected an object, got {type(obj).__name__}")

    missing = [k for k in CODING_SCHEMA["required"] if k not in obj]
    if missing:
        raise CodingValidationError(f"missing required fields: {missing}")

    extra = [k for k in obj if k not in CODING_SCHEMA["properties"]]
    if extra:
        raise CodingValidationError(f"unexpected fields: {extra}")

    if obj["eloundou_label"] not in ELOUNDOU_LABELS:
        raise CodingValidationError(f"bad label: {obj['eloundou_label']!r}")
    if obj["binding_constraint"] not in BINDING_CONSTRAINTS:
        raise CodingValidationError(f"bad constraint: {obj['binding_constraint']!r}")
    if not isinstance(obj["time_reduction_ge_50pct"], bool):
        raise CodingValidationError("time_reduction_ge_50pct must be a boolean")

    for key in (
        "suitability_0_100",
        "share_of_activity_addressable_0_100",
        "physical_execution_share_0_100",
        "confidence_0_100",
    ):
        v = obj[key]
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 100:
            raise CodingValidationError(f"{key} must be an integer in [0, 100], got {v!r}")

    subs = obj["illustrative_subactivities"]
    if not isinstance(subs, list) or not 2 <= len(subs) <= 8:
        raise CodingValidationError("illustrative_subactivities must be a list of 2-8 items")
    if not all(isinstance(s, str) and s.strip() for s in subs):
        raise CodingValidationError("illustrative_subactivities must be non-empty strings")

    if not isinstance(obj["rationale"], str) or not obj["rationale"].strip():
        raise CodingValidationError("rationale must be a non-empty string")

    return obj


def threshold_disagreement(obj: dict) -> bool:
    """True when the continuous score and the binary answer contradict.

    Not an error — the rubric explicitly forbids reconciling these after the
    fact. The rate is reported as a coding-quality diagnostic.
    """
    return (obj["suitability_0_100"] >= 50) != bool(obj["time_reduction_ge_50pct"])
