"""Issue the coding calls and write the raw per-call log.

Two transports, one request body:

  batch       Message Batches API. Half price, results within 24 hours
              (usually under one). Use for a full production run.
  sequential  One request per call over a small thread pool. Use while
              iterating on the rubric, when you want to see a handful of
              codings immediately.

Nothing here calls the API unless `cfg.live` is True. The default is a dry
run that writes the exact request payloads to disk so they can be inspected,
diffed, and reviewed before any money is spent.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator

from . import config, prompts
from .roster import Activity
from .schema import OUTPUT_CONFIG_FORMAT, CodingValidationError, validate_coding


@dataclass(frozen=True)
class Call:
    """One planned API call: an activity crossed with a replicate index."""

    activity: Activity
    replicate: int

    @property
    def custom_id(self) -> str:
        return prompts.custom_id(self.activity, self.replicate)


def plan_calls(activities: Iterable[Activity], cfg: config.RunConfig) -> list[Call]:
    return [
        Call(activity=a, replicate=r)
        for a in activities
        for r in range(1, cfg.replicates + 1)
    ]


def _record(
    call: Call,
    cfg: config.RunConfig,
    rubric_sha: str,
    *,
    coding: dict | None = None,
    error: str | None = None,
    usage: dict | None = None,
    response_id: str | None = None,
) -> dict:
    """One line of the raw log. Carries enough provenance to reproduce itself."""
    return {
        "custom_id": call.custom_id,
        "tier2_code": call.activity.tier2_code,
        "tier2_label": call.activity.tier2_label,
        "tier1_code": call.activity.tier1_code,
        "scope": call.activity.scope,
        "replicate": call.replicate,
        "model": cfg.model,
        "effort": cfg.effort,
        "transport": cfg.transport,
        "rubric_sha256": rubric_sha,
        "response_id": response_id,
        "usage": usage,
        "coding": coding,
        "error": error,
    }


def _extract_coding(message: Any) -> dict:
    """Pull the validated coding object out of a Message.

    `output_config.format` constrains the response to our schema, but a turn
    can still end without one — a refusal, or a max_tokens truncation. Both
    are recorded as failed calls rather than raised, so one bad row does not
    abort a 500-call run.
    """
    stop = getattr(message, "stop_reason", None)
    if stop == "refusal":
        details = getattr(message, "stop_details", None)
        category = getattr(details, "category", None)
        raise CodingValidationError(f"model declined the request (category={category!r})")
    if stop == "max_tokens":
        raise CodingValidationError(
            "response hit max_tokens; JSON is truncated. Raise cfg.max_tokens."
        )

    text = next((b.text for b in message.content if b.type == "text"), None)
    if text is None:
        raise CodingValidationError(f"no text block in response (stop_reason={stop!r})")

    # Tool and structured-output payloads may escape unicode or slashes;
    # always go through the JSON parser rather than matching on the string.
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as e:
        raise CodingValidationError(f"response was not valid JSON: {e}") from e

    return validate_coding(obj)


def _usage_dict(message: Any) -> dict:
    u = getattr(message, "usage", None)
    if u is None:
        return {}
    return {
        "input_tokens": getattr(u, "input_tokens", None),
        "output_tokens": getattr(u, "output_tokens", None),
        "cache_creation_input_tokens": getattr(u, "cache_creation_input_tokens", None),
        "cache_read_input_tokens": getattr(u, "cache_read_input_tokens", None),
    }


# ---------------------------------------------------------------------------
# Dry run
# ---------------------------------------------------------------------------


def dry_run(calls: list[Call], cfg: config.RunConfig, out_path: Path) -> Path:
    """Write the request bodies that a live run would send. No API calls.

    Only the first replicate of each activity is written — replicates are
    byte-identical requests, so writing all of them just makes the file longer.
    """
    rubric_text, rubric_sha = prompts.load_rubric()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    seen: set[str] = set()
    with out_path.open("w", encoding="utf-8") as f:
        for call in calls:
            if call.activity.tier2_code in seen:
                continue
            seen.add(call.activity.tier2_code)
            body = prompts.build_request_body(
                call.activity, cfg, rubric_text, OUTPUT_CONFIG_FORMAT
            )
            f.write(
                json.dumps(
                    {
                        "custom_id": call.custom_id,
                        "rubric_sha256": rubric_sha,
                        "params": body,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    return out_path


# ---------------------------------------------------------------------------
# Sequential transport
# ---------------------------------------------------------------------------


def run_sequential(calls: list[Call], cfg: config.RunConfig) -> Iterator[dict]:
    """One request per call, over a thread pool. Yields raw-log records."""
    import anthropic

    rubric_text, rubric_sha = prompts.load_rubric()

    # The SDK already retries connection errors, 408, 409, 429 and 5xx with
    # exponential backoff. Raising max_retries above the default of 2 matters
    # for a long unattended run.
    client = anthropic.Anthropic(max_retries=6, timeout=600.0)

    def one(call: Call) -> dict:
        body = prompts.build_request_body(
            call.activity, cfg, rubric_text, OUTPUT_CONFIG_FORMAT
        )
        try:
            message = client.messages.create(**body)
        except anthropic.NotFoundError as e:
            return _record(call, cfg, rubric_sha, error=f"not_found: {e}")
        except anthropic.RateLimitError as e:
            return _record(call, cfg, rubric_sha, error=f"rate_limited_after_retries: {e}")
        except anthropic.APIStatusError as e:
            return _record(call, cfg, rubric_sha, error=f"api_status_{e.status_code}: {e}")
        except anthropic.APIConnectionError as e:
            return _record(call, cfg, rubric_sha, error=f"connection: {e}")

        try:
            coding = _extract_coding(message)
        except CodingValidationError as e:
            return _record(
                call,
                cfg,
                rubric_sha,
                error=f"invalid_coding: {e}",
                usage=_usage_dict(message),
                response_id=getattr(message, "id", None),
            )

        return _record(
            call,
            cfg,
            rubric_sha,
            coding=coding,
            usage=_usage_dict(message),
            response_id=getattr(message, "id", None),
        )

    with ThreadPoolExecutor(max_workers=cfg.max_concurrency) as pool:
        yield from pool.map(one, calls)


# ---------------------------------------------------------------------------
# Batch transport
# ---------------------------------------------------------------------------

# Batches accept up to 100,000 requests; this is well under, and keeps any
# single submission's failure blast radius small.
BATCH_CHUNK = 500

POLL_SECONDS = 60


def submit_batches(calls: list[Call], cfg: config.RunConfig) -> list[str]:
    """Create the batches and return their IDs. Does not wait."""
    import anthropic
    from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
    from anthropic.types.messages.batch_create_params import Request

    rubric_text, _ = prompts.load_rubric()
    client = anthropic.Anthropic(max_retries=6)

    batch_ids: list[str] = []
    for start in range(0, len(calls), BATCH_CHUNK):
        chunk = calls[start : start + BATCH_CHUNK]
        requests = [
            Request(
                custom_id=call.custom_id,
                params=MessageCreateParamsNonStreaming(
                    **prompts.build_request_body(
                        call.activity, cfg, rubric_text, OUTPUT_CONFIG_FORMAT
                    )
                ),
            )
            for call in chunk
        ]
        batch = client.messages.batches.create(requests=requests)
        batch_ids.append(batch.id)
        print(f"  submitted {batch.id} ({len(requests)} requests)")

    return batch_ids


def await_batches(batch_ids: list[str], poll_seconds: int = POLL_SECONDS) -> None:
    import anthropic

    client = anthropic.Anthropic(max_retries=6)
    pending = list(batch_ids)
    while pending:
        still: list[str] = []
        for bid in pending:
            batch = client.messages.batches.retrieve(bid)
            if batch.processing_status == "ended":
                counts = batch.request_counts
                print(
                    f"  {bid} ended — succeeded={counts.succeeded} "
                    f"errored={counts.errored} expired={counts.expired}"
                )
            else:
                still.append(bid)
        pending = still
        if pending:
            print(f"  {len(pending)} batch(es) still processing; sleeping {poll_seconds}s")
            time.sleep(poll_seconds)


def collect_batches(
    batch_ids: list[str], calls: list[Call], cfg: config.RunConfig
) -> Iterator[dict]:
    """Stream results and yield raw-log records.

    Results arrive in arbitrary order, so everything is keyed by custom_id —
    never by position.
    """
    import anthropic

    rubric_sha = prompts.load_rubric()[1]
    by_id = {call.custom_id: call for call in calls}
    client = anthropic.Anthropic(max_retries=6)

    seen: set[str] = set()
    for bid in batch_ids:
        for result in client.messages.batches.results(bid):
            call = by_id.get(result.custom_id)
            if call is None:
                continue
            seen.add(result.custom_id)

            rtype = result.result.type
            if rtype != "succeeded":
                detail = ""
                if rtype == "errored":
                    detail = f": {getattr(result.result.error, 'type', '')}"
                yield _record(call, cfg, rubric_sha, error=f"batch_{rtype}{detail}")
                continue

            message = result.result.message
            try:
                coding = _extract_coding(message)
            except CodingValidationError as e:
                yield _record(
                    call,
                    cfg,
                    rubric_sha,
                    error=f"invalid_coding: {e}",
                    usage=_usage_dict(message),
                    response_id=getattr(message, "id", None),
                )
                continue

            yield _record(
                call,
                cfg,
                rubric_sha,
                coding=coding,
                usage=_usage_dict(message),
                response_id=getattr(message, "id", None),
            )

    # A call that never came back at all is a hole in the design, not a
    # silently smaller sample. Record it.
    for cid, call in by_id.items():
        if cid not in seen:
            yield _record(call, cfg, rubric_sha, error="batch_result_missing")


def write_jsonl(records: Iterable[dict], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    return n
