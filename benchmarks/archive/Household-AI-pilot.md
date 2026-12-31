# Household AI suitability pilot
Perform the evaluation immediately using only the activity cards below and these instructions. Treat each card separately. Do not browse, read other files, infer expected rankings or use previous evaluations. Return only one JSON object per card, one per line, without a Markdown fence.

## Measurement
Estimate the percentage of a competent adult's baseline active time that AI could save while delivering the same household service at the same quality. Compare with doing the activity without generative AI, keeping ordinary non-AI software and equipment available in both conditions. Score the listed activity only. The examples illustrate scope, not frequency or duration. Do not add adjacent tasks to inflate the potential saving. Consider components by plausible time spent, not by example count. Explain any important composition assumption. No empirical time weights are supplied.

Score both scenarios against the same baseline. Use tools available by December 2026, without assuming future robotics, speculative products or access to unavailable information.

- Standalone. An adult can use a general-purpose text chatbot with supplied text but no linked accounts, external tools, or actions.
- Integrated. The same adult may also use existing consumer AI products, including specialized applications with relevant integrations or permitted actions. The standalone option remains available. Only credit the incremental benefit of AI over ordinary software. Do not add the two savings estimates.

Measure gross technical savings. Exclude all incremental AI-use overhead such as learning, setup, entering prompts, checking generated outputs and correcting AI errors. Do not estimate how much checking is needed. Retain time for original physical execution, personal presence, required human decisions, and duties that would exist without AI. Preserve quality. Do not assume a capability exists simply because a product might offer it.

## Output
All percentages use the full baseline activity time as denominator and run from 0 to 100. Give the following fields exactly.
- atus_code (six-digit string)
- standalone_savings_pct and integrated_savings_pct (numbers). Expected gross reductions in total time under the respective conditions.
- standalone_addressable_pct and integrated_addressable_pct (numbers). Shares of original time spent on components where AI could shorten work under each scenario, even if only partially. These are not the savings themselves.
- physical_execution_pct (number). Baseline time requiring irreducible hands-on execution or physical presence. Exclude simultaneous cognitive work from the physical share if it can independently shorten elapsed time.
- components_considered (array of short strings)
- binding_constraint (short text identifying the main remaining limit)
- rationale (two to four sentences covering component time shares, the mechanism of savings and any difference between scenarios)
- main_uncertainty (one short sentence naming the key unknown)
Do not report confidence, threshold classifications or exposure labels. Do not average across cards. Check that savings do not exceed the addressable share within a scenario. Integrated savings should be at least standalone savings because the choice set expands.

## Activity cards
Source: BLS 2025 American Time Use Survey activity lexicon, selected examples paraphrased for this pilot. All information needed is below.

- 020101 · Household activities / Housework / Interior cleaning. Examples include vacuuming floors, cleaning bathrooms, dusting furniture, changing bedding, tidying toys and emptying trash.

- 020201 · Household activities / Food and drink preparation, presentation and clean-up / Food and drink preparation. Examples include slicing vegetables, heating formula, preparing salads, baking a cake, packing lunches and cooking dinner. Exclude menu planning and shopping lists.

- 020901 · Household activities / Household management / Financial management. Examples include managing a budget, paying bills, filing receipts, reconciling bank statements, preparing tax forms and reviewing investments.
