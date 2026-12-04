"""Message file parser and Ollama LLM reader with exact token tracking."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
import httpx

from .models import ExtractedMessageFacts, RawMessage, TraceCall


def _load_dotenv() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()

DEFAULT_MODEL = os.environ.get("HACKSPHERE_MODEL", "")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "") or os.environ.get("GROQ_API_KEY", "")
OPENAI_BASE_URL = os.environ.get(
    "OPENAI_BASE_URL",
    "https://api.groq.com/openai/v1/chat/completions"
    if os.environ.get("GROQ_API_KEY")
    else "https://api.openai.com/v1/chat/completions",
)

MODEL_CATALOG: list[dict[str, str]] = [
    {
        "id": "auto",
        "provider": "auto",
        "label": "Auto (Groq -> Gemini Fallback)",
        "justification": "Uses openai/gpt-oss-20b first for speed/JSON accuracy; auto-fails over to gemini-3.5-flash-lite.",
    },
    {
        "id": "openai/gpt-oss-20b",
        "provider": "openai",
        "label": "GPT-OSS 20B (Groq)",
        "justification": "Low-reasoning mode: 100% valid structured JSON and low token usage (~5.7s).",
    },
    {
        "id": "gemini-3.5-flash-lite",
        "provider": "gemini",
        "label": "Gemini 3.5 Flash-Lite",
        "justification": "Ultra-fast Google small model for low-latency extraction and fallback.",
    },
    {
        "id": "qwen/qwen3.8-27b",
        "provider": "openai",
        "label": "Qwen 3.8 27B (Groq)",
        "justification": "Strong multilingual & Roman Urdu comprehension.",
    },
    {
        "id": "allam-2-7b",
        "provider": "openai",
        "label": "ALLaM 2 7B (Groq)",
        "justification": "Lightweight 7B model for minimal parameter footprint.",
    },
    {
        "id": "openai/gpt-oss-120b",
        "provider": "openai",
        "label": "GPT-OSS 120B (Groq)",
        "justification": "High-capacity reasoning model for dense unseen constraints.",
    },
]


def resolve_provider_chain(explicit_model: str = "") -> list[tuple[str, str]]:
    """Return ordered list of (provider, model_name) pairs: primary first, then fallbacks."""
    if explicit_model == "auto":
        explicit_model = ""
    gemini_key = os.environ.get("GEMINI_API_KEY", "") or GEMINI_API_KEY
    openai_key = os.environ.get("OPENAI_API_KEY", "") or os.environ.get("GROQ_API_KEY", "") or OPENAI_API_KEY
    explicit_provider = os.environ.get("HACKSPHERE_PROVIDER", "").lower().strip()

    # If user explicitly selected a specific model from the catalog, put it first (with fallback!)
    if explicit_model and not explicit_provider:
        catalog_entry = next((m for m in MODEL_CATALOG if m["id"] == explicit_model), None)
        if catalog_entry and catalog_entry["provider"] in ("openai", "gemini"):
            primary_p = catalog_entry["provider"]
            chain: list[tuple[str, str]] = [(primary_p, explicit_model)]
            if primary_p == "openai" and gemini_key:
                chain.append(("gemini", "gemini-3.5-flash-lite"))
            elif primary_p == "gemini" and openai_key:
                chain.append(("openai", "openai/gpt-oss-20b"))
            return chain

    if explicit_provider:
        model = explicit_model or os.environ.get("HACKSPHERE_MODEL", "")
        if not model:
            if explicit_provider == "gemini":
                model = "gemini-3.5-flash-lite"
            elif explicit_provider == "openai":
                model = "openai/gpt-oss-20b" if os.environ.get("GROQ_API_KEY") else "gpt-4o-mini"
            else:
                model = "qwen2.5:3b"
        return [(explicit_provider, model)]

    chain: list[tuple[str, str]] = []
    if openai_key:
        m = explicit_model or os.environ.get("HACKSPHERE_MODEL", "") or (
            "openai/gpt-oss-20b" if os.environ.get("GROQ_API_KEY") else "gpt-4o-mini"
        )
        chain.append(("openai", m))
    if gemini_key:
        m = explicit_model or os.environ.get("HACKSPHERE_GEMINI_MODEL", "") or "gemini-3.5-flash-lite"
        chain.append(("gemini", m))
    if not chain:
        chain.append(("ollama", explicit_model or os.environ.get("HACKSPHERE_MODEL", "") or "qwen2.5:3b"))
    return chain


def resolve_provider_and_model(explicit_model: str = "") -> tuple[str, str]:
    """Select primary provider and model."""
    return resolve_provider_chain(explicit_model)[0]

EXTRACTION_SYSTEM_PROMPT = """You are a precise relief-operations data extractor.
Extract structured facts from each message (English or Roman Urdu) into JSON.
Return a JSON object: {"messages": [<ExtractedMessageFacts>, ...]} matching the exact message_id for EVERY message in the input.
CRITICAL: OMIT any field whose value is null, empty list [], or false default—only include keys that are explicitly stated in the message!

Schema per message object:
{
  "message_id": "string",
  "sender": "string",
  "date_str": "string (e.g. 14 Nov)",
  "date_sort_key": 1114 (integer MMDD if date known, else 0),
  "is_relevant": true/false (false only for pure media/chatter with no operational data),
  "irrelevance_reason": "string if is_relevant is false",
  "duration_days": int|null,
  "start_date": "string|null",
  "end_date": "string|null",
  "families_count": int|null,
  "people_per_family": int|null,
  "women_children_pct": float|null (e.g. 70 for 70%),
  "count_resolution_rule": "higher_wins"|"latest_wins"|"official_only"|null,
  "ration_kg_per_family_per_day": float|null,
  "ration_price_per_kg_rs": int|null,
  "delivery_free": bool|null,
  "supersedes_previous_rate": bool,
  "camps": [{"name": str, "capacity_people": int, "separate_women_children_required": bool, "accessible_by": [str]}],
  "bedding_kit_per_family_rs": int|null,
  "funds": [{"pool_name": str, "allowed_categories": [str], "amount_rs": int, "release_schedule": [{"date_str": str, "amount_rs": int}], "no_cross_pool_transfer": bool}],
  "no_cross_pool_transfer": bool|null,
  "vehicles": [{"name": str, "vehicle_type": str, "count": int, "capacity_kg": int, "cost_per_trip_rs": int, "has_generator": bool, "has_cold_box": bool}],
  "roads": [{"route_or_landmark": str, "status": "open"|"closed"|"restricted", "allowed_vehicles": [str], "blocked_vehicles": [str], "target_location": str}],
  "medicine_pack_per_person_rs": int|null,
  "doctor_name": "string|null",
  "doctor_until_hour": int|null (24h, e.g. 6 pm -> 18),
  "cold_chain_required": bool|null,
  "cold_chain_requires_power": bool|null,
  "volunteers_total": int|null,
  "volunteer_max_hours_per_day": int|null,
  "camp_open_hour": int|null,
  "camp_close_hour": int|null,
  "shift_hours": int|null,
  "min_volunteers_per_camp_per_shift": int|null,
  "claims": [{"description": str, "stated_quantity_kg": float, "stated_vehicle_type": str, "stated_trips": int, "stated_camp": str, "stated_fund_transfer_from": str, "stated_fund_transfer_to": str, "stated_hours": float, "stated_value": float, "stated_unit": str}],
  "custom_constraints": [{"area": "shelter"|"food"|"transport"|"medical"|"budget"|"shifts", "rule_type": str, "description": str, "limit_value": float, "min_value": float, "max_value": float, "unit": str, "cost_rs": float, "per_unit": "per_family"|"per_person"|"per_camp"|"per_day"|"per_family_per_day"|"flat", "pool": str}]
}

Roman Urdu hints:
- "naya rate" = new rate; "purana rate khatam" = supersedes_previous_rate: true
- "sarak band hai" = road closed; "sirf pickup se pohanch sakte hain" = only pickup can reach
- "is paar tak hi jayenge" = blocked beyond landmark
- "khud ginti ki hai" = counted in person
- "ab Rs X ho gaya hai" = new rate Rs X"""


def parse_messages_from_text(text: str, start_index: int = 1) -> list[RawMessage]:
    """Parse a text file of messages into RawMessage objects without modifying content."""
    cleaned = text.strip()
    if not cleaned:
        return []

    # Try splitting on numbered headers or blank-line-separated blocks
    blocks: list[str] = []
    # Check for explicit separator lines like --- or ===
    if re.search(r"(?m)^(?:-{3,}|={3,})\s*$", cleaned):
        blocks = [b.strip() for b in re.split(r"(?m)^(?:-{3,}|={3,})\s*$", cleaned) if b.strip()]
    else:
        # Split on double newlines
        blocks = [b.strip() for b in re.split(r"\n\s*\n", cleaned) if b.strip()]

    # If single block with multiple numbered lines (e.g. "1. ..." or "[1] ..." or "1 | ...")
    if len(blocks) == 1:
        lines = [ln.strip() for ln in blocks[0].splitlines() if ln.strip()]
        numbered = [ln for ln in lines if re.match(r"^(?:#?\d+[.):|\s]|\[?\d+\])", ln)]
        if len(numbered) > 1 and len(numbered) == len(lines):
            blocks = lines

    messages: list[RawMessage] = []
    for idx, block in enumerate(blocks, start=start_index):
        msg_id = f"M{idx}"
        sender = "Unknown"
        date_str = ""
        channel = "text"

        # Lightweight metadata sniff (non-destructive; full raw_text is always preserved)
        m_header = re.match(r"^(?:#?(\d+)[.):|\s]+)?([^:\n]{2,50}):\s*(.+)$", block, re.DOTALL)
        if m_header:
            sender = m_header.group(2).strip()
        date_match = re.search(r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*)\b", block, re.IGNORECASE)
        if date_match:
            date_str = date_match.group(1)

        if "email" in block.lower():
            channel = "email"
        elif "whatsapp" in block.lower():
            channel = "WhatsApp"

        messages.append(
            RawMessage(
                id=msg_id,
                sender=sender,
                channel=channel,
                date_str=date_str,
                raw_text=block,
            )
        )
    return messages


def _extract_json_payload(raw_output: str) -> dict[str, Any]:
    """Parse JSON from model output, recovering from markdown fences if present."""
    text = raw_output.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def _invoke_model(provider: str, model_name: str, user_prompt: str) -> tuple[str, int, int]:
    """Call the configured LLM provider and return (output_text, input_tokens, output_tokens)."""
    if provider == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY", GEMINI_API_KEY)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        body = {
            "system_instruction": {"parts": [{"text": EXTRACTION_SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, headers={"x-goog-api-key": api_key}, json=body)
            resp.raise_for_status()
            data = resp.json()
        output_text = data["candidates"][0]["content"]["parts"][0]["text"]
        usage = data.get("usageMetadata", {})
        return (
            output_text,
            int(usage.get("promptTokenCount") or 0),
            int(usage.get("candidatesTokenCount") or 0),
        )

    if provider == "openai":
        api_key = os.environ.get("OPENAI_API_KEY", "") or os.environ.get("GROQ_API_KEY", "") or OPENAI_API_KEY
        base_url = os.environ.get(
            "OPENAI_BASE_URL",
            "https://api.groq.com/openai/v1/chat/completions"
            if os.environ.get("GROQ_API_KEY")
            else OPENAI_BASE_URL,
        )
        body: dict[str, Any] = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0,
            "max_tokens": 4096,
            "response_format": {"type": "json_object"},
        }
        if "gpt-oss" in model_name:
            body["reasoning_effort"] = "low"
        import time
        with httpx.Client(timeout=60.0) as client:
            for attempt in range(3):
                resp = client.post(
                    base_url,
                    headers={"Authorization": f"Bearer {api_key}"},
                    json=body,
                )
                if resp.status_code == 429 and attempt < 2:
                    wait_s = min(15.0, float(resp.headers.get("retry-after", "5")))
                    time.sleep(wait_s)
                    continue
                resp.raise_for_status()
                break
            data = resp.json()
        output_text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return (
            output_text,
            int(usage.get("prompt_tokens") or 0),
            int(usage.get("completion_tokens") or 0),
        )

    # Default: local Ollama
    request_body = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "format": "json",
        "stream": False,
        "options": {"temperature": 0, "num_ctx": 4096},
    }
    with httpx.Client(timeout=90.0) as client:
        resp = client.post(OLLAMA_URL, json=request_body)
        resp.raise_for_status()
        data = resp.json()
    return (
        data.get("message", {}).get("content", ""),
        int(data.get("prompt_eval_count") or 0),
        int(data.get("eval_count") or 0),
    )


def extract_facts_batch(
    messages: list[RawMessage],
    run_id: str,
    run_type: str,
    starting_call_number: int,
    model_name: str = DEFAULT_MODEL,
    batch_size: int = 4,
) -> tuple[list[ExtractedMessageFacts], list[TraceCall]]:
    """Call the configured LLM chain (primary + fallback) to extract structured facts."""
    chain = resolve_provider_chain(model_name)
    all_facts: list[ExtractedMessageFacts] = []
    trace_calls: list[TraceCall] = []
    call_num = starting_call_number

    for i in range(0, len(messages), batch_size):
        batch = messages[i : i + batch_size]
        payload_lines = [f"[{m.id}] {m.raw_text}" for m in batch]
        user_prompt = "Extract facts for these messages:\n\n" + "\n\n".join(payload_lines)

        output_text = ""
        in_tok = 0
        out_tok = 0
        err_msg = None
        used_model = chain[0][1]
        succeeded = False

        for provider, cand_model in chain:
            try:
                used_model = cand_model
                output_text, in_tok, out_tok = _invoke_model(provider, cand_model, user_prompt)
                parsed = _extract_json_payload(output_text)
                raw_items = parsed.get("messages", [])
                if isinstance(parsed, dict) and not raw_items and "message_id" in parsed:
                    raw_items = [parsed]
                succeeded = True
                err_msg = None
                break
            except Exception as exc:
                err_msg = re.sub(r"([?&]key=)[^&\s'\"]+", r"\1***", f"Model/parse error ({cand_model}): {exc}")
                output_text = output_text or err_msg

        if succeeded:
            by_id = {str(item.get("message_id", "")): item for item in raw_items if isinstance(item, dict)}
            for m in batch:
                item = by_id.get(m.id)
                if item is None and len(raw_items) == 1 and len(batch) == 1:
                    item = raw_items[0]
                if item:
                    clean_item = {k: v for k, v in item.items() if v is not None}
                    for camp in clean_item.get("camps", []) or []:
                        if isinstance(camp, dict):
                            for ck in list(camp.keys()):
                                if camp[ck] is None:
                                    del camp[ck]
                    for fund in clean_item.get("funds", []) or []:
                        if isinstance(fund, dict):
                            for fk in list(fund.keys()):
                                if fund[fk] is None:
                                    del fund[fk]
                    for veh in clean_item.get("vehicles", []) or []:
                        if isinstance(veh, dict):
                            for vk in list(veh.keys()):
                                if veh[vk] is None:
                                    del veh[vk]
                    for rd in clean_item.get("roads", []) or []:
                        if isinstance(rd, dict):
                            for rk in list(rd.keys()):
                                if rd[rk] is None:
                                    del rd[rk]
                    clean_item["message_id"] = m.id
                    if not clean_item.get("sender") and m.sender != "Unknown":
                        clean_item["sender"] = m.sender
                    if not clean_item.get("date_str") and m.date_str:
                        clean_item["date_str"] = m.date_str
                    all_facts.append(ExtractedMessageFacts.model_validate(clean_item))
                else:
                    all_facts.append(
                        ExtractedMessageFacts(
                            message_id=m.id,
                            sender=m.sender,
                            date_str=m.date_str,
                            is_relevant=True,
                        )
                    )
        else:
            # Safe fallback: do not crash plan; record empty facts with error in trace
            for m in batch:
                all_facts.append(
                    ExtractedMessageFacts(
                        message_id=m.id,
                        sender=m.sender,
                        date_str=m.date_str,
                        is_relevant=True,
                    )
                )

        trace_calls.append(
            TraceCall(
                call_number=call_num,
                run_id=run_id,
                run_type="initial" if run_type == "initial" else "update",
                model_name=used_model,
                area="reading",
                input_text=user_prompt,
                output_text=output_text,
                input_tokens=in_tok,
                output_tokens=out_tok,
                total_tokens=in_tok + out_tok,
                error=err_msg,
            )
        )
        call_num += 1

    return all_facts, trace_calls
