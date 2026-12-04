"""Deterministic constraint validator, conflict resolver, and 6-area relief planner."""

from __future__ import annotations

import math
from typing import Any

from .models import (
    CampFact,
    CustomConstraint,
    DecisionTraceItem,
    ExtractedMessageFacts,
    FlaggedMessage,
    FundPoolFact,
    RawMessage,
    ReliefPlan,
    RoadFact,
    VehicleFact,
)

PRIORITY_RULE_TEXT = (
    "Priority 1: Life-safety medical cold-chain & daily food rations; "
    "Priority 2: Shelter capacity & women-and-children separate sections + bedding; "
    "Priority 3: Additional transport trips & non-critical buffer. "
    "Donor fund pools never cross."
)


def _match_vehicle(vehicles: list[VehicleFact], query: str | None) -> VehicleFact | None:
    if not query:
        return None
    q = query.lower().strip()
    for v in vehicles:
        if q in v.name.lower() or q in v.vehicle_type.lower() or v.vehicle_type.lower() in q:
            return v
    return None


def validate_candidate_fact(
    candidate: ExtractedMessageFacts,
    raw_msg: RawMessage,
    accepted_facts: list[ExtractedMessageFacts],
    run_id: str,
) -> tuple[bool, FlaggedMessage | None]:
    """Validate a single extracted message against all active rules and physical invariants.

    Returns (True, None) if accepted, or (False, FlaggedMessage) if rejected/irrelevant.
    """
    if not candidate.is_relevant:
        return False, FlaggedMessage(
            message_id=candidate.message_id,
            sender=candidate.sender or raw_msg.sender,
            date_str=candidate.date_str or raw_msg.date_str,
            raw_text=raw_msg.raw_text,
            status="irrelevant",
            reason=candidate.irrelevance_reason or "Message contains no operational relief data.",
            rule_violated="Relevance filter: non-operational message",
            run_id=run_id,
        )

    # Gather active fleet, roads, fund isolation, and shift limits from accepted facts + candidate
    all_vehicles: list[VehicleFact] = []
    all_roads: list[RoadFact] = []
    all_custom: list[CustomConstraint] = []
    no_cross_pool = bool(candidate.no_cross_pool_transfer)
    max_vol_hours: int | None = candidate.volunteer_max_hours_per_day

    for f in accepted_facts:
        all_vehicles.extend(f.vehicles)
        all_roads.extend(f.roads)
        all_custom.extend(f.custom_constraints)
        if f.no_cross_pool_transfer:
            no_cross_pool = True
        for pool in f.funds:
            if pool.no_cross_pool_transfer:
                no_cross_pool = True
        if f.volunteer_max_hours_per_day is not None:
            max_vol_hours = f.volunteer_max_hours_per_day

    all_vehicles.extend(candidate.vehicles)
    all_roads.extend(candidate.roads)
    all_custom.extend(candidate.custom_constraints)

    # Check every operational claim in the candidate message
    for claim in candidate.claims:
        # 1. Vehicle capacity check
        if claim.stated_quantity_kg is not None and claim.stated_vehicle_type:
            matched = _match_vehicle(all_vehicles, claim.stated_vehicle_type)
            trips = claim.stated_trips or 1
            if matched and matched.capacity_kg > 0:
                max_load = matched.capacity_kg * trips
                if claim.stated_quantity_kg > max_load:
                    rule = (
                        f"Transport weight limit: {matched.name} capacity is "
                        f"{matched.capacity_kg:,} kg/trip ({max_load:,} kg for {trips} trip(s)), "
                        f"cannot carry {claim.stated_quantity_kg:,.0f} kg."
                    )
                    return False, FlaggedMessage(
                        message_id=candidate.message_id,
                        sender=candidate.sender or raw_msg.sender,
                        date_str=candidate.date_str or raw_msg.date_str,
                        raw_text=raw_msg.raw_text,
                        status="rejected",
                        reason=f"Claim '{claim.description}' exceeds vehicle capacity.",
                        rule_violated=rule,
                        run_id=run_id,
                    )

        # 2. Cross-pool fund transfer check
        if no_cross_pool and claim.stated_fund_transfer_from and claim.stated_fund_transfer_to:
            if claim.stated_fund_transfer_from.lower() != claim.stated_fund_transfer_to.lower():
                rule = (
                    f"Restricted funds rule: money must not move between donor pools "
                    f"({claim.stated_fund_transfer_from} -> {claim.stated_fund_transfer_to})."
                )
                return False, FlaggedMessage(
                    message_id=candidate.message_id,
                    sender=candidate.sender or raw_msg.sender,
                    date_str=candidate.date_str or raw_msg.date_str,
                    raw_text=raw_msg.raw_text,
                    status="rejected",
                    reason=f"Claim '{claim.description}' violates donor fund isolation.",
                    rule_violated=rule,
                    run_id=run_id,
                )

        # 3. Road / vehicle restriction check
        if claim.stated_camp and claim.stated_vehicle_type:
            for road in all_roads:
                if road.status in ("closed", "restricted") and road.target_location:
                    if road.target_location.lower() in claim.stated_camp.lower():
                        v_lower = claim.stated_vehicle_type.lower()
                        if any(b.lower() in v_lower for b in road.blocked_vehicles) or (
                            road.allowed_vehicles
                            and not any(a.lower() in v_lower for a in road.allowed_vehicles)
                        ):
                            rule = (
                                f"Road restriction at {road.route_or_landmark}: "
                                f"{claim.stated_vehicle_type} cannot reach {road.target_location}."
                            )
                            return False, FlaggedMessage(
                                message_id=candidate.message_id,
                                sender=candidate.sender or raw_msg.sender,
                                date_str=candidate.date_str or raw_msg.date_str,
                                raw_text=raw_msg.raw_text,
                                status="rejected",
                                reason=f"Claim '{claim.description}' uses a blocked vehicle on a closed route.",
                                rule_violated=rule,
                                run_id=run_id,
                            )

        # 4. Volunteer max hours check
        if max_vol_hours is not None and claim.stated_hours is not None:
            if claim.stated_hours > max_vol_hours:
                rule = (
                    f"Volunteer shift limit: nobody works more than {max_vol_hours} hours/day "
                    f"(proposed {claim.stated_hours} hours)."
                )
                return False, FlaggedMessage(
                    message_id=candidate.message_id,
                    sender=candidate.sender or raw_msg.sender,
                    date_str=candidate.date_str or raw_msg.date_str,
                    raw_text=raw_msg.raw_text,
                    status="rejected",
                    reason=f"Claim '{claim.description}' exceeds daily volunteer hour limit.",
                    rule_violated=rule,
                    run_id=run_id,
                )

        # 5. Unseen / custom numeric constraint checks
        if claim.stated_value is not None:
            c_unit = claim.stated_unit.lower().strip()
            for cc in all_custom:
                cc_unit = cc.unit.lower().strip()
                if c_unit and cc_unit and (c_unit not in cc_unit and cc_unit not in c_unit):
                    continue
                upper = cc.max_value if cc.max_value is not None else cc.limit_value
                if upper is not None and claim.stated_value > upper:
                    rule = (
                        f"Custom constraint ({cc.area}): {cc.description} "
                        f"(max {upper:g} {cc.unit}, proposed {claim.stated_value:g} {claim.stated_unit})."
                    )
                    return False, FlaggedMessage(
                        message_id=candidate.message_id,
                        sender=candidate.sender or raw_msg.sender,
                        date_str=candidate.date_str or raw_msg.date_str,
                        raw_text=raw_msg.raw_text,
                        status="rejected",
                        reason=f"Claim '{claim.description}' violates {cc.area} constraint.",
                        rule_violated=rule,
                        run_id=run_id,
                    )
                if cc.min_value is not None and claim.stated_value < cc.min_value:
                    rule = (
                        f"Custom constraint ({cc.area}): {cc.description} "
                        f"(min {cc.min_value:g} {cc.unit}, proposed {claim.stated_value:g} {claim.stated_unit})."
                    )
                    return False, FlaggedMessage(
                        message_id=candidate.message_id,
                        sender=candidate.sender or raw_msg.sender,
                        date_str=candidate.date_str or raw_msg.date_str,
                        raw_text=raw_msg.raw_text,
                        status="rejected",
                        reason=f"Claim '{claim.description}' violates {cc.area} minimum.",
                        rule_violated=rule,
                        run_id=run_id,
                    )

    return True, None


def build_plan(
    accepted_facts: list[ExtractedMessageFacts],
    raw_messages_by_id: dict[str, RawMessage],
    existing_flagged: list[FlaggedMessage],
    run_id: str,
) -> tuple[ReliefPlan, list[FlaggedMessage]]:
    """Deterministically compute the 6-area relief plan from accepted facts."""
    decisions: list[DecisionTraceItem] = []
    flagged = [f for f in existing_flagged if f.status != "stale"]

    # --- 1. Operation Duration ---
    duration_days = 5
    date_range = ""
    duration_src: list[str] = []
    for f in accepted_facts:
        if f.duration_days is not None:
            duration_days = f.duration_days
            duration_src = [f.message_id]
        if f.start_date and f.end_date:
            date_range = f"{f.start_date} to {f.end_date}"

    # --- 2. Population & Family Count Resolution ---
    count_rule = "higher_wins"
    count_rule_src: list[str] = []
    family_counts: list[tuple[int, int, str]] = []  # (count, date_sort_key, msg_id)
    people_per_family = 5
    women_children_pct = 70.0
    pop_sources: list[str] = []

    for f in accepted_facts:
        if f.count_resolution_rule:
            count_rule = f.count_resolution_rule
            count_rule_src.append(f.message_id)
        if f.families_count is not None:
            family_counts.append((f.families_count, f.date_sort_key, f.message_id))
            pop_sources.append(f.message_id)
        if f.people_per_family is not None:
            people_per_family = f.people_per_family
        if f.women_children_pct is not None:
            women_children_pct = f.women_children_pct

    resolved_families = 0
    if family_counts:
        if count_rule == "higher_wins":
            best = max(family_counts, key=lambda x: x[0])
            resolved_families = best[0]
        elif count_rule == "latest_wins":
            best = max(family_counts, key=lambda x: x[1])
            resolved_families = best[0]
        else:
            resolved_families = family_counts[0][0]

        decisions.append(
            DecisionTraceItem(
                area="shelter",
                decision=f"Resolved family count to {resolved_families} families ({resolved_families * people_per_family} people).",
                source_message_ids=list(dict.fromkeys(pop_sources + count_rule_src)),
                rule=f"Count resolution rule: {count_rule}",
            )
        )

    total_people = resolved_families * people_per_family
    women_children_people = round(total_people * (women_children_pct / 100.0))

    # --- 3. Food & Ration Pricing (Detect Stale Rates) ---
    ration_kg_per_fam_day = 0.0
    ration_src: list[str] = []
    price_entries: list[tuple[int, int, bool, str, ExtractedMessageFacts]] = []
    delivery_free = False

    for f in accepted_facts:
        if f.ration_kg_per_family_per_day is not None:
            ration_kg_per_fam_day = f.ration_kg_per_family_per_day
            ration_src.append(f.message_id)
        if f.ration_price_per_kg_rs is not None:
            price_entries.append(
                (f.date_sort_key, f.ration_price_per_kg_rs, f.supersedes_previous_rate, f.message_id, f)
            )
        if f.delivery_free is not None:
            delivery_free = f.delivery_free

    active_price_rs = 0
    active_price_msg = ""
    if price_entries:
        # Undated live updates arrive after earlier dated messages, so inherit the highest date seen so far
        max_date_seen = max((e[0] for e in price_entries if e[0] > 0), default=0)
        latest_idx = max(
            range(len(price_entries)),
            key=lambda idx: (price_entries[idx][0] if price_entries[idx][0] > 0 else max_date_seen, idx),
        )
        active_price_rs = price_entries[latest_idx][1]
        active_price_msg = price_entries[latest_idx][3]
        for idx, (dkey, price, _, mid, fact_obj) in enumerate(price_entries):
            if idx != latest_idx:
                raw_m = raw_messages_by_id.get(mid)
                flagged.append(
                    FlaggedMessage(
                        message_id=mid,
                        sender=fact_obj.sender or (raw_m.sender if raw_m else "Unknown"),
                        date_str=fact_obj.date_str or (raw_m.date_str if raw_m else ""),
                        raw_text=raw_m.raw_text if raw_m else "",
                        status="stale",
                        reason=f"Superseded ration rate Rs {price}/kg replaced by Rs {active_price_rs}/kg from {active_price_msg}.",
                        rule_violated="Latest-rate rule: older supplier quote superseded",
                        run_id=run_id,
                    )
                )

    daily_ration_kg = resolved_families * ration_kg_per_fam_day
    total_ration_kg = daily_ration_kg * duration_days
    total_food_cost_rs = round(total_ration_kg * active_price_rs)

    decisions.append(
        DecisionTraceItem(
            area="food",
            decision=f"Total 5-day ration = {total_ration_kg:,.0f} kg at Rs {active_price_rs}/kg = Rs {total_food_cost_rs:,}.",
            source_message_ids=list(dict.fromkeys(ration_src + ([active_price_msg] if active_price_msg else []))),
            rule="Latest valid supplier rate applied; daily ration = families * kg/family/day * days",
        )
    )

    # --- 4. Shelter & Camps ---
    camps: dict[str, CampFact] = {}
    camp_sources: list[str] = []
    bedding_per_family_rs = 0
    for f in accepted_facts:
        if f.camps:
            camp_sources.append(f.message_id)
            for c in f.camps:
                camps[c.name] = c
        if f.bedding_kit_per_family_rs is not None:
            bedding_per_family_rs = f.bedding_kit_per_family_rs
            camp_sources.append(f.message_id)

    total_camp_capacity = sum(c.capacity_people for c in camps.values())
    shelter_shortfall_people = max(0, total_people - total_camp_capacity)
    bedding_cost_rs = resolved_families * bedding_per_family_rs

    # Allocate people to camps proportionally / up to capacity
    remaining_people = total_people
    camp_allocations: list[dict[str, Any]] = []
    for c in camps.values():
        assigned = min(c.capacity_people, remaining_people)
        remaining_people -= assigned
        wc_assigned = round(assigned * (women_children_pct / 100.0))
        camp_allocations.append(
            {
                "name": c.name,
                "capacity_people": c.capacity_people,
                "assigned_people": assigned,
                "women_children_separate_section": wc_assigned,
                "separate_section_required": c.separate_women_children_required,
            }
        )

    # --- 5. Transport & Road Restrictions ---
    vehicles: list[VehicleFact] = []
    roads: list[RoadFact] = []
    transport_sources: list[str] = []
    for f in accepted_facts:
        if f.vehicles or f.roads:
            transport_sources.append(f.message_id)
        vehicles.extend(f.vehicles)
        roads.extend(f.roads)

    cold_vans = [v for v in vehicles if v.has_cold_box and v.has_generator]
    pickups = [v for v in vehicles if "pickup" in v.name.lower() or "pickup" in v.vehicle_type.lower() or "4x4" in v.name.lower()]
    trucks = [v for v in vehicles if "truck" in v.name.lower() or "truck" in v.vehicle_type.lower()]

    # Estimate cargo share for pickup-only camps vs truck-accessible camps
    pickup_only_locations = [r.target_location for r in roads if r.status in ("closed", "restricted") and r.target_location]
    pickup_share_ratio = 0.0
    if pickup_only_locations and total_camp_capacity > 0:
        restricted_cap = sum(
            c.capacity_people
            for c in camps.values()
            if any(loc.lower() in c.name.lower() for loc in pickup_only_locations)
        )
        pickup_share_ratio = restricted_cap / total_camp_capacity

    cargo_to_pickup_kg = round(total_ration_kg * pickup_share_ratio, 1)
    cargo_to_trucks_kg = round(total_ration_kg - cargo_to_pickup_kg, 1)

    pickup_cap = pickups[0].capacity_kg if pickups and pickups[0].capacity_kg > 0 else 600
    pickup_cost = pickups[0].cost_per_trip_rs if pickups else 0
    pickup_trips = math.ceil(cargo_to_pickup_kg / pickup_cap) if cargo_to_pickup_kg > 0 else 0

    truck_cap = trucks[0].capacity_kg if trucks and trucks[0].capacity_kg > 0 else 1000
    truck_cost = trucks[0].cost_per_trip_rs if trucks else 0
    truck_trips = math.ceil(cargo_to_trucks_kg / truck_cap) if cargo_to_trucks_kg > 0 else 0

    # Cold-chain van trip(s) for medical supplies
    cold_van_trips = 1 if cold_vans else 0
    cold_van_cost = cold_vans[0].cost_per_trip_rs if cold_vans else 0

    total_transport_cost_rs = (
        pickup_trips * pickup_cost + truck_trips * truck_cost + cold_van_trips * cold_van_cost
    )

    decisions.append(
        DecisionTraceItem(
            area="transport",
            decision=(
                f"Assigned {truck_trips} truck trip(s) ({cargo_to_trucks_kg:,.0f} kg), "
                f"{pickup_trips} pickup trip(s) for restricted-road camp ({cargo_to_pickup_kg:,.0f} kg), "
                f"and {cold_van_trips} cold-box+generator van trip(s)."
            ),
            source_message_ids=list(dict.fromkeys(transport_sources)),
            rule="Vehicle weight limits & closed-road restrictions enforced; cold-chain uses powered cold-box van",
        )
    )

    # --- 6. Medical ---
    med_pack_rs = 0
    doctor_name = ""
    doctor_until = None
    cold_chain_req = False
    cold_chain_pwr = False
    med_sources: list[str] = []
    for f in accepted_facts:
        if any(
            x is not None
            for x in [f.medicine_pack_per_person_rs, f.doctor_name, f.doctor_until_hour, f.cold_chain_required]
        ):
            med_sources.append(f.message_id)
        if f.medicine_pack_per_person_rs is not None:
            med_pack_rs = f.medicine_pack_per_person_rs
        if f.doctor_name:
            doctor_name = f.doctor_name
        if f.doctor_until_hour is not None:
            doctor_until = f.doctor_until_hour
        if f.cold_chain_required is not None:
            cold_chain_req = f.cold_chain_required
        if f.cold_chain_requires_power is not None:
            cold_chain_pwr = f.cold_chain_requires_power

    medical_cost_rs = total_people * med_pack_rs

    decisions.append(
        DecisionTraceItem(
            area="medical",
            decision=(
                f"{total_people} medicine packs (Rs {medical_cost_rs:,}); "
                f"{doctor_name or 'Doctor'} until {doctor_until or '—'}:00; "
                f"cold-chain vehicle: {cold_vans[0].name if cold_vans else 'None'}."
            ),
            source_message_ids=list(dict.fromkeys(med_sources)),
            rule="Cold-chain medicines require powered cold-box vehicle; doctor hours reflected in shifts",
        )
    )

    # --- 7. Budget (Strict Pool Isolation) ---
    pools: list[FundPoolFact] = []
    budget_sources: list[str] = []
    for f in accepted_facts:
        if f.funds:
            budget_sources.append(f.message_id)
            pools.extend(f.funds)

    # Compute any unseen custom constraint costs before building budget pools
    custom_costs_by_pool: dict[str, int] = {}
    camp_count_for_cost = max(1, len(camps))
    for f in accepted_facts:
        for cc in f.custom_constraints:
            if cc.cost_rs is None or cc.cost_rs <= 0:
                continue
            pu = cc.per_unit.lower().strip()
            if pu == "per_family":
                amt = round(cc.cost_rs * resolved_families)
            elif pu == "per_person":
                amt = round(cc.cost_rs * total_people)
            elif pu == "per_camp":
                amt = round(cc.cost_rs * camp_count_for_cost)
            elif pu == "per_day":
                amt = round(cc.cost_rs * duration_days)
            elif pu == "per_family_per_day":
                amt = round(cc.cost_rs * resolved_families * duration_days)
            else:
                amt = round(cc.cost_rs)
            target_key = (cc.pool or cc.area).lower().strip()
            custom_costs_by_pool[target_key] = custom_costs_by_pool.get(target_key, 0) + amt

    pool_summaries: list[dict[str, Any]] = []
    for p in pools:
        cats = [c.lower() for c in p.allowed_categories]
        pname = p.pool_name.lower()
        allocated_cost = 0
        if "food" in pname or "food" in cats:
            allocated_cost = total_food_cost_rs + custom_costs_by_pool.get("food", 0)
        elif "medical" in pname or "medical" in cats:
            allocated_cost = medical_cost_rs + custom_costs_by_pool.get("medical", 0)
        elif "shelter" in pname or "transport" in pname or "shelter" in cats or "transport" in cats:
            allocated_cost = (
                bedding_cost_rs
                + total_transport_cost_rs
                + custom_costs_by_pool.get("shelter", 0)
                + custom_costs_by_pool.get("transport", 0)
            )
        else:
            for k, v in custom_costs_by_pool.items():
                if k in pname or k in cats:
                    allocated_cost += v

        pool_summaries.append(
            {
                "pool_name": p.pool_name,
                "allowed_categories": p.allowed_categories,
                "committed_rs": p.amount_rs,
                "planned_spend_rs": allocated_cost,
                "remaining_rs": p.amount_rs - allocated_cost,
                "within_budget": allocated_cost <= p.amount_rs,
                "release_schedule": [r.model_dump() for r in p.release_schedule],
                "isolated": True,
            }
        )

    decisions.append(
        DecisionTraceItem(
            area="budget",
            decision="All donor fund pools kept strictly isolated with zero cross-pool transfers.",
            source_message_ids=list(dict.fromkeys(budget_sources)),
            rule=PRIORITY_RULE_TEXT,
        )
    )

    # --- 8. Volunteer Shifts ---
    vol_total = 0
    vol_max_h = 8
    open_h = 8
    close_h = 20
    shift_h = 6
    min_per_camp = 4
    shift_sources: list[str] = []
    for f in accepted_facts:
        if any(
            x is not None
            for x in [
                f.volunteers_total,
                f.volunteer_max_hours_per_day,
                f.camp_open_hour,
                f.camp_close_hour,
                f.shift_hours,
                f.min_volunteers_per_camp_per_shift,
            ]
        ):
            shift_sources.append(f.message_id)
        if f.volunteers_total is not None:
            vol_total = f.volunteers_total
        if f.volunteer_max_hours_per_day is not None:
            vol_max_h = f.volunteer_max_hours_per_day
        if f.camp_open_hour is not None:
            open_h = f.camp_open_hour
        if f.camp_close_hour is not None:
            close_h = f.camp_close_hour
        if f.shift_hours is not None:
            shift_h = f.shift_hours
        if f.min_volunteers_per_camp_per_shift is not None:
            min_per_camp = f.min_volunteers_per_camp_per_shift

    camp_count = max(1, len(camps))
    operating_hours = max(1, close_h - open_h)
    shifts_per_day = max(1, math.ceil(operating_hours / max(1, shift_h)))
    volunteers_needed_per_shift = camp_count * min_per_camp
    total_volunteer_slots_day = shifts_per_day * volunteers_needed_per_shift
    # Since nobody works > 8h/day and each shift is 6h, each volunteer can work at most 1 shift/day
    max_shifts_per_volunteer_day = max(1, vol_max_h // max(1, shift_h))
    volunteers_required_unique = math.ceil(total_volunteer_slots_day / max_shifts_per_volunteer_day)

    shift_schedule = []
    for s_idx in range(shifts_per_day):
        s_start = open_h + s_idx * shift_h
        s_end = min(close_h, s_start + shift_h)
        doc_note = ""
        if doctor_name and doctor_until is not None:
            if s_start < doctor_until <= s_end:
                doc_note = f"{doctor_name} available until {doctor_until}:00"
            elif s_end <= doctor_until:
                doc_note = f"{doctor_name} on duty full shift"
            else:
                doc_note = f"{doctor_name} off duty (leaves at {doctor_until}:00)"
        shift_schedule.append(
            {
                "shift": f"Shift {s_idx + 1} ({s_start:02d}:00–{s_end:02d}:00)",
                "volunteers_per_camp": min_per_camp,
                "total_volunteers": volunteers_needed_per_shift,
                "doctor_coverage": doc_note,
            }
        )

    decisions.append(
        DecisionTraceItem(
            area="shifts",
            decision=(
                f"{shifts_per_day} shift(s)/day across {camp_count} camp(s) requiring "
                f"{volunteers_required_unique} volunteers/day (confirmed: {vol_total})."
            ),
            source_message_ids=list(dict.fromkeys(shift_sources)),
            rule=f"Max {vol_max_h}h/day per volunteer; min {min_per_camp} volunteers/camp/shift",
        )
    )

    # --- 9. Custom / Unseen Constraints ---
    custom_list: list[dict[str, Any]] = []
    for f in accepted_facts:
        for cc in f.custom_constraints:
            custom_list.append(
                {
                    "source_message_id": f.message_id,
                    "area": cc.area,
                    "rule_type": cc.rule_type,
                    "description": cc.description,
                    "limit_value": cc.limit_value,
                    "unit": cc.unit,
                }
            )

    plan = ReliefPlan(
        operation_days=duration_days,
        date_range=date_range,
        priority_rule=PRIORITY_RULE_TEXT,
        shelter={
            "families_resolved": resolved_families,
            "people_per_family": people_per_family,
            "total_people": total_people,
            "women_children_pct": women_children_pct,
            "women_children_people": women_children_people,
            "total_camp_capacity": total_camp_capacity,
            "capacity_shortfall_people": shelter_shortfall_people,
            "bedding_kits_needed": resolved_families,
            "bedding_kit_unit_rs": bedding_per_family_rs,
            "bedding_total_rs": bedding_cost_rs,
            "camps": camp_allocations,
        },
        food={
            "ration_kg_per_family_per_day": ration_kg_per_fam_day,
            "daily_ration_kg": daily_ration_kg,
            "total_ration_kg": total_ration_kg,
            "active_price_per_kg_rs": active_price_rs,
            "active_price_source": active_price_msg,
            "delivery_free": delivery_free,
            "total_food_cost_rs": total_food_cost_rs,
        },
        transport={
            "fleet": [v.model_dump() for v in vehicles],
            "roads": [r.model_dump() for r in roads],
            "pickup_only_locations": pickup_only_locations,
            "cargo_to_trucks_kg": cargo_to_trucks_kg,
            "truck_trips": truck_trips,
            "cargo_to_pickup_kg": cargo_to_pickup_kg,
            "pickup_trips": pickup_trips,
            "cold_van_trips": cold_van_trips,
            "total_transport_cost_rs": total_transport_cost_rs,
        },
        medical={
            "medicine_packs_needed": total_people,
            "medicine_pack_unit_rs": med_pack_rs,
            "total_medical_cost_rs": medical_cost_rs,
            "doctor_name": doctor_name,
            "doctor_until_hour": doctor_until,
            "cold_chain_required": cold_chain_req,
            "cold_chain_requires_power": cold_chain_pwr,
            "assigned_cold_vehicle": cold_vans[0].name if cold_vans else "None available",
        },
        budget={
            "pools": pool_summaries,
            "total_committed_rs": sum(p.amount_rs for p in pools),
            "total_planned_spend_rs": sum(ps["planned_spend_rs"] for ps in pool_summaries),
            "cross_pool_transfers_allowed": False,
        },
        shifts={
            "volunteers_confirmed": vol_total,
            "volunteers_required_per_day": volunteers_required_unique,
            "feasible": vol_total >= volunteers_required_unique,
            "max_hours_per_volunteer_day": vol_max_h,
            "shifts_per_day": shifts_per_day,
            "schedule": shift_schedule,
        },
        custom_constraints=custom_list,
        decisions=decisions,
    )
    return plan, flagged
