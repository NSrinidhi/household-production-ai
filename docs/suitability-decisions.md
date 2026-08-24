# Suitability instrument — decision log and review guide

Companion to the $S_j$ coding pipeline in `scripts/` and `coding/`. Started
2026-08-23, on branch `suitability-pipeline`.

**Nothing in this pipeline has been run against the API.** Every number below
describes what the code *will* do, not what it did.

---

## 0. What lives where

Four places carry "why", and they are not redundant if you keep the scopes
straight. Duplicating between them is how they rot.

| Where | Scope | Half-life |
|---|---|---|
| Inline code comments | Why *this line* is written this way | as long as the line |
| `coding/rubric.md` | Why *this coding rule*. The instrument itself — this is methods-section material | long |
| `scripts/README.md` | How to *run* it and what comes out. Reference, not rationale | long |
| **This file** | Why *this design*, what went wrong getting here, what to distrust | long, append-only |
| Commit messages | Why *this change*, at the moment it was made | permanent, but not browsable |

If you find yourself explaining a coding rule here, it belongs in the rubric —
the rubric is loaded verbatim as the model's system prompt, so anything
written there actually changes the measurement. This file changes nothing.

Sections 1–3 are the review guide; read them once, against the code, and
they're largely spent. Sections 4–6 are durable. Section 7 is the running log
— append, don't rewrite.

---

## 1. Review this first

Priority-ordered. The first two are where a mistake would be invisible in the
output.

**1. `coding/rubric.md` — this is the instrument.** Everything else is
plumbing. It is loaded verbatim as the system prompt, so every word is
load-bearing in a way ordinary documentation is not. Read it as though you
were the coder being instructed. Specifically:

- §1's E0/E1/E2 definitions and the four E0 triggers.
- §2's score anchors (0 / 10 / 25 / 50 / 75 / 90+). These are mine and they
  are consequential — they set where the mass of the distribution lands.
- §3's instruction to ignore adoption friction. If you disagree with this,
  everything downstream changes.

**2. The prompt as actually sent.** Not the code that builds it — the output.

```bash
python scripts/score_suitability.py
head -1 data/derived/suitability_raw.dryrun.jsonl | python -m json.tool
```

Read the `system` block and the `messages[0].content`. Confirm nothing in
there tells the coder what answer to give. This is not paranoia; see §3.2.

**3. `scripts/suitability/validity.py` — the pre-registered predictions.**
The five `GROUPS` and nine `PREDICTIONS` are my judgments about what the
answer should look like. If you disagree with any of them, change them
**before the first live run**. Changing them afterwards makes them post-hoc
and they stop being evidence of anything.

**4. `SCOPE_BY_MAJOR` in `scripts/fetch_atus_lexicon.py`.** My assignment of
ATUS majors to scope buckets. Debatable calls: major 03 (caring for household
members) → `household_production`, major 04 (nonhousehold members) →
`nonmarket_other`, major 15 (volunteering) → `nonmarket_other`. This only
affects filtering, never the coding — every real activity is scored
regardless — but it will drive how results get sliced.

**5. `scripts/suitability/schema.py`.** The response fields. Adding a field
later means re-running everything, so it's cheaper to decide now whether
anything is missing.

---

## 2. Untested surfaces

The whole live API path has never executed. Specifically untested:

- Batch submission, polling, and result collection (`runner.submit_batches`,
  `await_batches`, `collect_batches`). Written from the SDK docs, never run.
- Whether `MessageCreateParamsNonStreaming` accepts `output_config` in a batch
  request. It should — it's an ordinary create param — but it is unverified.
- `max_tokens=4000` against adaptive thinking. Thinking tokens are billed
  against `max_tokens`, so a long deliberation could truncate the JSON. The
  runner records that as `invalid_coding: response hit max_tokens` rather than
  crashing, so a truncation shows up as failed calls, not silence. **If the
  smoke run shows any of these, raise `max_tokens` before the full run.**
- Rate limits and real cost. The `~$10.71` estimate is a char-count heuristic
  before prompt caching, and could be off by a factor of two either way.

Tested: roster parsing, prompt construction, schema validation, aggregation
(on synthetic records), and all five validity checks (on synthetic scores).

**Do a smoke run before the full one**, and actually read the rationales:

```bash
python scripts/score_suitability.py --live --transport sequential --only 0201 0209 1102 --replicates 3
```

`0201` should score low, `0209` high, `1102` at the floor. If those three come
out sensibly and the rationales show real reasoning about time shares rather
than restating the activity label, the rubric is working.

---

## 3. Pain points and near-misses

Written plainly because the failure modes recur.

### 3.1 The number of activities — got it wrong three times

The count went 117 → 94 → 110 / 90. Sequence:

1. First pass, I built `coding/atus_tier2_roster.csv` by typing the ATUS
   lexicon **from memory** rather than downloading it. 117 rows.
2. Reported "94 activities", which was 117 minus travel and data codes — a
   scoped count presented as if it were a lexicon fact.
3. On being told to download the actual lexicon: **110** Tier 2 codes, of
   which **90** are in the default scope.

The memory version was wrong in 8 invented codes, 1 missing code, and 48 label
mismatches. Some were substantive, not cosmetic:

- `0702` is "Researching Purchases", not "Comparison Shopping".
- Major 09 is six "(not done by self)" codes, not the nine service-use codes
  I had invented.
- `0904` is "Lawn & Garden Services (not done by self)" — I had it as a
  waiting code, and it had silently corrupted a validity group and one
  pre-registered prediction.
- `1508` was missing entirely; three of my `50xx` data codes don't exist.

**Root cause:** I generated a data file from recall instead of from a source,
and then flagged it `verified=no` rather than fixing it. A flag is not a
substitute for correctness — it just moves the problem downstream and hopes
someone reads the flag.

**Guard now in place:** the roster is generated by
`scripts/fetch_atus_lexicon.py` from two BLS files that cross-check each
other, and the script refuses to write if they disagree. Provenance (URLs,
retrieval date, SHA-256 of each source) is in
`coding/atus_tier2_roster.provenance.json`.

**What to watch:** if anyone ever hand-edits the roster CSV, the provenance
file silently becomes a lie. Re-run `--check` after any edit.

### 3.2 The prompt was leaking the expected answer

The roster has a `notes` column for researcher bookkeeping. The first version
of `prompts.user_prompt` injected it into the prompt. Two of those notes said
`expected high S_j`, and one handed the coder the planning-and-coordination
gender hypothesis.

So the instrument would have been telling the coder what to conclude, on
exactly the activities the project cares most about, and it would have
produced entirely plausible-looking numbers.

This is the most dangerous bug class here, because there is no failed
assertion and no odd-looking output — just a quietly contaminated measurement.
It was caught only because a question prompted a re-read of the code.

**Guard now in place:** `notes` is never injected; the coder sees only the
official ATUS code and label. The leading text was also stripped from the CSV
so it cannot leak back if someone re-adds injection. There is no automated
test for this — checking the dry-run payload by eye (§1.2) is the check.

### 3.3 The lexicon PDF does not parse the obvious way

`pdftotext -layout` renders the three tiers at *inconsistent* indents: Tier 2
codes appear at column 0 on some pages and column 18 on others, and page
headers shift too. Indent-based tier assignment on `-layout` output silently
misclassifies rows.

`pdftotext -table` renders them at fixed indents — 0 / 18 / 32 — across the
whole document. That is what `parse_pdf` keys on, and the constants are
`INDENT_MAJOR`, `INDENT_TIER2`, `INDENT_TIER3`.

**Fragility:** those constants are properties of the 2025 PDF's typesetting,
not of the lexicon. A future year could shift them. The parse raises if it
finds *zero* Tier 2 rows, but a *partial* parse is the failure to fear — which
is what the XLS cross-check exists to catch.

Note also the installed `pdftotext` here is Xpdf 4.00, not poppler, so
`-bbox` / `-bbox-layout` are unavailable.

### 3.4 Roughly a quarter of Tier 2 is bookkeeping

Of the 90 in-scope codes: **16** are `n.e.c.` residuals, **6** are "Waiting
Associated with …", **5** are "Security Procedures Rel. to …". That leaves
**63** substantive activities.

They are scored anyway — dropping them would be a judgment applied before
measurement — but don't let them into summary statistics unweighted, and treat
a high score on any of them as a signal that something is wrong.

### 3.5 Codes are identifiers, not meanings

`validity.py` references activities by number. `0904` meant something
different from what I assumed, and nothing caught it until I printed the
labels next to the codes. ATUS codes can also change meaning across lexicon
years while keeping their number.

**No automated guard exists for this.** After any lexicon-year change,
re-print the group memberships with labels and read them.

### 3.6 Environment friction (Windows)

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

## 4. Design decisions

Grouped by what they'd cost to change later.

### Expensive to change (re-run everything)

**Tier 2, scored raw, nothing collapsed.** Your call, and it departs from
`CLAUDE.md` §6, which specifies a hybrid Tier 2 / Tier 3 grain rule for the
~24-item task roster. The tension is real and worth stating in the write-up:
Tier 2 bundles heterogeneous sub-activities, so a single score is a
time-weighted average of things that should be scored apart. Mitigated, not
solved — every call reports `share_of_activity_addressable_0_100`,
`physical_execution_share_0_100`, and the Tier 3 sub-activities reasoned over,
so the heterogeneity is visible rather than hidden. Low `label_agreement` is
the diagnostic for which codes want a Tier 3 pass. `coding/task_roster.csv` —
the settled 24-item hybrid roster — is untouched.

**The whole lexicon, not the household subset.** Restricting to
`household_production` would apply a researcher judgment *before* measurement,
and would strip the contrast (office work, leisure, personal care) that the
validity checks need to say anything. `--scope household` remains as a
post-hoc analysis filter.

**Continuous score and discrete label, both, never blended.** The Eloundou
label aggregated across replicates gives $\alpha/\beta/\zeta$; the continuous
score averaged gives $S_j$. Two routes to a continuous measure. Kept separate
because if they disagree that is a finding about the instrument, not noise.
`CLAUDE.md` §6 requires continuous scoring; the discrete label is what makes
the instrument comparable to the published one.

**Adoption cost excluded.** The rubric scores the technical frontier with no
adoption friction, because $c_{ij}$ is a separate household-indexed term the
survey measures. Folding it in would double-count it and collapse the
potential/realized decomposition the project exists to estimate.

**Five replicates.** Not primarily noise reduction — the dispersion *is* a
measurement, the analogue of inter-coder disagreement in a human coding team,
which is why `S_j_sd` and `label_agreement` are columns rather than discarded
intermediates. Note this addresses variance, not bias: five replicates
agreeing with each other is not evidence they are right.

There is no temperature parameter to tune — Opus 5 removed it (passing it
returns 400), so replicate variation is ordinary sampling nondeterminism.

### Cheap to change

**Model pinned to `claude-opus-5`, recorded on every row.** The instrument's
identity is "what does this specific model judge". For the same reason,
server-side refusal fallbacks are deliberately *not* enabled — a silent
fallback to another model would mix two coders inside one column. Refusals are
recorded as failed calls.

**Rubric as a data file, hashed onto every row.** `coding/rubric.md` is loaded
verbatim; its SHA-256 goes in the output. Change the rubric and the scores it
produced remain identifiable. Never copy rubric text into Python.

**One request body, two transports.** `prompts.build_request_body` is shared
by the batch and sequential paths so they cannot drift into two subtly
different instruments.

**Dry run by default.** `--live` is required before anything is sent.

**`scope` is a pure function of the ATUS major**, so the roster regenerates
deterministically from the lexicon. Hand-written `notes` survive a rebuild.

**Prompt caching.** The rubric is byte-identical across a run and sits behind
a cache breakpoint in the system block. Check `usage.cache_read_input_tokens`
in the raw log; if it is zero across a run, something is invalidating the
prefix.

---

## 5. Known gaps

- **No external benchmark.** Every validity check is internal — the model
  against itself, or against groupings I wrote. A systematic bias would pass
  all of them. Closing this needs either a hand-coded subsample (~15–20
  activities, blind, stratified on low `label_agreement`) or a crosswalk to
  the published Eloundou O*NET scores, which is real work and only covers
  activities with market analogues.
- **Rubric anchors are unvalidated.** The 0/10/25/50/75/90 scale in §2 of the
  rubric is asserted, not calibrated.
- **`coding/scores.csv` does not exist yet.** It is written by
  `aggregate_scores.py`.
- **No link to $B_{ij}$.** $O_{ij} = B_{ij} \times S_j$ needs baseline time
  from ATUS, which is a separate extract not yet built.

---

## 6. Rebuilding from scratch

```bash
python scripts/fetch_atus_lexicon.py --download --rebuild --check   # roster from BLS
python scripts/score_suitability.py                                  # dry run, sends nothing
python scripts/score_suitability.py --live --transport batch         # ~450 calls
python scripts/aggregate_scores.py                                   # -> coding/scores.csv
python scripts/validate_scores.py                                    # pre-registered checks
```

---

## 7. Log

Append dated entries. Don't rewrite history here — a superseded entry is more
useful than a tidy one.

### 2026-08-23 — pipeline scaffolded

Branch `suitability-pipeline`, three commits.

- `aaedded` — pipeline: rubric, roster, schema, both transports, aggregation.
  Roster typed from memory, flagged `verified=no`. Default scope was the
  household block only. Prompt injected the `notes` column.
- `1769b9d` — stopped injecting `notes` (§3.2); default scope widened to every
  real activity (§4); added pre-registered validity checks.
- `15b1d09` — roster rebuilt from the 2025 BLS lexicon (§3.1). 17 first-tier
  categories, 110 Tier 2, 465 Tier 3. PDF and XLS agree on all 110.

Open decisions carried forward: rubric anchors uncalibrated; validity
predictions not yet reviewed by SN; nothing run against the API.
