# Suitability coding pipeline — $S_j$

Scores ATUS **Tier 2** activities for technical suitability for large language
models, by asking Claude the Eloundou et al. (2023) question and aggregating
across replicates.

**Nothing here has been run.** The default mode is a dry run; `--live` is
required before a single request is issued.

---

## What it produces

`coding/scores.csv`, one row per ATUS Tier 2 code:

| Column | Meaning |
|---|---|
| `S_j` | Continuous suitability on [0, 1] — mean across replicates. This is the term that enters $O_{ij} = B_{ij} \times S_j$. |
| `S_j_sd`, `S_j_min`, `S_j_max` | Replicate dispersion. The instrument's own uncertainty. |
| `alpha_j`, `beta_j`, `zeta_j` | Eloundou aggregations: $\Pr(E1)$, $\Pr(E1) + \tfrac12\Pr(E2)$, $\Pr(E1)+\Pr(E2)$. |
| `modal_label`, `label_agreement` | Discrete E0/E1/E2 label and how often replicates agreed on it. |
| `share_addressable` | Share of the code's time in LLM-compressible sub-activities. |
| `physical_execution_share` | Share of the code's time that is irreducibly physical. |
| `modal_binding_constraint` | What holds the score down. |
| `rationale`, `illustrative_subactivities` | The written coding decision, per CLAUDE.md §6. |
| `rubric_sha256` | Which version of `coding/rubric.md` produced this score. |

See [`docs/suitability-decisions.md`](../docs/suitability-decisions.md) for why
the pipeline is built this way, what went wrong getting here, and what to
scrutinise when reviewing it.

The per-call log (`data/derived/suitability_raw.jsonl`, gitignored) holds every
replicate's full response. That is the file to read when a score looks wrong.

---

## Running it

```bash
pip install -r scripts/requirements.txt
export ANTHROPIC_API_KEY=...   # or: ant auth login
```

**1. Dry run.** Writes the exact request bodies to
`data/derived/suitability_raw.dryrun.jsonl` and calls nothing.

```bash
python scripts/score_suitability.py
```

**2. A few activities, live**, while iterating on the rubric:

```bash
python scripts/score_suitability.py --live --transport sequential --only 0201 0202 0209 --replicates 3
```

**3. Full run** — all 90 real activity codes, via the Batches API (half price,
results usually well inside an hour):

```bash
python scripts/score_suitability.py --live --transport batch
```

**4. Aggregate.**

```bash
python scripts/aggregate_scores.py
```

**5. Validate.**

```bash
python scripts/validate_scores.py
```

---

## Validation

`validate_scores.py` runs **pre-registered** construct-validity checks defined
in [`suitability/validity.py`](suitability/validity.py) — written before any
scores existed, which the git history proves. It tests whether the instrument
behaves like a measure of technical suitability at all:

- **Internal consistency.** $S_j$ should be strongly negatively rank-correlated
  with `physical_execution_share` and positively with `share_addressable`. If
  those are near zero, the coder is not using the mechanism the rubric asks for.
  $S_j$ vs $\beta_j$ should be strongly positive — the continuous score and the
  label aggregation are two routes to one construct.
- **Group separation.** Five a-priori groupings (information/coordination,
  physical maintenance, direct care, embodied/intrinsic, waiting), grouped by
  the mechanism expected to govern suitability rather than by ATUS major
  category. Similar activities should score similarly, and
  information/coordination should sit clearly on top.
- **Nine pairwise ordinal predictions** — `0209 > 0201`, `0702 > 0202`,
  `1001 > 0204`, and so on. Each pair is comparable in kind but differs in the
  symbolic/physical mix, so an obvious-for-other-reasons pair doesn't
  accidentally pass.
- **Split-half reliability** across odd and even replicates.
- **Within-major spread**, as a Tier 2 bundling diagnostic: high variance
  inside one ATUS major is the signature of heterogeneous bundles, and flags
  which codes deserve a Tier 3 pass.

Exits nonzero if any pairwise prediction fails. A failure is a finding about
the instrument — don't retune the rubric until it passes and then report the
passing run. If you do revise, say so and re-run the whole coding.

This is a check on the *instrument*, not on the project's empirical questions.
Nothing here predicts whether uptake tracks suitability or how gains are
distributed; CLAUDE.md §4.4 stands.

---

## Design decisions worth knowing about

**Two measures of continuity, reported separately.** Each call returns both a
discrete Eloundou label and a continuous 0–100 score. Averaging the labels
across replicates gives $\alpha/\beta/\zeta$; averaging the continuous scores
gives $S_j$. These are different routes to a continuous measure and they are
*not* blended. If they disagree, that is a finding about the instrument.

**Replicates, not temperature.** Opus 5 removed the `temperature` parameter
(passing it returns a 400), so replicate variation comes from ordinary
sampling nondeterminism. That is the right quantity anyway: the spread across
replicates is what a human coding team's inter-coder disagreement would be,
and it is reported rather than averaged away.

**The model ID is pinned, not floated.** `claude-opus-5` is part of the
instrument's identity — "what does this specific model judge" — so it is
recorded on every row. For the same reason, server-side refusal fallbacks are
deliberately *not* enabled: a silent fallback to a different model would mix
two coders inside one column. The workload (rating household chores) carries
essentially no refusal risk, and a refusal is recorded as a failed call rather
than retried on another model.

**The whole lexicon is scored raw, and nothing is collapsed.** The default
scope is `all_activities` — all 90 Tier 2 codes an ATUS respondent can spend
time on, one row each. Travel (`--scope with_travel`) and the 50xx data codes
(`everything`) are the only exclusions, and data codes are not activities.
Restricting to the household block would be a researcher judgment applied
*before* measurement, and it would remove the contrast the validity checks
need; `--scope household` exists as a post-hoc analysis filter instead.

**The activity is presented to the coder with nothing but its official ATUS
code and label.** The roster's `notes` column is researcher bookkeeping and is
deliberately *not* injected into the prompt. Any hint about the expected
answer would prime the measurement.

**The rubric is a data file, not a string literal.** `coding/rubric.md` is
loaded verbatim as the system prompt and its SHA-256 goes on every output row.
Edit the markdown; never edit a copy of the rubric in Python.

**Prompt caching.** The rubric is byte-identical across every call in a run and
sits in the system block behind a cache breakpoint, so a full run should read
most of its input tokens from cache. Check `usage.cache_read_input_tokens` in
the raw log — if it is zero across a run, something is invalidating the prefix.

**Adoption cost is not in here.** The rubric scores the technical frontier with
no adoption friction, because $c_{ij}$ is a separate household-indexed term
measured by the survey. Folding it into $S_j$ would double-count it and
collapse the potential/realized decomposition. See `coding/rubric.md` §3.

---

## Where the roster comes from

`coding/atus_tier2_roster.csv` is generated, not written. Rebuild it with:

```bash
python scripts/fetch_atus_lexicon.py --download --rebuild --check
```

That pulls two files from BLS into `data/raw/` (gitignored) and cross-checks
them against each other:

- **`lexiconnoex2025.pdf`** — the lexicon proper, parsed with `pdftotext
  -table`. Plain `-layout` drifts between pages, putting Tier 2 codes at
  column 0 on some and column 18 on others; `-table` renders the three tiers
  at fixed indents (0 / 18 / 32). This supplies the Tier 2 **labels**.
- **`lexiconwex2025.xls`** — every 6-digit code, one per row. Truncating to
  four digits gives the Tier 2 code **set** independently of PDF layout.

The script refuses to write a roster if the two disagree. The XLS cross-check
needs `xlrd` (`.xls`, not `.xlsx`, so openpyxl won't do it); without it the
PDF parse stands alone.

The 2025 lexicon has **17 first-tier categories** (majors 01–16 and 18, plus
the 50xx data codes), **110 Tier 2 codes**, and **465 Tier 3 codes**. Of the
110, 90 are real activities — the rest are the 18 travel codes and 2 data
codes. Retrieval date, source URLs, and SHA-256 of each source file are
recorded in `coding/atus_tier2_roster.provenance.json`.

**Tier 2 is not 110 distinct chores.** Every major ends in a `99` "n.e.c."
residual, and six codes are "Waiting Associated with …". Those are lexicon
bookkeeping. They are scored anyway — silently dropping them would be a
judgment applied before measurement — but expect them at the floor, and treat
a high score on one as a signal something is wrong.

**Tier 2 is also a coarse grain for this question.** CLAUDE.md §6 specifies a
hybrid Tier 2 / Tier 3 rule for the ~24-item task roster, and the reason shows
up immediately here: `0202 Food & Drink Prep., Presentation, & Clean-up`
bundles menu planning (very suitable) with knife work and dishwasher loading
(not at all). A single score for that bundle is a time-weighted average of
things that should be scored apart.

The pipeline mitigates this rather than solving it — every call reports
`share_of_activity_addressable_0_100`, `physical_execution_share_0_100`, and the
Tier 3 sub-activities it reasoned over, so the heterogeneity is visible in the
output instead of hidden inside one number. Low `label_agreement` across
replicates is the diagnostic: it usually means the bundle is too heterogeneous
to score at Tier 2, and those codes are the candidates for a Tier 3 pass.

This instrument is scoped to Tier 2 and does not write
`coding/task_roster.csv` — the settled ~24-item hybrid roster is a separate
object and is left untouched.
