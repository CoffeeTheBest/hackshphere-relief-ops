"""Data models for HackShpere Flood Relief Operations."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

AreaTag = Literal[
    "reading",
    "shelter",
    "food",
    "transport",
    "medical",
    "budget",
    "shifts",
]


class RawMessage(BaseModel):
    """A single message read verbatim from an input text file."""

    id: str
    sender: str = "Unknown"
    channel: str = "unknown"
    date_str: str = ""
    raw_text: str


class CampFact(BaseModel):
    name: str
    capacity_people: int
    separate_women_children_required: bool = False
    accessible_by: list[str] = Field(default_factory=list)


class FundRelease(BaseModel):
    date_str: str
    amount_rs: int


class FundPoolFact(BaseModel):
    pool_name: str
    allowed_categories: list[str] = Field(default_factory=list)
    amount_rs: int = 0
    release_schedule: list[FundRelease] = Field(default_factory=list)
    no_cross_pool_transfer: bool = False


class VehicleFact(BaseModel):
    name: str
    vehicle_type: str = ""
    count: int = 1
    capacity_kg: int = 0
    cost_per_trip_rs: int = 0
    has_generator: bool = False
    has_cold_box: bool = False


class RoadFact(BaseModel):
    route_or_landmark: str
    status: Literal["open", "closed", "restricted"] = "open"
    allowed_vehicles: list[str] = Field(default_factory=list)
    blocked_vehicles: list[str] = Field(default_factory=list)
    target_location: str = ""


class OperationalClaim(BaseModel):
    """A proposed action or delivery claim inside a message (checked for validity)."""

    description: str
    stated_quantity_kg: Optional[float] = None
    stated_vehicle_type: Optional[str] = None
    stated_trips: Optional[int] = None
    stated_camp: Optional[str] = None
    stated_fund_transfer_from: Optional[str] = None
    stated_fund_transfer_to: Optional[str] = None
    stated_hours: Optional[float] = None
    stated_value: Optional[float] = None
    stated_unit: str = ""


class CustomConstraint(BaseModel):
    """Generic representation for unseen constraint types and unseen costs."""

    area: Literal["shelter", "food", "transport", "medical", "budget", "shifts"]
    rule_type: str
    description: str
    limit_value: Optional[float] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    unit: str = ""
    cost_rs: Optional[float] = None
    per_unit: str = ""  # per_family | per_person | per_camp | per_day | per_family_per_day | flat
    pool: str = ""


class ExtractedMessageFacts(BaseModel):
    """Structured facts extracted by the LLM from a single message."""

    message_id: str
    sender: str = ""
    date_str: str = ""
    date_sort_key: int = 0  # e.g. YYYYMMDD or MMDD, 0 if unknown
    is_relevant: bool = True
    irrelevance_reason: str = ""

    # Operation & Population
    duration_days: Optional[int] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    families_count: Optional[int] = None
    people_per_family: Optional[int] = None
    women_children_pct: Optional[float] = None
    count_resolution_rule: Optional[Literal["higher_wins", "latest_wins", "official_only"]] = None

    # Food
    ration_kg_per_family_per_day: Optional[float] = None
    ration_price_per_kg_rs: Optional[int] = None
    delivery_free: Optional[bool] = None
    supersedes_previous_rate: bool = False

    # Shelter
    camps: list[CampFact] = Field(default_factory=list)
    bedding_kit_per_family_rs: Optional[int] = None

    # Budget / Funds
    funds: list[FundPoolFact] = Field(default_factory=list)
    no_cross_pool_transfer: Optional[bool] = None

    # Transport
    vehicles: list[VehicleFact] = Field(default_factory=list)
    roads: list[RoadFact] = Field(default_factory=list)

    # Medical
    medicine_pack_per_person_rs: Optional[int] = None
    doctor_name: Optional[str] = None
    doctor_until_hour: Optional[int] = None  # 24h format e.g. 18 for 6 pm
    cold_chain_required: Optional[bool] = None
    cold_chain_requires_power: Optional[bool] = None

    # Shifts / Volunteers
    volunteers_total: Optional[int] = None
    volunteer_max_hours_per_day: Optional[int] = None
    camp_open_hour: Optional[int] = None
    camp_close_hour: Optional[int] = None
    shift_hours: Optional[int] = None
    min_volunteers_per_camp_per_shift: Optional[int] = None

    # Claims & Unseen Constraints
    claims: list[OperationalClaim] = Field(default_factory=list)
    custom_constraints: list[CustomConstraint] = Field(default_factory=list)


class TraceCall(BaseModel):
    """A single numbered model call in the execution trace."""

    call_number: int
    run_id: str
    run_type: Literal["initial", "update"]
    model_name: str
    area: AreaTag
    input_text: str
    output_text: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    error: Optional[str] = None


class FlaggedMessage(BaseModel):
    """A message that was rejected, marked stale, or filtered as irrelevant."""

    message_id: str
    sender: str
    date_str: str
    raw_text: str
    status: Literal["rejected", "stale", "irrelevant"]
    reason: str
    rule_violated: str = ""
    run_id: str = ""


class DecisionTraceItem(BaseModel):
    """Provenance record linking a plan decision to its source message and rule."""

    area: AreaTag
    decision: str
    source_message_ids: list[str] = Field(default_factory=list)
    rule: str


class RunSummary(BaseModel):
    run_id: str
    run_type: Literal["initial", "update"]
    message_count: int
    model_calls: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    duration_seconds: float
    areas_called: list[AreaTag] = Field(default_factory=list)


class ReliefPlan(BaseModel):
    """Complete 6-area operational plan."""

    operation_days: int = 5
    date_range: str = ""
    shelter: dict[str, Any] = Field(default_factory=dict)
    food: dict[str, Any] = Field(default_factory=dict)
    transport: dict[str, Any] = Field(default_factory=dict)
    medical: dict[str, Any] = Field(default_factory=dict)
    budget: dict[str, Any] = Field(default_factory=dict)
    shifts: dict[str, Any] = Field(default_factory=dict)
    priority_rule: str = ""
    custom_constraints: list[dict[str, Any]] = Field(default_factory=list)
    decisions: list[DecisionTraceItem] = Field(default_factory=list)


class SystemState(BaseModel):
    """Full persisted state across initial run and live updates."""

    messages: list[RawMessage] = Field(default_factory=list)
    extracted_facts: list[ExtractedMessageFacts] = Field(default_factory=list)
    accepted_fact_ids: list[str] = Field(default_factory=list)
    flagged_messages: list[FlaggedMessage] = Field(default_factory=list)
    plan: ReliefPlan = Field(default_factory=ReliefPlan)
    trace: list[TraceCall] = Field(default_factory=list)
    runs: list[RunSummary] = Field(default_factory=list)
    total_tokens_all_runs: int = 0
