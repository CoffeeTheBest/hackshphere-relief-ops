"""Unified execution pipeline shared by CLI and FastAPI server."""

from __future__ import annotations

import time
from pathlib import Path

from .engine import build_plan, validate_candidate_fact
from .models import RunSummary, SystemState
from .reader import DEFAULT_MODEL, extract_facts_batch, parse_messages_from_text
from .storage import (
    DEFAULT_EXPORT_JSON_PATH,
    DEFAULT_EXPORT_TXT_PATH,
    DEFAULT_STATE_PATH,
    export_plan_and_trace,
    load_state,
    save_state,
)


def process_text(
    raw_text: str,
    reset: bool = False,
    model_name: str = DEFAULT_MODEL,
    state_path: Path = DEFAULT_STATE_PATH,
) -> SystemState:
    """Process an initial message pack or a live update message and persist state."""
    t0 = time.monotonic()
    state = SystemState() if reset else load_state(state_path)
    run_type = "initial" if (reset or len(state.messages) == 0) else "update"
    run_idx = len(state.runs) + 1
    run_id = f"run-{run_idx}"

    start_msg_idx = len(state.messages) + 1
    new_messages = parse_messages_from_text(raw_text, start_index=start_msg_idx)
    if not new_messages:
        return state

    # On initial run, batch 6 messages per call to avoid output truncation while keeping calls minimal; on update, 1 per call
    batch_size = 6 if run_type == "initial" else 1
    starting_call = len(state.trace) + 1

    extracted, trace_calls = extract_facts_batch(
        messages=new_messages,
        run_id=run_id,
        run_type=run_type,
        starting_call_number=starting_call,
        model_name=model_name,
        batch_size=batch_size,
    )

    state.messages.extend(new_messages)
    state.extracted_facts.extend(extracted)
    state.trace.extend(trace_calls)

    raw_by_id = {m.id: m for m in state.messages}
    accepted_facts = [
        f for f in state.extracted_facts if f.message_id in set(state.accepted_fact_ids)
    ]

    for fact in extracted:
        raw_m = raw_by_id[fact.message_id]
        ok, flagged = validate_candidate_fact(
            candidate=fact,
            raw_msg=raw_m,
            accepted_facts=accepted_facts,
            run_id=run_id,
        )
        if ok:
            state.accepted_fact_ids.append(fact.message_id)
            accepted_facts.append(fact)
        elif flagged is not None:
            state.flagged_messages.append(flagged)

    plan, updated_flagged = build_plan(
        accepted_facts=accepted_facts,
        raw_messages_by_id=raw_by_id,
        existing_flagged=state.flagged_messages,
        run_id=run_id,
    )
    state.plan = plan
    state.flagged_messages = updated_flagged

    in_tok = sum(c.input_tokens for c in trace_calls)
    out_tok = sum(c.output_tokens for c in trace_calls)
    tot_tok = sum(c.total_tokens for c in trace_calls)
    elapsed = time.monotonic() - t0
    areas = list(dict.fromkeys(c.area for c in trace_calls))

    state.runs.append(
        RunSummary(
            run_id=run_id,
            run_type=run_type,
            message_count=len(new_messages),
            model_calls=len(trace_calls),
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=tot_tok,
            duration_seconds=elapsed,
            areas_called=areas,
        )
    )
    state.total_tokens_all_runs = sum(r.total_tokens for r in state.runs)

    save_state(state, state_path)
    export_plan_and_trace(state, DEFAULT_EXPORT_TXT_PATH, DEFAULT_EXPORT_JSON_PATH)
    return state
