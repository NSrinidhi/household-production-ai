"""Load and filter the ATUS Tier 2 activity roster."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from . import config


@dataclass(frozen=True)
class Activity:
    """One ATUS Tier 2 activity code — the unit of analysis, j."""

    tier2_code: str
    tier1_code: str
    tier1_label: str
    tier2_label: str
    scope: str
    verified: bool
    notes: str

    @property
    def display(self) -> str:
        return f"{self.tier2_code} {self.tier2_label}"


def load_roster(path: Path | None = None) -> list[Activity]:
    path = path or config.ROSTER_CSV
    if not path.exists():
        raise FileNotFoundError(
            f"roster not found at {path}. "
            "Run scripts/fetch_atus_lexicon.py to rebuild it from the "
            "published lexicon."
        )

    rows: list[Activity] = []
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            code = (r.get("tier2_code") or "").strip()
            if not code:
                continue
            rows.append(
                Activity(
                    tier2_code=code,
                    tier1_code=(r.get("tier1_code") or "").strip(),
                    tier1_label=(r.get("tier1_label") or "").strip(),
                    tier2_label=(r.get("tier2_label") or "").strip(),
                    scope=(r.get("scope") or "").strip(),
                    verified=(r.get("verified") or "").strip().lower() in ("yes", "true", "1"),
                    notes=(r.get("notes") or "").strip(),
                )
            )

    codes = [a.tier2_code for a in rows]
    dupes = {c for c in codes if codes.count(c) > 1}
    if dupes:
        raise ValueError(f"duplicate Tier 2 codes in roster: {sorted(dupes)}")

    return rows


def select(cfg: config.RunConfig, roster: list[Activity] | None = None) -> list[Activity]:
    """Apply the run's scope filter and explicit code list."""
    roster = roster if roster is not None else load_roster()

    if cfg.only_codes:
        wanted = set(cfg.only_codes)
        chosen = [a for a in roster if a.tier2_code in wanted]
        missing = wanted - {a.tier2_code for a in chosen}
        if missing:
            raise ValueError(f"codes not in roster: {sorted(missing)}")
        return chosen

    return [a for a in roster if a.scope in cfg.scopes]


def unverified(roster: list[Activity]) -> list[Activity]:
    """Rows not yet reconciled against the published ATUS lexicon."""
    return [a for a in roster if not a.verified]
