# Suitability pipeline — review notes

> **Branch-only.** This file lives on `suitability-pipeline` and is
> deliberately not on `main`. Delete it before merging the branch, or it will
> ride along. It is working material: once the code has been reviewed, most of
> it is spent.
>
> Durable design rationale lives in `docs/suitability-design.md`, which *is*
> on `main`.

Started 2026-08-23. **Nothing in this pipeline has been run against the API.**

---

## 1. Review this first

Priority-ordered. The first two are where a mistake would be invisible in the
output.

**1. `coding/rubric.md` — this is the instrument.** Everything else is
plumbing. It is loaded verbatim as the system prompt, so every word is
load-bearing in a way ordinary documentation is not. Read it as though you
were the coder being instructed. Specifically:

- §1's E0/E1/E2 definitions and the four E0 triggers.
- §2's score anchors (0 / 10 / 25 / 50 / 75 / 90+). These set where the mass
  of the distribution lands and they are asserted, not calibrated.
- §3's instruction to ignore adoption friction. If you disagree with this,
  everything downstream changes.

**2. The prompt as actually sent.** Not the code that builds it — the output.

```bash
python scripts/score_suitability.py
head -1 data/derived/suitability_raw.dryrun.jsonl | python -m json.tool
```

Read the `system` block and `messages[0].content`. Confirm nothing in there
tells the coder what answer to give. This is not paranoia; see §3.2.

**3. `scripts/suitability/validity.py` — the pre-registered predictions.**
The five `GROUPS` and nine `PREDICTIONS` are judgments about what the answer
should look like. If you disagree with any of them, change them **before the
first live run**. Changing them afterwards makes them post-hoc and they stop
being evidence of anything.

**4. `SCOPE_BY_MAJOR` in `scripts/fetch_atus_lexicon.py`.** The assignment of
ATUS majors to scope buckets. Debatable calls: major 03 (caring for household
members) → `household_production`, major 04 (nonhousehold members) →
`nonmarket_other`, major 15 (volunteering) → `nonmarket_other`. This only
affects filtering, never the coding — every real activity is scored regardless
— but it will drive how results get sliced.

**5. `scripts/suitability/schema.py`.** The response fields. Adding a field
later means re-running everything, so it is cheaper to decide now whether
anything is missing.

---

## 2. Untested surfaces

The whole live API path has never executed. Specifically untested:

- Batch submission, polling, and result collection (`runner.submit_batches`,
  `await_batches`, `collect_batches`). Written from the SDK docs, never run.
- Whether `MessageCreateParamsNonStreaming` accepts `output_config` in a batch
  request. It should — it is an ordinary create param — but it is unverified.
- `max_tokens=4000` against adaptive thinking. Thinking tokens are billed
  against `max_tokens`, so a long deliberation could truncate the JSON. The
  runner records that as `invalid_coding: response hit max_tokens` rather than
  crashing, so truncation shows up as failed calls, not silence. **If the
  smoke run shows any of these, raise `max_tokens` before the full run.**
- Rate limits and real cost. The `~$10.71` estimate is a char-count heuristic
  before prompt caching, and could be off by a factor of two either way.

Tested: roster parsing, prompt construction, schema validation, aggregation
(on synthetic records), and all five validity checks (on synthetic scores).

**Do a smoke run before the full one**, and actually read the rationales:

```bash
python scripts/score_suitability.py --live --transport sequential --only 0201 0209 1102 --replicates 3
```

`0201` (Housework) should score low, `0209` (Household Management) high,
`1102` (Waiting associated with eating & drinking) at the floor. If those come
out sensibly and the rationales show real reasoning about time shares rather
than restating the activity label, the rubric is working.

---

## 3. Pain points and near-misses

Written plainly because the failure modes recur. Note that the commit messages
on `main` describe several of these too — moving this file off `main` does not
remove that record.

### 3.1 The number of activities — wrong three times

The count went 117 → 94 → 110 / 90. Sequence:

1. First pass, `coding/atus_tier2_roster.csv` was built by typing the ATUS
   lexicon **from memory** rather than downloading it. 117 rows.
2. Reported "94 activities", which was 117 minus travel and data codes — a
   scoped count presented as if it were a lexicon fact.
3. After downloading the actual lexicon: **110** Tier 2 codes, of which **90**
   are in the default scope.

The memory version had 8 invented codes, 1 missing code, and 48 label
mismatches. Several were substantive, not cosmetic:

- `0702` is "Researching Purchases", not "Comparison Shopping".
- Major 09 is six "(not done by self)" codes, not the nine service-use codes
  that had been invented.
- `0904` is "Lawn & Garden Services (not done by self)" — it had been entered
  as a waiting code, and had silently corrupted a validity group and one
  pre-registered prediction.
- `1508` was missing entirely; three of the `50xx` data codes do not exist.

**Root cause:** a data file was generated from recall instead of from a
source, then flagged `verified=no` rather than fixed. A flag is not a
substitute for correctness — it moves the problem downstream and hopes
someone reads the flag.

**Guard now in place:** the roster is generated by
`scripts/fetch_atus_lexicon.py` from two BLS files that cross-check each
other, and the script refuses to write if they disagree. Provenance is in
`coding/atus_tier2_roster.provenance.json`.

**What to watch:** if anyone hand-edits the roster CSV, the provenance file
silently becomes a lie. Re-run `--check` after any edit.

### 3.2 The prompt was leaking the expected answer

The roster has a `notes` column for researcher bookkeeping. The first version
of `prompts.user_prompt` injected it into the prompt. Two of those notes said
`expected high S_j`, and one handed the coder the planning-and-coordination
gender hypothesis.

So the instrument would have been telling the coder what to conclude, on
exactly the activities the project cares most about, and would have produced
entirely plausible-looking numbers.

This is the most dangerous bug class here: no failed assertion, no odd-looking
output, just a quietly contaminated measurement. It was caught only because a
question prompted a re-read of the code.

**Guard now in place:** `notes` is never injected; the coder sees only the
official ATUS code and label. The leading text was also stripped from the CSV
so it cannot leak back if someone re-adds injection. There is no automated
test — checking the dry-run payload by eye (§1.2) is the check.

### 3.3 The lexicon PDF does not parse the obvious way

`pdftotext -layout` renders the three tiers at *inconsistent* indents: Tier 2
codes appear at column 0 on some pages and column 18 on others, and page
headers shift too. Indent-based tier assignment on `-layout` output silently
misclassifies rows.

`pdftotext -table` renders them at fixed indents — 0 / 18 / 32 — across the
whole document. That is what `parse_pdf` keys on, via `INDENT_MAJOR`,
`INDENT_TIER2`, `INDENT_TIER3`.

**Fragility:** those constants are properties of the 2025 PDF's typesetting,
not of the lexicon. A future year could shift them. The parse raises if it
finds *zero* Tier 2 rows, but a *partial* parse is the failure to fear — which
is what the XLS cross-check exists to catch.

Note the installed `pdftotext` here is Xpdf 4.00, not poppler, so `-bbox` and
`-bbox-layout` are unavailable.

### 3.4 Codes are identifiers, not meanings

`validity.py` references activities by number. `0904` meant something
different from what was assumed, and nothing caught it until the labels were
printed next to the codes. ATUS codes can also change meaning across lexicon
years while keeping their number.

**No automated guard exists for this.** After any lexicon-year change,
re-print the group memberships with labels and read them:

```bash
python -c "import sys; sys.path.insert(0,'scripts'); from suitability import roster, validity; r={a.tier2_code:a.tier2_label for a in roster.load_roster()}; [print(g, c, r.get(c,'MISSING')) for g,cs in validity.GROUPS.items() for c in cs]"
```

### 3.5 Environment friction (Windows)

- The console is cp1252; printing non-ASCII raises `UnicodeEncodeError`. Set
  `PYTHONIOENCODING=utf-8`. Printed strings in `validity.py` are deliberately
  ASCII-only for this reason.
- The `py` launcher does not resolve the `#!/usr/bin/env python3` shebang
  against the uv-managed CPython. Use the interpreter path directly, or
  `uv run`.
- The XLS cross-check needs `xlrd` — the lexicon is `.xls` (BIFF), which
  openpyxl cannot read. `uv run --with xlrd python scripts/fetch_atus_lexicon.py ...`
  avoids installing it permanently.

---

## 4. Log

Append dated entries. Don't rewrite history here — a superseded entry is more
useful than a tidy one.

### 2026-08-23 — pipeline scaffolded

- `aaedded` — pipeline: rubric, roster, schema, both transports, aggregation.
  Roster typed from memory, flagged `verified=no`. Default scope was the
  household block only. Prompt injected the `notes` column.
- `1769b9d` — stopped injecting `notes` (§3.2); default scope widened to every
  real activity; added pre-registered validity checks.
- `15b1d09` — roster rebuilt from the 2025 BLS lexicon (§3.1). PDF and XLS
  agree on all 110 Tier 2 codes.
- `0f5d0ce` — decision log and review guide.
- `335980e` — docs split: durable rationale to `docs/suitability-design.md` on
  `main`, this file branch-only.

Open: rubric anchors uncalibrated; validity predictions not yet reviewed by
SN; nothing run against the API.
