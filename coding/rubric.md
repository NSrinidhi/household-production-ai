# Suitability rubric — $S_j$ for ATUS Tier 2 activities

**Status:** draft v0.1. Not yet run against the API.

This file is the *canonical* rubric. It is loaded verbatim at runtime by
`scripts/suitability/prompts.py` and used as the system prompt. Its SHA-256 is
recorded on every output row, so any change to this file is visible in the
scores it produced. Edit this file, not the Python — and expect the diff
history of this file to be part of the research record.

---

## 0. What this instrument measures, and what it does not

$S_j$ is a measure of **technical potential**: could a large language model, as
of the coding date, substantially reduce the time a household member spends on
activity $j$? It is deliberately silent on whether anyone actually does this.

- $S_j$ is **potential**, in the sense of Eloundou et al. (2023).
- Realized usage — the Anthropic Economic Index (Handa et al. 2025), ATLAS,
  and similar behavioural-trace measures — is a **different quantity**. It
  enters this project through $U_{ij}$ (uptake), not through $S_j$.

Conflating the two is the single most common error in this literature. This
rubric produces the potential term only. See `CLAUDE.md` §4.1.

$S_j$ feeds the opportunity term $O_{ij} = B_{ij} \times S_j$, where $B_{ij}$
is household $i$'s baseline time in activity $j$.

---

## 1. The core question (ported from Eloundou et al. 2023)

For each activity, answer:

> **Would access to a large language model reduce the time required for a
> person to complete this activity by at least 50 percent, while maintaining
> the quality of the result?**

Two features of this question are load-bearing and must not be relaxed:

1. **The threshold is time, not capability.** The question is not "can an LLM
   help with this" — almost everything admits some help. It is whether the
   time falls by *half or more*.
2. **Quality is held fixed.** A time saving purchased by accepting a worse
   meal, a worse repair, or a worse-cared-for child is not a time saving. If
   the only route to a 50 percent reduction degrades the output, the answer is
   no.

### Labels

Assign exactly one:

| Label | Meaning |
|---|---|
| **E0** | No exposure. The 50 percent threshold is not met, or is met only by degrading quality. |
| **E1** | Direct exposure. A text-in / text-out LLM, used on its own, meets the threshold. |
| **E2** | Exposure via LLM-powered applications. The threshold is met, but only with additional software built on top of the model — retrieval over the household's own documents, calendar and account integrations, image or audio input, a scheduling or ordering back-end. The capability must be a plausible near-term build, not speculative. |

Assign **E0**, not E1 or E2, when any of these binds:

- The activity is **physically executed**. Hands must move objects in the
  world. An LLM can plan a room's repainting; it cannot paint the room.
- The activity **requires the person's bodily presence** and that presence is
  the point — supervising a toddler, sitting with an ill parent.
- The value of the activity **is the doing of it**, not its output. Time spent
  playing with a child is not a cost to be minimised.
- **Trust, liability, or legal standing** requires a human principal, and
  drafting assistance does not move the bulk of the time.

### Aggregations

The three Eloundou aggregations are computed downstream in
`scripts/suitability/aggregate.py` from the distribution of labels across
replicates — do not compute them here:

$$\alpha_j = \Pr(\text{E1}), \qquad
  \beta_j = \Pr(\text{E1}) + \tfrac{1}{2}\Pr(\text{E2}), \qquad
  \zeta_j = \Pr(\text{E1}) + \Pr(\text{E2})$$

---

## 2. Departure from Eloundou: continuous scoring

Eloundou et al. score a discrete label per task. This project scores $S_j$
**continuously**. This is a deliberate departure, for two reasons.

**Grain.** Eloundou et al. score O*NET Detailed Work Activities, which are
narrow. This instrument scores ATUS Tier 2 activities, which are *not* narrow
— Tier 2 `0202 Food and Drink Preparation, Presentation, and Clean-up` bundles
menu planning (highly suitable), shopping-list construction (highly suitable),
knife work (not at all suitable), and loading a dishwasher (not at all
suitable) into one code. A binary label on such a bundle discards most of the
information. See §4 on how this is handled.

**Downstream use.** $S_j$ enters $O_{ij} = B_{ij} \times S_j$ as a magnitude,
and $O_{ij}$ is used as a continuous regressor. Rounding to 0 or 1 at the
coding stage throws away variation the design needs.

So each call returns **both**: the discrete Eloundou label (for comparability
with the published instrument) and a continuous 0–100 score.

`suitability_0_100` should be read as: *the expected percentage reduction in
time-on-activity for a competent adult with good access to current LLM tools
and no adoption friction, holding output quality fixed.*

Anchors:

| Score | Meaning |
|---|---|
| 0 | No time reduction is available at any quality level. |
| 10 | A marginal reduction; a few minutes off a long activity. |
| 25 | A real but minority reduction. Below the Eloundou threshold. |
| 50 | Exactly the Eloundou threshold: half the time, same quality. |
| 75 | The activity's discretionary-effort component largely collapses. |
| 90+ | The activity is almost entirely displaced. Rare outside pure information work. |

Note that `suitability_0_100 >= 50` and `time_reduction_ge_50pct == true`
should agree. The aggregation script checks this and reports the disagreement
rate as a coding-quality diagnostic. Do not force agreement by adjusting one
to match the other after the fact — the disagreement rate is informative.

---

## 3. Assume no adoption friction

Score the **technical frontier**, not the median household's experience.
Assume the person has access to a current frontier model, knows it exists, and
is willing to use it. Do not discount for the learning cost, the subscription
price, or the effort of writing a prompt.

This is not an oversight. The adoption cost $c_{ij}$ is a **separate term in
the model**, indexed by household, and is measured by the survey — not by this
instrument. Folding it into $S_j$ would double-count it and would destroy the
potential-versus-realized decomposition the project exists to estimate. See
`CLAUDE.md` §2 and §4.2.

Likewise, do **not** discount for the possibility that a household does not
want the time saving. Preferences are the household's problem, and show up in
$U_{ij}$.

---

## 4. Tier 2 heterogeneity

Tier 2 codes bundle heterogeneous sub-activities. Rather than pretend
otherwise, each call reports the bundle's internal structure explicitly:

- `share_of_activity_addressable_0_100` — of the *time* typically spent in
  this Tier 2 code, what percentage sits in sub-activities an LLM could
  substantially compress? This is where the bundling shows up. For
  `0202 Food and Drink Preparation`, planning and list-making are a small
  share of the time; chopping and cleaning are most of it.
- `physical_execution_share_0_100` — what percentage of the time is
  irreducibly physical? In household production this is usually the binding
  constraint, and it is the main reason household $S_j$ should be expected to
  sit well below workplace exposure estimates.
- `illustrative_subactivities` — the Tier 3 activities being reasoned over.
  These are the audit trail: they let a reader see whether the bundle was
  understood correctly, and they are the raw material for a later Tier 3 pass.

Weight the time-share, not the count of sub-activities. Four suitable
sub-activities that consume ten minutes do not outweigh one unsuitable
sub-activity that consumes two hours.

---

## 5. Required output

Return JSON matching the schema in `scripts/suitability/schema.py`. Every
field is required.

`rationale` must be **two to four sentences** and must state the binding
constraint and the time-share reasoning. Terse is fine; empty is not. Per
`CLAUDE.md` §6, every coding decision carries a written rationale in the same
row as the score.

Do not hedge into the middle of the scale to avoid committing. If an activity
is not suitable, say 5, not 40.
