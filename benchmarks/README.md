# Household AI • Diary weights and external comparisons

Start with [the researcher form](pilot/Researcher-review.html) in a browser. Score the first six before viewing model results. Record any scope issues separately. Export the CSV before closing. The additional 18 are optional. There are no live scores here. This is a diagnostic convenience sample, deliberately varied and covered by ATLAS. It cannot estimate average performance across all activities.

## Data

The CSV tables are in [tables](tables/). The task list, prompts and form are in [pilot](pilot/).
- tier1.csv through tier3.csv use the harmonized 2003–2025 BLS activity summary codes. Import code columns as text to preserve leading zeros. One record per code. Minutes per person per day include zeros, US civilian noninstitutional population age 15+. Participation is the weighted percent reporting any time, n counts unweighted positive diaries. Within-parent shares divide weighted totals by the parent's total. Sex splits follow TESEX. Use 2017–19 for a pre-pandemic benchmark, 2023–25 for post-launch, 2024 for a full year aligning with Google's taxonomy. 2021–22 columns provide transition checks. 2020 omitted. 2025 includes shutdown-related gaps and BLS-adjusted weights. See https://www.bls.gov/tus/notices/2026/october2025shutdown.htm
- Sum TUFNWGTP × minutes and divide by sum of TUFNWGTP across all included person-days. No thresholding, age adjustment, trend controls or replicate-weight standard errors. Small counts are unstable. None of the before/after differences identify an AI effect. 29,251 pre diaries and 22,363 post. Each annual or pooled total checked against 1,440 minutes.
- activity-index.csv lists all 465 single-year 2025 codes with links to the relevant pages of the BLS examples PDF. The examples themselves are condensed for the 24 pilot codes only. Code matching uses leading-zero padding. All 160 published US ATLAS codes matched 2025 codes. No bespoke 2024–25 recodes. The 2003–25 harmonized file is a distinct code system. Its inclusions and notes are recorded alongside each source code. Multiple codes can map to one pooled code. Do not sum pooled minutes after joining one-to-many. One old data code 500104 has no 2025 counterpart. No disaggregation of combined diary categories.
- US_pct and GLOBAL_pct sum the April 2026 public ATLAS 1.0 request shares over available time blocks. The US column totals 100.0018% after rounding. The atlas_us_pct in tier files adds public US shares at the harmonized level. atlas_codes counts contributing original codes. Blank means unavailable, never impute zero. Some cells have incomplete coverage. These are requests, not people, household adoption rates or hours saved. ATLAS 2.0 Figure 2.8 uses a different time window and conversation denominator. Do not pool.
- composition.csv reports upper bounds in percentage points on the effect of changing weights when component scores are identical across groups and bounded between 0 and 100. Half the sum of absolute differences in percentage weights gives this maximum. It describes the estimated weights, without sampling error. positive_code_days sums child counts and can count a person more than once.
- pilot-24.csv contains benchmark data. Keep it out of evaluation prompts. single-activity-prompts.md supplies 24 individual prompts with paraphrased examples. Use one block per fresh context. Use the same reference date for every evaluation.

## First-pass comparison
1. Use a single product-inclusive definition and three fresh trials per activity. Save trial-level responses and model/version, date and prompt. Do not include the researcher's scores or expected ordering. Compare trial ranges and flag differences of 15 points or more for review, a provisional triage rule. Inspect whether explanations misclassify the activity, assume nonexistent integrations or count time spent checking AI output. Compare absolute gaps and signed differences against the six personal ratings. These are calibration notes, not independent validation.
2. For the six cards alone, repeat without examples if clarifying prompt sensitivity. Compare shifts against ordinary within-prompt variation. Retain examples if they resolve scope errors. If needed ask for standalone-only estimates on a few integration-sensitive cards. Do not choose a definition by maximizing correlation with ATLAS.
3. Use pre-period time shares for the main aggregation. Reweight the same scores with post-period shares. For 0201, 0202 and 0209 all non-residual codes are included. Bound any unscored minutes by assigning them 0 and 100. Do not extrapolate partial groups to entire categories. For a US ATLAS comparison, describe rank differences and display minutes, participation and counts alongside request shares. Check rare codes separately. Use held-out tasks for any later validation claim.

## Reproduction

From the repository root, install the analysis dependencies in a Python 3.10+ environment and run

```sh
python -m pip install -r benchmarks/requirements.txt
python benchmarks/rebuild.py
```

The script downloads missing inputs to the ignored directory `data/raw/benchmarks/`, verifies SHA-256 checksums and rebuilds the tables, prompts and form. It makes no AI calls. Source versions and URLs are pinned in [rebuild.py](rebuild.py). If an upstream file changes, check its version before replacing any checksum.

- [BLS 2003–25 files](https://www.bls.gov/tus/data/datafiles-0325.htm) via the [pdt-atus release](https://github.com/AllenDowney/pdt-atus/releases/tag/data-2026-12-08). The original activity summary ZIP is cached as sum.zip. The same project's pinned code lists supply labels and harmonization notes.
- [Google ATLAS methodology](https://economy.ai.google/atlas/methodology/) and [April public release](https://ai.google/economy/atlas/embed-report-2026/atlas2026/data/atlas_v1_public_data.zip). [ATLAS 2.0](https://ai.google/static/documents/GoogleATLAS2.0.pdf#page=22) provides a later comparison.
- [2025 BLS examples](https://www.bls.gov/tus/lexicons/lexiconwex2025.pdf). The saved heading index records position, page and heading text. map.py checks the sequence of 593 headings against 18 majors including data codes, 110 intermediate categories and 465 detailed codes. inputs/pilot.txt contains the condensed examples.

Keep personal ratings and participant information outside version control. Archive examples are hypothetical.
