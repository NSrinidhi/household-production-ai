#!/usr/bin/env python3
"""Fetch the published ATUS activity lexicon and build the Tier 2 roster.

    python scripts/fetch_atus_lexicon.py --download --rebuild
    python scripts/fetch_atus_lexicon.py --check

This is the script that makes `coding/atus_tier2_roster.csv` re-derivable
rather than trusted (CLAUDE.md §6). Nothing in `data/raw/` is committed; run
--download to rebuild it.

Two independent BLS sources are used, and they cross-check each other:

  lexiconnoex<YEAR>.pdf   the lexicon proper. Parsed with `pdftotext -table`,
                          which renders the three tiers at fixed indents
                          (0 / 18 / 32). This is where the Tier 2 LABELS come
                          from.
  lexiconwex<YEAR>.xls    every 6-digit activity code, one per row. Truncating
                          to four digits gives the Tier 2 code SET
                          independently of the PDF layout.

If the two disagree the script refuses to write a roster. Reading the XLS
needs `xlrd`; without it the cross-check is skipped and the PDF parse stands
alone, which is weaker but still works.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suitability import config  # noqa: E402

LEXICON_YEAR = 2025
BASE = "https://www.bls.gov/tus/lexicons"
PDF_URL = f"{BASE}/lexiconnoex{LEXICON_YEAR}.pdf"
XLS_URL = f"{BASE}/lexiconwex{LEXICON_YEAR}.xls"

# bls.gov rejects the default urllib user agent.
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

RAW_DIR = config.DATA_DIR / "raw"
PROVENANCE_JSON = config.CODING_DIR / "atus_tier2_roster.provenance.json"

# `pdftotext -table` puts each tier at a fixed left edge. Verified against the
# 2025 lexicon: 18 majors at 0, 110 Tier 2 at 18, 465 Tier 3 at 32.
INDENT_MAJOR, INDENT_TIER2, INDENT_TIER3 = 0, 18, 32

CODE_LINE = re.compile(r"^( *)(\d{2})\s\s+(\S.*?)\s*$")

# Scope is a pure function of the ATUS major category, so the roster is fully
# reproducible from the lexicon. It is a downstream analysis filter, not part
# of the coding: the pipeline scores every real activity regardless.
SCOPE_BY_MAJOR = {
    "01": "personal_or_leisure",
    "02": "household_production",
    "03": "household_production",
    "04": "nonmarket_other",
    "05": "market_work",
    "06": "personal_or_leisure",
    "07": "household_production",
    "08": "household_production",
    "09": "household_production",
    "10": "household_production",
    "11": "personal_or_leisure",
    "12": "personal_or_leisure",
    "13": "personal_or_leisure",
    "14": "personal_or_leisure",
    "15": "nonmarket_other",
    "16": "household_production",
    "18": "travel",
    "50": "data_code",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / url.rsplit("/", 1)[-1]
    print(f"downloading {url}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as resp, dest.open("wb") as f:
        f.write(resp.read())
    print(f"  -> {dest} ({dest.stat().st_size:,} bytes, sha256={sha256(dest)[:12]})")
    return dest


# ---------------------------------------------------------------------------
# PDF: tier labels
# ---------------------------------------------------------------------------


def parse_pdf(path: Path) -> tuple[dict[str, str], dict[str, str], int]:
    """Return (majors, tier2, n_tier3) from the lexicon PDF.

    `-table` rather than `-layout`: the plain layout mode drifts between pages,
    putting Tier 2 codes at column 0 on some pages and column 18 on others,
    which makes indent-based tier assignment unsafe.
    """
    try:
        out = subprocess.run(
            ["pdftotext", "-table", str(path), "-"], capture_output=True, check=True
        )
    except FileNotFoundError:
        raise SystemExit(
            "pdftotext not found on PATH. It ships with poppler-utils / xpdf, "
            "and the LaTeX workflow in CLAUDE.md §8 already uses it."
        )

    text = out.stdout.decode("utf-8", errors="replace")

    majors: dict[str, str] = {}
    tier2: dict[str, str] = {}
    n_tier3 = 0
    current_major: str | None = None

    for line in text.splitlines():
        m = CODE_LINE.match(line)
        if not m:
            continue
        indent, code, label = len(m.group(1)), m.group(2), m.group(3)
        label = re.sub(r"\s{2,}.*$", "", label).strip()

        if indent == INDENT_MAJOR:
            current_major = code
            majors[code] = label
        elif indent == INDENT_TIER2:
            if current_major is None:
                raise SystemExit(f"Tier 2 code {code} before any major category")
            tier2[current_major + code] = label
        elif indent == INDENT_TIER3:
            n_tier3 += 1

    if not tier2:
        raise SystemExit(
            "parsed no Tier 2 rows. The lexicon layout has probably changed; "
            "inspect `pdftotext -table` output and update the indent constants."
        )
    return majors, tier2, n_tier3


# ---------------------------------------------------------------------------
# XLS: independent code set
# ---------------------------------------------------------------------------


def parse_xls(path: Path) -> set[str] | None:
    """Tier 2 code set from the 6-digit codes. None if xlrd is unavailable."""
    try:
        import xlrd
    except ImportError:
        print(
            "  note: xlrd not installed, skipping the XLS cross-check.\n"
            "        pip install xlrd  (or: uv run --with xlrd ...)"
        )
        return None

    book = xlrd.open_workbook(str(path))
    sheet = next(
        (book.sheet_by_name(n) for n in book.sheet_names() if "Lexicon" in n),
        book.sheet_by_index(0),
    )
    codes = set()
    for r in range(sheet.nrows):
        v = str(sheet.cell_value(r, 0)).strip()
        if len(v) == 6 and v.isdigit():
            codes.add(v[:4])
    return codes


def cross_check(tier2: dict[str, str], xls_codes: set[str] | None) -> None:
    if xls_codes is None:
        return
    only_pdf = sorted(set(tier2) - xls_codes)
    only_xls = sorted(xls_codes - set(tier2))
    if only_pdf or only_xls:
        raise SystemExit(
            "PDF and XLS disagree on the Tier 2 code set.\n"
            f"  only in PDF: {only_pdf}\n"
            f"  only in XLS: {only_xls}\n"
            "Refusing to write a roster from sources that do not agree."
        )
    print(f"  cross-check OK: PDF and XLS agree on all {len(xls_codes)} Tier 2 codes")


# ---------------------------------------------------------------------------
# Roster
# ---------------------------------------------------------------------------

COLUMNS = ["tier2_code", "tier1_code", "tier1_label", "tier2_label", "scope", "verified", "notes"]


def existing_notes() -> dict[str, str]:
    """Preserve hand-written notes across a rebuild."""
    if not config.ROSTER_CSV.exists():
        return {}
    with config.ROSTER_CSV.open(newline="", encoding="utf-8") as f:
        return {
            r["tier2_code"]: r.get("notes", "")
            for r in csv.DictReader(f)
            if r.get("notes", "").strip()
        }


def build_rows(majors: dict[str, str], tier2: dict[str, str]) -> list[dict]:
    notes = existing_notes()
    rows = []
    for code in sorted(tier2):
        major = code[:2]
        scope = SCOPE_BY_MAJOR.get(major)
        if scope is None:
            raise SystemExit(
                f"major {major} has no scope mapping; add it to SCOPE_BY_MAJOR"
            )
        rows.append(
            {
                "tier2_code": code,
                "tier1_code": major,
                "tier1_label": majors.get(major, ""),
                "tier2_label": tier2[code],
                "scope": scope,
                "verified": "yes",
                "notes": notes.get(code, ""),
            }
        )
    return rows


def write_roster(rows: list[dict]) -> None:
    config.CODING_DIR.mkdir(parents=True, exist_ok=True)
    with config.ROSTER_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} Tier 2 codes to {config.ROSTER_CSV}")


def write_provenance(pdf: Path, xls: Path | None, rows: list[dict], n_tier3: int) -> None:
    prov = {
        "lexicon_year": LEXICON_YEAR,
        "retrieved": date.today().isoformat(),
        "sources": [
            {"url": PDF_URL, "file": pdf.name, "sha256": sha256(pdf)},
            *(
                [{"url": XLS_URL, "file": xls.name, "sha256": sha256(xls)}]
                if xls and xls.exists()
                else []
            ),
        ],
        "counts": {
            "tier1_majors": len({r["tier1_code"] for r in rows}),
            "tier2_codes": len(rows),
            "tier3_codes": n_tier3,
        },
        "note": (
            "Rebuild with: python scripts/fetch_atus_lexicon.py --download --rebuild"
        ),
    }
    PROVENANCE_JSON.write_text(json.dumps(prov, indent=2) + "\n", encoding="utf-8")
    print(f"wrote provenance to {PROVENANCE_JSON}")


def check(tier2: dict[str, str]) -> int:
    """Diff the parsed lexicon against the roster on disk."""
    from suitability import roster as roster_mod

    have = {a.tier2_code: a.tier2_label for a in roster_mod.load_roster()}
    missing = sorted(set(tier2) - set(have))
    extra = sorted(set(have) - set(tier2))
    mismatched = sorted(
        c for c in set(have) & set(tier2) if _norm(have[c]) != _norm(tier2[c])
    )

    print(f"roster:  {len(have)} Tier 2 codes")
    print(f"lexicon: {len(tier2)} Tier 2 codes\n")

    for title, codes, fmt in (
        ("IN LEXICON, NOT IN ROSTER", missing, lambda c: f"  {c}  {tier2[c]}"),
        ("IN ROSTER, NOT IN LEXICON", extra, lambda c: f"  {c}  {have[c]}"),
        (
            "LABEL MISMATCH",
            mismatched,
            lambda c: f"  {c}\n    roster:  {have[c]}\n    lexicon: {tier2[c]}",
        ),
    ):
        if codes:
            print(f"{title} ({len(codes)}):")
            for c in codes:
                print(fmt(c))
            print()

    if not (missing or extra or mismatched):
        print("clean - roster matches the lexicon.")
        return 0
    print("Roster does not match. Re-run with --rebuild.")
    return 1


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--download", action="store_true", help="fetch both lexicon files into data/raw/")
    p.add_argument("--rebuild", action="store_true", help="regenerate coding/atus_tier2_roster.csv")
    p.add_argument("--check", action="store_true", help="diff the lexicon against the roster")
    p.add_argument("--pdf", type=Path, help="local lexicon PDF instead of downloading")
    p.add_argument("--xls", type=Path, help="local lexicon XLS for the cross-check")
    args = p.parse_args(argv)

    if not (args.download or args.rebuild or args.check):
        p.error("nothing to do; pass --download, --rebuild and/or --check")

    pdf, xls = args.pdf, args.xls
    if args.download:
        pdf = download(PDF_URL, RAW_DIR)
        try:
            xls = download(XLS_URL, RAW_DIR)
        except Exception as e:  # the cross-check is a bonus, not a requirement
            print(f"  warning: could not fetch the XLS cross-check ({e})")

    if pdf is None:
        found = sorted(RAW_DIR.glob("lexiconnoex*.pdf"))
        if not found:
            p.error("no lexicon PDF in data/raw/; run --download or pass --pdf")
        pdf = found[-1]
        print(f"using {pdf}")
    if xls is None:
        found = sorted(RAW_DIR.glob("lexiconwex*.xls"))
        xls = found[-1] if found else None

    majors, tier2, n_tier3 = parse_pdf(pdf)
    print(f"parsed {len(majors)} majors, {len(tier2)} Tier 2, {n_tier3} Tier 3 codes")
    cross_check(tier2, parse_xls(xls) if xls and xls.exists() else None)

    if args.rebuild:
        rows = build_rows(majors, tier2)
        write_roster(rows)
        write_provenance(pdf, xls, rows, n_tier3)

    if args.check:
        return check(tier2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
