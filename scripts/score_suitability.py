#!/usr/bin/env python3
"""Score ATUS Tier 2 activities for LLM suitability (S_j).

DRY RUN BY DEFAULT. Without --live this writes the exact request payloads to
disk and calls nothing. Inspect them, then re-run with --live.

    # see what would be sent, and what it would cost
    python scripts/score_suitability.py

    # a few activities, immediately, while iterating on the rubric
    python scripts/score_suitability.py --live --transport sequential \
        --only 0201 0202 0209 --replicates 3

    # full run over the household-production block, half price
    python scripts/score_suitability.py --live --transport batch

Outputs the raw per-call log to data/derived/suitability_raw.jsonl. Collapse
it into coding/scores.csv with scripts/aggregate_scores.py.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from suitability import config, prompts, roster, runner  # noqa: E402

# Opus 5 list price, USD per million tokens. Batch is 50 percent of this;
# cached input reads are 10 percent of the input rate.
PRICE_IN_PER_MTOK = 5.00
PRICE_OUT_PER_MTOK = 25.00

# Deliberately crude. For a real number use client.messages.count_tokens on
# one built request body and multiply.
CHARS_PER_TOKEN = 3.7


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Score ATUS Tier 2 activities for LLM suitability.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "--scope",
        default="all_activities",
        choices=sorted(config.SCOPE_PRESETS),
        help=(
            "which slice of the ATUS lexicon to score "
            "(default: all_activities — every real activity code, no collapsing)"
        ),
    )
    p.add_argument(
        "--only",
        nargs="+",
        metavar="CODE",
        default=[],
        help="score only these Tier 2 codes, ignoring --scope",
    )
    p.add_argument("--model", default=config.DEFAULT_MODEL)
    p.add_argument(
        "--effort",
        default=config.DEFAULT_EFFORT,
        choices=["low", "medium", "high", "xhigh", "max"],
    )
    p.add_argument("--max-tokens", type=int, default=config.DEFAULT_MAX_TOKENS)
    p.add_argument(
        "--replicates",
        type=int,
        default=config.DEFAULT_REPLICATES,
        help="independent codings per activity; the spread is the uncertainty estimate",
    )
    p.add_argument("--transport", default="batch", choices=["batch", "sequential"])
    p.add_argument("--max-concurrency", type=int, default=4, help="sequential transport only")
    p.add_argument(
        "--live",
        action="store_true",
        help="actually call the API. Without this, nothing is sent.",
    )
    p.add_argument(
        "--out",
        type=Path,
        default=config.RAW_RESPONSES_JSONL,
        help=f"raw per-call log (default: {config.RAW_RESPONSES_JSONL})",
    )
    return p.parse_args(argv)


def estimate_cost(calls: list[runner.Call], cfg: config.RunConfig) -> dict:
    """Rough order-of-magnitude cost, before caching."""
    rubric_text, _ = prompts.load_rubric()
    if not calls:
        return {}

    body = prompts.build_request_body(
        calls[0].activity, cfg, rubric_text, {"type": "json_schema", "schema": {}}
    )
    system_chars = sum(len(b["text"]) for b in body["system"])
    user_chars = len(body["messages"][0]["content"])

    in_tok = (system_chars + user_chars) / CHARS_PER_TOKEN * len(calls)
    # Thinking plus a small JSON object; assume most of max_tokens is unused.
    out_tok = cfg.max_tokens * 0.35 * len(calls)

    cost = in_tok / 1e6 * PRICE_IN_PER_MTOK + out_tok / 1e6 * PRICE_OUT_PER_MTOK
    if cfg.transport == "batch":
        cost *= 0.5

    return {
        "calls": len(calls),
        "est_input_tokens": int(in_tok),
        "est_output_tokens": int(out_tok),
        "est_usd_uncached": round(cost, 2),
        "note": (
            "Crude char-based estimate, before prompt caching. The rubric is "
            "identical across every call, so a real run should read most "
            "input tokens from cache at 10 percent of the input rate."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    cfg = config.RunConfig.from_preset(
        args.scope,
        model=args.model,
        effort=args.effort,
        max_tokens=args.max_tokens,
        replicates=args.replicates,
        transport=args.transport,
        max_concurrency=args.max_concurrency,
        only_codes=tuple(args.only),
        live=args.live,
    )

    full_roster = roster.load_roster()
    activities = roster.select(cfg, full_roster)
    calls = runner.plan_calls(activities, cfg)

    rubric_text, rubric_sha = prompts.load_rubric()

    print(f"roster:      {len(full_roster)} Tier 2 codes")
    print(f"selected:    {len(activities)} activities (scope={args.scope})")
    print(f"replicates:  {cfg.replicates}  ->  {len(calls)} calls")
    print(f"model:       {cfg.model} (effort={cfg.effort})")
    print(f"transport:   {cfg.transport}")
    print(f"rubric:      {config.RUBRIC_MD.name} sha256={rubric_sha[:12]}")

    stale = roster.unverified(activities)
    if stale:
        print(
            f"\nWARNING: {len(stale)} of {len(activities)} selected codes are marked "
            "verified=no in the roster. They have not been reconciled against the "
            "published ATUS lexicon. Run scripts/fetch_atus_lexicon.py --check first "
            "if these scores are going into the proposal."
        )

    est = estimate_cost(calls, cfg)
    if est:
        print(f"\nrough cost:  ~${est['est_usd_uncached']} ({est['note']})")

    if not cfg.live:
        out = args.out.with_suffix(".dryrun.jsonl")
        runner.dry_run(calls, cfg, out)
        print(f"\nDRY RUN. Nothing was sent.")
        print(f"Request payloads (one per activity) written to {out}")
        print("Re-run with --live to issue the calls.")
        return 0

    if not config.api_key_present():
        print(
            "\nNote: neither ANTHROPIC_API_KEY nor ANTHROPIC_AUTH_TOKEN is set. "
            "The SDK will fall back to an `ant auth login` profile; if there "
            "isn't one, this will fail on the first request."
        )

    if cfg.transport == "sequential":
        records = list(runner.run_sequential(calls, cfg))
    else:
        print("\nsubmitting batches...")
        batch_ids = runner.submit_batches(calls, cfg)
        print("waiting for batches to end (usually well under an hour)...")
        runner.await_batches(batch_ids)
        records = list(runner.collect_batches(batch_ids, calls, cfg))

    n = runner.write_jsonl(records, args.out)
    failed = sum(1 for r in records if r.get("error"))
    print(f"\nwrote {n} records to {args.out} ({failed} failed)")

    manifest = {
        "config": cfg.to_dict(),
        "rubric_sha256": rubric_sha,
        "rubric_bytes": len(rubric_text.encode("utf-8")),
        "n_activities": len(activities),
        "n_calls": len(calls),
        "n_records": n,
        "n_failed": failed,
        "roster_csv": str(config.ROSTER_CSV.relative_to(config.REPO_ROOT)),
    }
    config.RUN_MANIFEST_JSON.parent.mkdir(parents=True, exist_ok=True)
    config.RUN_MANIFEST_JSON.write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote run manifest to {config.RUN_MANIFEST_JSON}")
    print("\nnext: python scripts/aggregate_scores.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
