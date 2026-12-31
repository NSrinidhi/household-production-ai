# Generative AI and household production

How much household work could generative AI shorten, who uses it, and who benefits? The study separates technical opportunity from uptake and realized gains.

Read the [three-page research plan](docs/Household-AI-plan.pdf) or [editable handout](docs/Household-AI-plan.docx). The [proposal](proposal.tex) describes the economic model and eventual survey.

## December 2026 research snapshot

- **Complete.** [Weighted diary estimates](benchmarks/tables/tier3.csv), [ATUS to Google ATLAS code mappings](benchmarks/tables/activity-index.csv) and [sensitivity to time weights](benchmarks/tables/composition.csv). These describe time and AI requests. They cannot identify causal effects or minutes saved.
- **Ready for review.** Download the [researcher form](benchmarks/pilot/Researcher-review.html) and open it locally in a browser. Score the first six activities before reading the benchmark table or model responses. Export ratings privately.
- **Pending.** Test the [24 prompts](benchmarks/pilot/single-activity-prompts.md) with three fresh evaluations per activity. The main pilot allows current consumer AI products. Standalone chatbots are an optional comparison. No live suitability estimates or survey responses are included.
- **Later.** Settle the rubric, score the wider roster, aggregate using diary weights and investigate distributional differences. The household survey will measure actual use, prompting and verification costs, and gains.

See [benchmark methods and rebuild instructions](benchmarks/README.md). The original [Tier 2 prototype](scripts/README.md) uses Claude and an earlier rubric. It does not implement the proposed OpenAI Tier 3 pilot. The [archive](benchmarks/archive/) keeps the earlier annotated request, illustrative responses and two-scenario drafts for reference.
