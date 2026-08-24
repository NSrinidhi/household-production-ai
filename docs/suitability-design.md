# Suitability instrument — design rationale

Companion to the $S_j$ coding pipeline in `scripts/` and `coding/`.

**Nothing in this pipeline has been run against the API.** Everything below
describes what the code will do, not what it did.

---

## Where documentation lives

Several places carry "why", and they are not redundant if the scopes stay
straight. Duplicating between them is how they rot.

| Where | Scope |
|---|---|
| Inline code comments | Why *this line* is written this way |
| `coding/rubric.md` | Why *this coding rule*. The instrument itself — loaded verbatim as the model's system prompt, so words there change the measurement |
| `scripts/README.md` | How to *run* it and what comes out. Reference, not rationale |
| **This file** | Why *this design*, and what is known to be missing |
| Commit messages | Why *this change*, at the moment it was made |

If you find yourself explaining a coding rule here, it belongs in the rubric.
This file changes nothing about the measurement; the rubric changes everything.

Working notes for reviewing the code — a priority-ordered read order, the list
of untested surfaces, and a log of pitfalls hit while building it — live in
`docs/pipeline-review-notes.md` on the `suitability-pipeline` branch. They are
deliberately not on `main`: they are spent once the code has been reviewed.

---

## Design decisions

Grouped by what they would cost to change later.

### Expensive to change (re-run everything)

**Tier 2, scored raw, nothing collapsed.** This departs from `CLAUDE.md` §6,
which specifies a hybrid Tier 2 / Tier 3 grain rule for the ~24-item task
roster. The tension is real and worth stating in the write-up: Tier 2 bundles
heterogeneous sub-activities, so a single score is a time-weighted average of
things that should be scored apart. `0202 Food & Drink Prep., Presentation, &
Clean-up` mixes menu planning (very suitable) with knife work and dishwasher
loading (not at all).

Mitigated, not solved. Every call reports
`share_of_activity_addressable_0_100`, `physical_execution_share_0_100`, and
the Tier 3 sub-activities reasoned over, so the heterogeneity is visible in the
output rather than hidden inside one number. Low `label_agreement` across
replicates is the diagnostic for which codes want a Tier 3 pass.
`coding/task_roster.csv` — the settled 24-item hybrid roster — is untouched.

**The whole lexicon, not the household subset.** Restricting to
`household_production` would apply a researcher judgment *before* measurement,
and would strip the contrast (office work, leisure, personal care) that the
validity checks need in order to say anything. `--scope household` remains
available as a post-hoc analysis filter.

**Continuous score and discrete label, both, never blended.** The Eloundou
label aggregated across replicates gives $\alpha/\beta/\zeta$; the continuous
score averaged gives $S_j$. Two routes to a continuous measure, kept separate:
if they disagree that is a finding about the instrument, not noise to smooth.
`CLAUDE.md` §6 requires continuous scoring; the discrete label is what keeps
the instrument comparable to the published one.

**Adoption cost excluded.** The rubric scores the technical frontier with no
adoption friction, because $c_{ij}$ is a separate household-indexed term the
survey measures. Folding it in would double-count it and collapse the
potential/realized decomposition the project exists to estimate.

**Five replicates.** Not primarily noise reduction — the dispersion *is* a
measurement, the analogue of inter-coder disagreement in a human coding team,
which is why `S_j_sd` and `label_agreement` are output columns rather than
discarded intermediates. Note this addresses variance, not bias: five
replicates agreeing with each other is not evidence they are right.

There is no temperature parameter to tune — Opus 5 removed it (passing it
returns a 400) — so replicate variation is ordinary sampling nondeterminism.

**Pre-registered validity checks.** The groupings and pairwise predictions in
`scripts/suitability/validity.py` were written before any scores existed,
which the git history establishes. Changing them after seeing scores makes
them post-hoc and they stop being evidence of anything.

### Cheap to change

**Model pinned to `claude-opus-5`, recorded on every row.** The instrument's
identity is "what does this specific model judge". For the same reason,
server-side refusal fallbacks are deliberately *not* enabled — a silent
fallback to another model would mix two coders inside one column. Refusals are
recorded as failed calls.

**Rubric as a data file, hashed onto every row.** `coding/rubric.md` is loaded
verbatim; its SHA-256 goes into the output. Change the rubric and the scores it
produced remain identifiable. Never copy rubric text into Python.

**The activity is presented with nothing but its ATUS code and label.** The
roster's `notes` column is researcher bookkeeping and is never injected into
the prompt — any hint about the expected answer would prime the measurement.

**One request body, two transports.** `prompts.build_request_body` is shared by
the batch and sequential paths so they cannot drift into two subtly different
instruments.

**Dry run by default.** `--live` is required before anything is sent.

**`scope` is a pure function of the ATUS major**, so the roster regenerates
deterministically from the lexicon. Hand-written `notes` survive a rebuild.

**Prompt caching.** The rubric is byte-identical across a run and sits behind a
cache breakpoint in the system block. Check `usage.cache_read_input_tokens` in
the raw log; if it is zero across a run, something is invalidating the prefix.

---

## Known gaps

- **No external benchmark.** Every validity check is internal — the model
  against itself, or against groupings written by the researcher. A systematic
  bias would pass all of them. Closing this needs either a hand-coded
  subsample (~15–20 activities, blind, stratified on low `label_agreement`) or
  a crosswalk to the published Eloundou O*NET scores, which is real work and
  only covers activities with market analogues.
- **Rubric anchors are unvalidated.** The 0/10/25/50/75/90 scale in §2 of the
  rubric is asserted, not calibrated, and it sets where the mass of the
  distribution lands.
- **Roughly a quarter of Tier 2 is bookkeeping.** Of the 90 in-scope codes, 16
  are `n.e.c.` residuals, 6 are "Waiting Associated with …", and 5 are
  "Security Procedures Rel. to …", leaving 63 substantive activities. They are
  scored anyway — dropping them would be a judgment applied before measurement
  — but they should not enter summary statistics unweighted.
- **`coding/scores.csv` does not exist yet.** It is written by
  `aggregate_scores.py` after a live run.
- **No link to $B_{ij}$.** $O_{ij} = B_{ij} \times S_j$ needs baseline time
  from ATUS, which is a separate extract not yet built.

---

## Rebuilding from scratch

```bash
python scripts/fetch_atus_lexicon.py --download --rebuild --check   # roster from BLS
python scripts/score_suitability.py                                  # dry run, sends nothing
python scripts/score_suitability.py --live --transport batch         # ~450 calls
python scripts/aggregate_scores.py                                   # -> coding/scores.csv
python scripts/validate_scores.py                                    # pre-registered checks
```

The roster is generated, not written by hand. It is derived from two BLS
sources that cross-check each other — `lexiconnoex2025.pdf` for the Tier 2
labels and `lexiconwex2025.xls` for the code set — and the script refuses to
write if they disagree. Source URLs, retrieval date, and SHA-256 of each file
are recorded in `coding/atus_tier2_roster.provenance.json`. See
`scripts/README.md` for the parsing details.

---

## Change log

### 2026-08-23 — pipeline built

Rubric, roster, response schema, both transports, aggregation, and the
pre-registered validity checks. The roster is derived from the 2025 BLS
lexicon: 17 first-tier categories, 110 Tier 2 codes, 465 Tier 3 codes, of
which 90 Tier 2 codes are real activities (the remainder being 18 travel codes
and 2 data codes).

Nothing has been run against the API. Open items: rubric anchors uncalibrated,
validity predictions not yet reviewed, no external benchmark.
