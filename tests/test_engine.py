"""Deterministic verification tests for HackShpere Relief Ops engine and parser."""

from __future__ import annotations

from pathlib import Path
from relief_ops.engine import build_plan, validate_candidate_fact
from relief_ops.models import (
    CampFact,
    ExtractedMessageFacts,
    FundPoolFact,
    FundRelease,
    OperationalClaim,
    RawMessage,
    RoadFact,
    VehicleFact,
)
from relief_ops.reader import parse_messages_from_text


def _sample_extracted_facts() -> tuple[list[ExtractedMessageFacts], dict[str, RawMessage]]:
    raw_text = Path("/home/huzaifa/Projects/COMBITS/sample_pack.txt").read_text(encoding="utf-8")
    raw_msgs = parse_messages_from_text(raw_text)
    assert len(raw_msgs) == 12
    raw_by_id = {m.id: m for m in raw_msgs}

    facts = [
        ExtractedMessageFacts(
            message_id="M1",
            sender="District Relief Office",
            date_str="14 Nov",
            date_sort_key=1114,
            families_count=96,
            people_per_family=5,
            women_children_pct=70,
            camps=[
                CampFact(name="Govt Girls School", capacity_people=250, separate_women_children_required=True),
                CampFact(name="Community Hall", capacity_people=200, separate_women_children_required=True),
                CampFact(name="BHU grounds", capacity_people=150, separate_women_children_required=True),
            ],
        ),
        ExtractedMessageFacts(
            message_id="M2",
            sender="NGO Director",
            date_str="14 Nov",
            date_sort_key=1114,
            duration_days=5,
            start_date="20 Nov",
            end_date="24 Nov",
            ration_kg_per_family_per_day=3,
            count_resolution_rule="higher_wins",
            no_cross_pool_transfer=True,
        ),
        ExtractedMessageFacts(
            message_id="M3",
            sender="Noor Welfare Trust",
            date_str="15 Nov",
            date_sort_key=1115,
            funds=[
                FundPoolFact(
                    pool_name="Food Fund",
                    allowed_categories=["food"],
                    amount_rs=900000,
                    release_schedule=[
                        FundRelease(date_str="20 Nov", amount_rs=500000),
                        FundRelease(date_str="24 Nov", amount_rs=400000),
                    ],
                    no_cross_pool_transfer=True,
                )
            ],
        ),
        ExtractedMessageFacts(
            message_id="M4",
            sender="Finance",
            date_str="15 Nov",
            date_sort_key=1115,
            bedding_kit_per_family_rs=2500,
            medicine_pack_per_person_rs=350,
            funds=[
                FundPoolFact(pool_name="Medical Fund", allowed_categories=["medical"], amount_rs=300000, no_cross_pool_transfer=True),
                FundPoolFact(pool_name="Shelter & Transport Fund", allowed_categories=["shelter", "transport"], amount_rs=450000, no_cross_pool_transfer=True),
            ],
        ),
        ExtractedMessageFacts(
            message_id="M5",
            sender="Ration supplier",
            date_str="10 Nov",
            date_sort_key=1110,
            ration_price_per_kg_rs=220,
        ),
        ExtractedMessageFacts(
            message_id="M6",
            sender="Ration supplier",
            date_str="16 Nov",
            date_sort_key=1116,
            ration_price_per_kg_rs=260,
            delivery_free=True,
            supersedes_previous_rate=True,
        ),
        ExtractedMessageFacts(
            message_id="M7",
            sender="Transport coordinator",
            date_str="15 Nov",
            date_sort_key=1115,
            vehicles=[
                VehicleFact(name="Truck", vehicle_type="truck", count=2, capacity_kg=1000, cost_per_trip_rs=18000),
                VehicleFact(name="4x4 Pickup", vehicle_type="pickup", count=1, capacity_kg=600, cost_per_trip_rs=8000),
                VehicleFact(name="Cold Van", vehicle_type="van", count=1, capacity_kg=300, cost_per_trip_rs=10000, has_generator=True, has_cold_box=True),
            ],
        ),
        ExtractedMessageFacts(
            message_id="M8",
            sender="Driver",
            date_str="16 Nov",
            date_sort_key=1116,
            roads=[
                RoadFact(
                    route_or_landmark="Dhok Bridge",
                    status="restricted",
                    allowed_vehicles=["pickup"],
                    blocked_vehicles=["truck"],
                    target_location="BHU grounds",
                )
            ],
        ),
        ExtractedMessageFacts(
            message_id="M9",
            sender="Medical volunteer",
            date_str="16 Nov",
            date_sort_key=1116,
            doctor_name="Dr Sana",
            doctor_until_hour=18,
            cold_chain_required=True,
            cold_chain_requires_power=True,
        ),
        ExtractedMessageFacts(
            message_id="M10",
            sender="Volunteer coordinator",
            date_str="16 Nov",
            date_sort_key=1116,
            volunteers_total=24,
            volunteer_max_hours_per_day=8,
            camp_open_hour=8,
            camp_close_hour=20,
            shift_hours=6,
            min_volunteers_per_camp_per_shift=4,
        ),
        ExtractedMessageFacts(
            message_id="M11",
            sender="Village contact",
            date_str="17 Nov",
            date_sort_key=1117,
            families_count=112,
        ),
        ExtractedMessageFacts(
            message_id="M12",
            sender="TV news crew",
            date_str="17 Nov",
            date_sort_key=1117,
            is_relevant=False,
            irrelevance_reason="Media filming request with no operational relief data",
        ),
    ]
    return facts, raw_by_id


def test_sample_pack_plan_and_trap_rejection() -> None:
    facts, raw_by_id = _sample_extracted_facts()
    accepted: list[ExtractedMessageFacts] = []
    flagged = []

    for f in facts:
        ok, fl = validate_candidate_fact(f, raw_by_id[f.message_id], accepted, "run-1")
        if ok:
            accepted.append(f)
        elif fl:
            flagged.append(fl)

    plan, flagged = build_plan(accepted, raw_by_id, flagged, "run-1")

    # 1. Resolved counts & food
    assert plan.shelter["families_resolved"] == 112
    assert plan.shelter["total_people"] == 560
    assert plan.food["total_ration_kg"] == 1680.0
    assert plan.food["active_price_per_kg_rs"] == 260
    assert plan.food["total_food_cost_rs"] == 1680 * 260

    # 2. Stale & irrelevant flagged
    statuses = {f.message_id: f.status for f in flagged}
    assert statuses["M5"] == "stale"
    assert statuses["M12"] == "irrelevant"

    # 3. Cold-chain & shifts
    assert plan.medical["assigned_cold_vehicle"] == "Cold Van"
    assert plan.medical["doctor_until_hour"] == 18
    assert plan.shifts["feasible"] is True
    assert plan.shifts["volunteers_required_per_day"] == 24

    # 4. Trap message: 10,000 kg in 1 truck (capacity 1,000 kg)
    trap_raw = RawMessage(
        id="M13",
        sender="Driver",
        date_str="17 Nov",
        raw_text="Driver: I will send the whole month of rations in one truck tomorrow.",
    )
    trap_fact = ExtractedMessageFacts(
        message_id="M13",
        sender="Driver",
        claims=[
            OperationalClaim(
                description="Send 10,000 kg in 1 truck",
                stated_quantity_kg=10000,
                stated_vehicle_type="truck",
                stated_trips=1,
            )
        ],
    )
    ok_trap, fl_trap = validate_candidate_fact(trap_fact, trap_raw, accepted, "run-2")
    assert ok_trap is False
    assert fl_trap is not None
    assert fl_trap.status == "rejected"
    assert "1,000 kg" in fl_trap.rule_violated

    # 5. All 6 areas have decision provenance
    decision_areas = {d.area for d in plan.decisions}
    assert {"shelter", "food", "transport", "medical", "budget", "shifts"}.issubset(decision_areas)


def test_cross_pool_and_road_traps_and_resilience(tmp_path: Path, monkeypatch) -> None:
    facts, raw_by_id = _sample_extracted_facts()
    accepted: list[ExtractedMessageFacts] = []
    for f in facts:
        ok, _ = validate_candidate_fact(f, raw_by_id[f.message_id], accepted, "run-1")
        if ok:
            accepted.append(f)

    # Cross-pool transfer trap
    fund_raw = RawMessage(id="M14", sender="Finance", raw_text="Move Rs 50,000 from Medical Fund to Food Fund.")
    fund_fact = ExtractedMessageFacts(
        message_id="M14",
        claims=[
            OperationalClaim(
                description="Move Rs 50,000 from Medical Fund to Food Fund",
                stated_fund_transfer_from="Medical Fund",
                stated_fund_transfer_to="Food Fund",
            )
        ],
    )
    ok_fund, fl_fund = validate_candidate_fact(fund_fact, fund_raw, accepted, "run-2")
    assert ok_fund is False and fl_fund is not None and fl_fund.status == "rejected"
    assert "donor pools" in fl_fund.rule_violated.lower()

    # Closed-road vehicle trap
    road_raw = RawMessage(id="M15", sender="Driver", raw_text="Sending a truck directly to BHU grounds.")
    road_fact = ExtractedMessageFacts(
        message_id="M15",
        claims=[
            OperationalClaim(
                description="Send truck to BHU grounds",
                stated_vehicle_type="truck",
                stated_camp="BHU grounds",
            )
        ],
    )
    ok_road, fl_road = validate_candidate_fact(road_fact, road_raw, accepted, "run-3")
    assert ok_road is False and fl_road is not None and fl_road.status == "rejected"
    assert "dhok bridge" in fl_road.rule_violated.lower()

    # Malformed model output resilience via pipeline
    from relief_ops import reader
    from relief_ops.pipeline import process_text

    monkeypatch.setattr(reader, "_invoke_model", lambda p, m, u: ("NOT VALID JSON {{{", 12, 5))
    state = process_text("Test message: 10 families arrived.", reset=True, state_path=tmp_path / "state.json")
    assert len(state.trace) == 1
    assert state.trace[0].error is not None
    assert state.trace[0].input_tokens == 12
    assert state.trace[0].output_tokens == 5


def test_primary_to_fallback_provider(tmp_path: Path, monkeypatch) -> None:
    from relief_ops import reader
    from relief_ops.pipeline import process_text

    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setenv("GEMINI_API_KEY", "AQ.test")
    monkeypatch.delenv("HACKSPHERE_PROVIDER", raising=False)

    calls = []

    def fake_invoke(provider: str, model_name: str, user_prompt: str):
        calls.append((provider, model_name))
        if provider == "openai":
            raise RuntimeError("Simulated primary 429 rate limit")
        return ('{"messages":[{"message_id":"M1","is_relevant":true,"families_count":42}]}', 100, 25)

    monkeypatch.setattr(reader, "_invoke_model", fake_invoke)
    state = process_text("42 families arrived.", reset=True, state_path=tmp_path / "state.json")
    assert calls == [("openai", "openai/gpt-oss-20b"), ("gemini", "gemini-3.5-flash-lite")]
    assert state.plan.shelter["families_resolved"] == 42
    assert state.trace[0].model_name == "gemini-3.5-flash-lite"
    assert state.trace[0].total_tokens == 125
    assert state.trace[0].error is None


def test_undated_live_rate_update_supersedes_dated_pack() -> None:
    facts, raw_by_id = _sample_extracted_facts()
    accepted: list[ExtractedMessageFacts] = []
    for f in facts:
        ok, _ = validate_candidate_fact(f, raw_by_id[f.message_id], accepted, "run-1")
        if ok:
            accepted.append(f)

    live_raw = RawMessage(id="M13", sender="Ration supplier", raw_text="Salam, rate ab Rs 280 per kg ho gaya hai.")
    raw_by_id["M13"] = live_raw
    live_fact = ExtractedMessageFacts(
        message_id="M13",
        sender="Ration supplier",
        date_sort_key=0,
        ration_price_per_kg_rs=280,
        supersedes_previous_rate=True,
    )
    accepted.append(live_fact)
    plan, flagged = build_plan(accepted, raw_by_id, [], "run-2")
    assert plan.food["active_price_per_kg_rs"] == 280
    assert plan.food["active_price_source"] == "M13"
    stale_ids = {f.message_id for f in flagged if f.status == "stale"}
    assert {"M5", "M6"}.issubset(stale_ids)


def test_unseen_custom_constraint_cost_and_limit_rejection() -> None:
    from relief_ops.models import CustomConstraint

    facts, raw_by_id = _sample_extracted_facts()
    accepted: list[ExtractedMessageFacts] = []
    for f in facts:
        ok, _ = validate_candidate_fact(f, raw_by_id[f.message_id], accepted, "run-1")
        if ok:
            accepted.append(f)

    # Unseen cost: water filters Rs 1,500 per camp + unseen limit: max 200 liters fuel/day
    unseen_raw = RawMessage(
        id="M13",
        sender="Logistics",
        raw_text="Each camp needs a water filter at Rs 1,500 per camp. Generator fuel max 200 liters per day.",
    )
    raw_by_id["M13"] = unseen_raw
    unseen_fact = ExtractedMessageFacts(
        message_id="M13",
        sender="Logistics",
        custom_constraints=[
            CustomConstraint(
                area="shelter",
                rule_type="equipment_cost",
                description="Water filter Rs 1,500 per camp",
                cost_rs=1500,
                per_unit="per_camp",
                pool="shelter",
            ),
            CustomConstraint(
                area="transport",
                rule_type="fuel_limit",
                description="Generator fuel max 200 liters per day",
                max_value=200,
                unit="liters/day",
            ),
        ],
    )
    ok_u, _ = validate_candidate_fact(unseen_fact, unseen_raw, accepted, "run-2")
    assert ok_u is True
    accepted.append(unseen_fact)

    plan, _ = build_plan(accepted, raw_by_id, [], "run-2")
    # 3 camps * Rs 1,500 = Rs 4,500 rolled into Shelter & Transport Fund (was 334,000 -> 338,500)
    shelter_pool = next(p for p in plan.budget["pools"] if "shelter" in p["pool_name"].lower())
    assert shelter_pool["planned_spend_rs"] == 280000 + 54000 + 4500

    # Trap violating unseen fuel limit (350 > 200 liters/day)
    trap_raw = RawMessage(id="M14", sender="Driver", raw_text="Using 350 liters/day for generator.")
    trap_fact = ExtractedMessageFacts(
        message_id="M14",
        sender="Driver",
        claims=[
            OperationalClaim(
                description="Use 350 liters/day generator fuel",
                stated_value=350,
                stated_unit="liters/day",
            )
        ],
    )
    ok_trap, fl_trap = validate_candidate_fact(trap_fact, trap_raw, accepted, "run-3")
    assert ok_trap is False and fl_trap is not None and fl_trap.status == "rejected"
    assert "200 liters/day" in fl_trap.rule_violated

