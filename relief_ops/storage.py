"""State persistence and export helpers for plan & trace upload."""

from __future__ import annotations

import json
from pathlib import Path

from .models import SystemState

DEFAULT_STATE_PATH = Path("data/state.json")
DEFAULT_EXPORT_TXT_PATH = Path("data/plan_and_trace.txt")
DEFAULT_EXPORT_JSON_PATH = Path("data/plan_and_trace.json")


def save_state(state: SystemState, path: Path = DEFAULT_STATE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(state.model_dump_json(indent=2), encoding="utf-8")


def load_state(path: Path = DEFAULT_STATE_PATH) -> SystemState:
    if not path.exists():
        return SystemState()
    return SystemState.model_validate_json(path.read_text(encoding="utf-8"))


def format_export_text(state: SystemState) -> str:
    """Format the final plan, flagged messages, and full numbered trace for upload."""
    lines: list[str] = []
    lines.append("=" * 72)
    lines.append("HACKSHPERE 2026 — FINAL RELIEF PLAN & EXECUTION TRACE")
    lines.append("=" * 72)
    lines.append("")
    lines.append(f"Operation Duration: {state.plan.operation_days} days ({state.plan.date_range})")
    lines.append(f"Priority Rule: {state.plan.priority_rule}")
    lines.append("")

    for area in ["shelter", "food", "transport", "medical", "budget", "shifts"]:
        lines.append(f"--- {area.upper()} ---")
        lines.append(json.dumps(getattr(state.plan, area), indent=2, ensure_ascii=False))
        lines.append("")

    if state.plan.custom_constraints:
        lines.append("--- ADDITIONAL / UNSEEN CONSTRAINTS ---")
        lines.append(json.dumps(state.plan.custom_constraints, indent=2, ensure_ascii=False))
        lines.append("")

    lines.append("--- FLAGGED MESSAGES (REJECTED / STALE / IRRELEVANT) ---")
    if not state.flagged_messages:
        lines.append("None")
    else:
        for fm in state.flagged_messages:
            lines.append(
                f"[{fm.message_id}] {fm.status.upper()} | Sender: {fm.sender} | Date: {fm.date_str}"
            )
            lines.append(f"  Reason: {fm.reason}")
            if fm.rule_violated:
                lines.append(f"  Rule Violated: {fm.rule_violated}")
            lines.append(f"  Text: {fm.raw_text}")
    lines.append("")

    lines.append("--- DECISION PROVENANCE ---")
    for dec in state.plan.decisions:
        lines.append(
            f"[{dec.area}] {dec.decision} (Sources: {', '.join(dec.source_message_ids)} | Rule: {dec.rule})"
        )
    lines.append("")

    lines.append("=" * 72)
    lines.append("MODEL EXECUTION TRACE")
    lines.append("=" * 72)
    for tc in state.trace:
        lines.append(
            f"Call #{tc.call_number} | Run: {tc.run_id} ({tc.run_type}) | "
            f"Model: {tc.model_name} | Area: {tc.area}"
        )
        lines.append(
            f"  Tokens -> input: {tc.input_tokens}, output: {tc.output_tokens}, total: {tc.total_tokens}"
        )
        if tc.error:
            lines.append(f"  Error: {tc.error}")
        lines.append("  Input:")
        for ln in tc.input_text.splitlines():
            lines.append(f"    {ln}")
        lines.append("  Output:")
        for ln in tc.output_text.splitlines():
            lines.append(f"    {ln}")
        run_flags = [f for f in state.flagged_messages if f.run_id == tc.run_id]
        if run_flags:
            lines.append("  Plan Protection / Conflict Decisions:")
            for rf in run_flags:
                lines.append(
                    f"    - [{rf.message_id}] {rf.status.upper()}: {rf.reason} "
                    f"(Rule: {rf.rule_violated or 'N/A'})"
                )
        lines.append("-" * 40)

    lines.append("")
    lines.append("TOKEN TOTALS BY RUN:")
    for run in state.runs:
        lines.append(
            f"  {run.run_id} ({run.run_type}): calls={run.model_calls}, "
            f"input={run.input_tokens}, output={run.output_tokens}, total={run.total_tokens}, "
            f"duration={run.duration_seconds:.2f}s, areas={','.join(run.areas_called)}"
        )
    lines.append(f"GRAND TOTAL TOKENS (ALL RUNS): {state.total_tokens_all_runs}")
    return "\n".join(lines)


def export_plan_and_trace(
    state: SystemState,
    txt_path: Path = DEFAULT_EXPORT_TXT_PATH,
    json_path: Path = DEFAULT_EXPORT_JSON_PATH,
) -> tuple[Path, Path]:
    txt_path.parent.mkdir(parents=True, exist_ok=True)
    txt_path.write_text(format_export_text(state), encoding="utf-8")
    json_path.write_text(state.model_dump_json(indent=2), encoding="utf-8")
    return txt_path, json_path
