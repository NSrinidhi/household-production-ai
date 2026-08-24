#!/usr/bin/env python3
"""Fetch the published ATUS activity lexicon and reconcile the Tier 2 roster.

    python scripts/fetch_atus_lexicon.py --download
    python scripts/fetch_atus_lexicon.py --check

`coding/atus_tier2_roster.csv` is currently a HAND-ENTERED DRAFT — every row
carries verified=no. It has not been reconciled against the BLS lexicon, and
at least the 18xx travel block is known to be uncertain. This script exists so
that the roster is re-derivable rather than trusted, per CLAUDE.md §6 ("all
raw data must be re-derivable by a committed script").

Do not put S_j values into the proposal until --check runs clean and the
verified column has been flipped to yes.

PDF parsing shells out to `pdftotext`, which the LaTeX workflow already
depends on. A CSV or TSV lexicon is parsed directly.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suitability import config, roster  # noqa: E402

# NOT VERIFIED. BLS publishes the lexicon from https://www.bls.gov/tus/lexicons.htm
# and the file naming has changed across survey years. Confirm the current URL
# on that page before relying on the default, and pass --url to override.
DEFAULT_LEXICON_URL = "https://www.bls.gov/tus/lexicons/lexiconnoex2023.pdf"

RAW_DIR = config.DATA_DIR / "raw"

# Tier 2 rows in the lexicon look like "0201 Housework" — a four-digit code
# not ending in the two-digit Tier 3 suffix, followed by a label.
TIER2_LINE = re.compile(r"^\s*(\d{4})\s+(\S.*?)\s*$")


def download(url: str, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / url.rsplit("/", 1)[-1]
    print(f"downloading {url}")
    with urllib.request.urlopen(url) as resp, dest.open("wb") as f:
        f.write(resp.read())
    print(f"  -> {dest} ({dest.stat().st_size} bytes)")
    return dest


def extract_text(path: Path) -> str:
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8", errors="replace")
    try:
        out = subprocess.run(
            ["pdftotext", "-layout", str(path), "-"],
            capture_output=True,
            check=True,
        )
    except FileNotFoundError:
        raise SystemExit(
            "pdftotext not found on PATH. Install poppler-utils, or pass a "
            "CSV/TSV lexicon with --file."
        )
    return out.stdout.decode("utf-8", errors="replace")


def parse_tier2(text: str) -> dict[str, str]:
    """Pull {tier2_code: label} out of the lexicon text.

    Deliberately conservative: it returns what it is confident about and lets
    --check report the difference, rather than silently rewriting the roster
    from a half-parsed PDF.
    """
    found: dict[str, str] = {}
    for line in text.splitlines():
        m = TIER2_LINE.match(line)
        if not m:
            continue
        code, label = m.group(1), m.group(2)
        label = re.sub(r"\s{2,}.*$", "", label).strip()
        if len(label) < 3:
            continue
        found.setdefault(code, label)
    return found


def check(lexicon: dict[str, str]) -> int:
    """Diff the parsed lexicon against the roster. Returns an exit code."""
    rows = roster.load_roster()
    have = {a.tier2_code: a.tier2_label for a in rows}

    missing = sorted(set(lexicon) - set(have))
    extra = sorted(set(have) - set(lexicon))
    mismatched = sorted(
        code
        for code in set(have) & set(lexicon)
        if _norm(have[code]) != _norm(lexicon[code])
    )

    print(f"roster:  {len(have)} Tier 2 codes")
    print(f"lexicon: {len(lexicon)} Tier 2 codes parsed\n")

    if missing:
        print(f"IN LEXICON, NOT IN ROSTER ({len(missing)}):")
        for c in missing:
            print(f"  {c}  {lexicon[c]}")
        print()
    if extra:
        print(f"IN ROSTER, NOT IN LEXICON ({len(extra)}):")
        for c in extra:
            print(f"  {c}  {have[c]}")
        print()
    if mismatched:
        print(f"LABEL MISMATCH ({len(mismatched)}):")
        for c in mismatched:
            print(f"  {c}")
            print(f"    roster:  {have[c]}")
            print(f"    lexicon: {lexicon[c]}")
        print()

    if not (missing or extra or mismatched):
        print("clean — roster matches the lexicon. Flip verified to yes.")
        return 0

    print(
        "Roster does not match. Reconcile by hand — this file is a settled "
        "research object and should not be machine-overwritten (CLAUDE.md §7)."
    )
    return 1


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--download", action="store_true", help="fetch the lexicon into data/raw/")
    p.add_argument("--check", action="store_true", help="diff a local lexicon against the roster")
    p.add_argument("--url", default=DEFAULT_LEXICON_URL, help="lexicon URL (VERIFY THIS)")
    p.add_argument("--file", type=Path, help="use this local lexicon file instead of downloading")
    args = p.parse_args(argv)

    if not (args.download or args.check):
        p.error("nothing to do; pass --download and/or --check")

    path = args.file
    if args.download:
        path = download(args.url, RAW_DIR)

    if args.check:
        if path is None:
            candidates = sorted(RAW_DIR.glob("lexicon*"))
            if not candidates:
                p.error("no lexicon in data/raw/; run --download first or pass --file")
            path = candidates[-1]
            print(f"using {path}")
        return check(parse_tier2(extract_text(path)))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
