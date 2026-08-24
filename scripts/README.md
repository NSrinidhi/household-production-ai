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

**3. Full run** over the household-production block, via the Batches API
(half price, results usually well inside an hour):

```bash
python scripts/score_suitability.py --live --transport batch
```

**4. Aggregate.**

```bash
python scripts/aggregate_scores.py
```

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

## Two things to fix before these scores go anywhere

**1. The roster is unverified.** `coding/atus_tier2_roster.csv` was entered by
hand and every row is marked `verified=no`. The 18xx travel block in particular
is uncertain. Reconcile it before use:

```bash
python scripts/fetch_atus_lexicon.py --download --check
```

The default lexicon URL in that script is also unverified — check
<https://www.bls.gov/tus/lexicons.htm> and pass `--url`. `score_suitability.py`
prints a warning whenever unverified codes are in scope.

**2. Tier 2 is a coarse grain for this question.** CLAUDE.md §6 specifies a
hybrid Tier 2 / Tier 3 rule for the ~24-item task roster, and the reason shows
up immediately here: `0202 Food and Drink Preparation, Presentation, and
Clean-up` bundles menu planning (very suitable) with knife work and dishwasher
loading (not at all). A single score for that bundle is a time-weighted average
of things that should be scored apart.

The pipeline mitigates this rather than solving it — every call reports
`share_of_activity_addressable_0_100`, `physical_execution_share_0_100`, and the
Tier 3 sub-activities it reasoned over, so the heterogeneity is visible in the
output instead of hidden inside one number. Low `label_agreement` across
replicates is the diagnostic: it usually means the bundle is too heterogeneous
to score at Tier 2, and those codes are the candidates for a Tier 3 pass.

This instrument is scoped to Tier 2 and does not write
`coding/task_roster.csv` — the settled ~24-item hybrid roster is a separate
object and is left untouched.
