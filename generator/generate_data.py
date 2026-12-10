"""Seeded, reproducible synthetic ticket history generator for Rimu Energy (fictional).

Produces a 12-month star-schema dataset (FY26: 2025-04-01 to 2026-03-31) aligned with
SwitchDesk NZ's deterministic triage rules, SLA targets, safety modifiers, and support tiers.

Usage:
    python -m generator.generate_data --out data --seed 20260331 --tickets 2460
"""

from __future__ import annotations

import argparse
import csv
import math
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from generator.taxonomy import (
    DISTRIBUTORS,
    GROUPS,
    ICP_REGION_TAGS,
    LOSING_TRADERS,
    MEPS,
    PRIORITIES,
    PRIORITY_BY_ID,
    RETAILER_CODE,
    RULE_BY_ID,
    RULES,
    RuleSpec,
)

DEFAULT_SEED = 20260331
DEFAULT_TICKET_COUNT = 2460
START_DATE = date(2025, 4, 1)
END_DATE = date(2026, 3, 31)
SNAPSHOT_END = datetime(2026, 3, 31, 23, 59, 59)

# Monthly seasonality multipliers (NZ electricity retail: winter Jun-Aug peak, Oct SFTP incident)
MONTH_MULTIPLIER: Dict[int, float] = {
    4: 0.92,   # Apr 2025 (Autumn)
    5: 1.00,   # May 2025
    6: 1.18,   # Jun 2025 (Winter start)
    7: 1.26,   # Jul 2025 (Winter peak)
    8: 1.20,   # Aug 2025 (Winter late)
    9: 1.02,   # Sep 2025 (Spring)
    10: 1.10,  # Oct 2025 (Synthetic SFTP incident)
    11: 0.94,  # Nov 2025
    12: 0.86,  # Dec 2025 (Summer holiday dip)
    1: 0.88,   # Jan 2026 (Summer)
    2: 0.94,   # Feb 2026
    3: 1.00,   # Mar 2026 (End of FY26)
}

# Incident cluster window: simulated Registry SFTP gateway auth/schema stall
INCIDENT_DATES: Tuple[date, ...] = (date(2025, 10, 14), date(2025, 10, 15))
INCIDENT_EXTRA_TICKETS = 32


def _weighted_choice(rng: random.Random, items: Sequence[Tuple[str, float]]) -> str:
    total = sum(w for _, w in items)
    r = rng.random() * total
    upto = 0.0
    for val, weight in items:
        upto += weight
        if r <= upto:
            return val
    return items[-1][0]


def _make_synthetic_icp(rng: random.Random) -> str:
    """Generate a non-colliding synthetic ICP: 999 + 7 digits + Z[1-4] + 3 digits."""
    body = rng.randint(1_000_000, 9_999_999)
    region = rng.choice(ICP_REGION_TAGS)
    suffix = rng.randint(100, 999)
    return f"999{body}{region}{suffix}"


def _pick_counterparty(rng: random.Random, pool: str) -> str:
    if pool == "TRADER":
        return rng.choice(LOSING_TRADERS)
    if pool == "MEP":
        return rng.choice(MEPS)
    if pool == "DISTRIBUTOR":
        return rng.choice(DISTRIBUTORS)
    return RETAILER_CODE


def _nz_fy_label(d: date) -> str:
    fy_year = d.year + 1 if d.month >= 4 else d.year
    return f"FY{str(fy_year)[-2:]}"


def build_dim_date(start: date = START_DATE, end: date = END_DATE) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    cur = start
    while cur <= end:
        quarter = (cur.month - 1) // 3 + 1
        dow_num = cur.isoweekday()  # 1=Mon .. 7=Sun
        rows.append(
            {
                "date_key": int(cur.strftime("%Y%m%d")),
                "date": cur.isoformat(),
                "year": cur.year,
                "quarter": f"Q{quarter}",
                "month_number": cur.month,
                "month_name": cur.strftime("%B"),
                "month_short": cur.strftime("%b"),
                "year_month": cur.strftime("%Y-%m"),
                "year_month_sort": cur.year * 100 + cur.month,
                "week_of_year": int(cur.strftime("%W")),
                "day_of_week_num": dow_num,
                "day_of_week": cur.strftime("%A"),
                "is_weekend": 1 if dow_num >= 6 else 0,
                "nz_fy": _nz_fy_label(cur),
            }
        )
        cur += timedelta(days=1)
    return rows


def build_dim_priority() -> List[Dict[str, object]]:
    return [
        {
            "priority_id": p.priority_id,
            "priority_label": p.priority_label,
            "priority_rank": p.priority_rank,
            "first_response_minutes": p.first_response_minutes,
            "resolution_target_minutes": p.resolution_target_minutes,
            "resolution_target_hours": round(p.resolution_target_minutes / 60.0, 2),
            "can_pause": p.can_pause,
        }
        for p in PRIORITIES
    ]


def build_dim_rule() -> List[Dict[str, object]]:
    return [
        {
            "rule_id": r.rule_id,
            "rule_order": r.rule_order,
            "rule_name": r.rule_name,
            "category": r.category,
            "category_label": r.category_label,
            "default_priority": r.default_priority,
            "default_tier": r.default_tier,
            "primary_kb": r.primary_kb,
        }
        for r in RULES
    ]


def build_dim_group() -> List[Dict[str, object]]:
    return [
        {
            "group_id": g.group_id,
            "group_name": g.group_name,
            "support_tier": g.support_tier,
            "tier_rank": g.tier_rank,
            "domain_focus": g.domain_focus,
        }
        for g in GROUPS
    ]


def _sample_day_schedule(
    rng: random.Random,
    start: date,
    end: date,
    total_regular: int,
) -> List[date]:
    days: List[date] = []
    weights: List[float] = []
    cur = start
    while cur <= end:
        m_mult = MONTH_MULTIPLIER[cur.month]
        # Weekday support intake is higher than weekends
        dow_mult = 1.0 if cur.isoweekday() <= 5 else 0.42
        days.append(cur)
        weights.append(m_mult * dow_mult)
        cur += timedelta(days=1)

    total_w = sum(weights)
    cumulative: List[float] = []
    running = 0.0
    for w in weights:
        running += w / total_w
        cumulative.append(running)

    chosen: List[date] = []
    for _ in range(total_regular):
        r = rng.random()
        # binary search
        lo, hi = 0, len(cumulative) - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if cumulative[mid] < r:
                lo = mid + 1
            else:
                hi = mid
        chosen.append(days[lo])
    return chosen


def _sample_created_timestamp(rng: random.Random, d: date) -> datetime:
    # Realistic NZ support desk arrival curve (business hours 07:30-18:30 weighted)
    if rng.random() < 0.78:
        hour = rng.randint(8, 17)
    else:
        hour = rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 18, 19, 20, 21, 22, 23])
    minute = rng.randint(0, 59)
    second = rng.randint(0, 59)
    return datetime(d.year, d.month, d.day, hour, minute, second)


def _sample_net_resolution_minutes(
    rng: random.Random,
    priority_id: str,
    rule_id: str,
    final_tier: str,
    was_reopened: bool,
    is_incident: bool,
) -> int:
    """Sample realistic net active work duration (minutes) relative to SLA target."""
    target = PRIORITY_BY_ID[priority_id].resolution_target_minutes

    # Base log-normal median ratio of target SLA
    base_ratio_by_priority = {
        "P1": 0.52,
        "P2": 0.56,
        "P3": 0.50,
        "P4": 0.44,
    }
    ratio = base_ratio_by_priority[priority_id]

    if final_tier == "L3":
        ratio *= 1.28
    elif final_tier == "L2":
        ratio *= 1.04

    if rule_id in ("RULE-001", "RULE-004", "RULE-999"):
        ratio *= 1.12
    if was_reopened:
        ratio *= 1.35
    if is_incident:
        ratio *= 1.45

    sigma = 0.52 if priority_id in ("P1", "P2") else 0.58
    sampled = rng.lognormvariate(math.log(max(15.0, target * ratio)), sigma)
    # Clamp to sensible operational bounds
    min_mins = 12 if priority_id == "P1" else 20
    max_mins = int(target * 4.5)
    return max(min_mins, min(max_mins, int(round(sampled))))


def _build_ticket(
    rng: random.Random,
    seq: int,
    created_at: datetime,
    rule: RuleSpec,
    is_incident: bool = False,
) -> Dict[str, object]:
    # 1. Base priority
    if is_incident:
        base_priority = "P1" if rng.random() < 0.72 else "P2"
    else:
        base_priority = _weighted_choice(rng, rule.priority_dist)

    # 2. MDC & Disconnection Risk signals (winter lift for billing/payments)
    is_winter = created_at.month in (6, 7, 8)
    mdc_rate = 0.065 if is_winter else 0.045
    is_mdc = 1 if rng.random() < mdc_rate else 0

    disc_prob = rule.disc_risk_prob * (1.35 if is_winter else 1.0)
    is_disc_risk = 1 if rng.random() < min(0.45, disc_prob) else 0

    # 3. Apply SwitchDesk NZ cross-cutting safety modifiers (upgrade only)
    priority_id = base_priority
    modifier_applied = "NONE"

    mdc_trigger = bool(is_mdc) and (rule.mdc_eligible or bool(is_disc_risk))
    if mdc_trigger:
        priority_id = "P1"
        modifier_applied = "MOD-MDC-01"
    elif is_disc_risk and base_priority in ("P3", "P4"):
        priority_id = "P2"
        modifier_applied = "MOD-DISC-02"

    # 4. Support tier & escalation path (L1 -> L2 -> L3)
    if rule.rule_id in ("RULE-007", "RULE-010") and base_priority == "P4":
        initial_tier = "L1"
        final_tier = "L1"
    else:
        initial_tier = "L1" if (rule.l1_group_id and rng.random() < rule.l1_intake_prob) else "L2"
        final_tier = "L2"

    # L3 escalation check
    l3_prob = 0.95 if is_incident else rule.l3_escalation_prob
    if rule.l3_group_id and (
        (rule.rule_id == "RULE-010" and base_priority == "P1")
        or (rule.rule_id != "RULE-010" and rng.random() < l3_prob)
    ):
        final_tier = "L3"

    # MOD-MDC-01 guarantees at least L2
    if modifier_applied == "MOD-MDC-01" and final_tier == "L1":
        final_tier = "L2"
    # MOD-DISC-02 guarantees at least L2
    if modifier_applied == "MOD-DISC-02" and final_tier == "L1":
        final_tier = "L2"

    # Determine escalation path & final group
    if initial_tier == "L1" and final_tier == "L1":
        escalation_path = "None"
        group_id = rule.l1_group_id or "GRP-L1-DESK"
    elif initial_tier == "L1" and final_tier == "L2":
        escalation_path = "L1->L2"
        group_id = rule.l2_group_id
    elif initial_tier == "L2" and final_tier == "L2":
        escalation_path = "None"
        group_id = rule.l2_group_id
    elif initial_tier == "L2" and final_tier == "L3":
        escalation_path = "L2->L3"
        group_id = rule.l3_group_id or "GRP-L3-INT"
    else:  # L1 -> L3 goes through L2
        escalation_path = "L1->L2->L3"
        group_id = rule.l3_group_id or "GRP-L3-INT"

    was_escalated = 1 if escalation_path != "None" else 0

    # 5. Reopens
    reopen_roll = rng.random()
    if reopen_roll < rule.reopen_prob * 0.18:
        reopen_count = 2
    elif reopen_roll < rule.reopen_prob:
        reopen_count = 1
    else:
        reopen_count = 0
    was_reopened = 1 if reopen_count > 0 else 0

    # 6. SLA target, pause time, resolution timestamp, and breach status
    sla_spec = PRIORITY_BY_ID[priority_id]
    sla_target = sla_spec.resolution_target_minutes

    # Net active work duration
    net_minutes = _sample_net_resolution_minutes(
        rng=rng,
        priority_id=priority_id,
        rule_id=rule.rule_id,
        final_tier=final_tier,
        was_reopened=bool(was_reopened),
        is_incident=is_incident,
    )

    # Pause minutes: P1 NEVER pauses (including all MOD-MDC-01 overrides)
    if sla_spec.can_pause == 1 and rng.random() < rule.pause_prob:
        pause_minutes = rng.randint(60, int(sla_target * 1.1))
    else:
        pause_minutes = 0

    gross_minutes = net_minutes + pause_minutes
    candidate_resolved_at = created_at + timedelta(minutes=gross_minutes)

    # Tickets whose resolution extends past SNAPSHOT_END remain open backlog WIP
    if candidate_resolved_at <= SNAPSHOT_END:
        resolved_at_str = candidate_resolved_at.strftime("%Y-%m-%d %H:%M:%S")
        resolved_date_key: object = int(candidate_resolved_at.strftime("%Y%m%d"))
        status = "Resolved"
        actual_gross = gross_minutes
        actual_pause = pause_minutes
        actual_net: object = net_minutes
        effective_elapsed = net_minutes
        sla_breached = 1 if effective_elapsed > sla_target else 0
        sla_met: object = 0 if sla_breached else 1
        sla_status = "Breached" if sla_breached else "Met"
    else:
        resolved_at_str = ""
        resolved_date_key = ""
        actual_gross = max(1, int((SNAPSHOT_END - created_at).total_seconds() // 60))
        if sla_spec.can_pause == 1 and pause_minutes > 0:
            actual_pause = min(pause_minutes, max(0, actual_gross - 15))
            status = "Paused External" if actual_pause > 0 and rng.random() < 0.45 else "In Progress"
        else:
            actual_pause = 0
            status = "Open" if actual_gross < 120 else "In Progress"
        actual_net = ""
        effective_elapsed = actual_gross - actual_pause
        sla_breached = 1 if effective_elapsed > sla_target else 0
        sla_met = 0 if sla_breached else ""
        sla_status = "Breached" if sla_breached else "In Progress"

    ticket_id = f"RMU-{created_at.year}-{seq:05d}"

    return {
        "ticket_id": ticket_id,
        "icp_number": _make_synthetic_icp(rng),
        "created_at": created_at.strftime("%Y-%m-%d %H:%M:%S"),
        "created_date_key": int(created_at.strftime("%Y%m%d")),
        "resolved_at": resolved_at_str,
        "resolved_date_key": resolved_date_key,
        "status": status,
        "rule_id": rule.rule_id,
        "base_priority": base_priority,
        "priority_id": priority_id,
        "modifier_applied": modifier_applied,
        "is_mdc": is_mdc,
        "is_disconnection_risk": is_disc_risk,
        "initial_tier": initial_tier,
        "final_tier": final_tier,
        "escalation_path": escalation_path,
        "was_escalated": was_escalated,
        "assignment_group_id": group_id,
        "sla_target_minutes": sla_target,
        "gross_duration_minutes": actual_gross,
        "pause_minutes": actual_pause,
        "net_resolution_minutes": actual_net,
        "effective_elapsed_minutes": effective_elapsed,
        "sla_status": sla_status,
        "sla_met": sla_met,
        "sla_breached": sla_breached,
        "reopen_count": reopen_count,
        "was_reopened": was_reopened,
        "counterparty_code": _pick_counterparty(rng, rule.counterparty_pool),
        "is_synthetic": 1,
    }


def build_fact_tickets(
    seed: int = DEFAULT_SEED,
    ticket_count: int = DEFAULT_TICKET_COUNT,
) -> List[Dict[str, object]]:
    rng = random.Random(seed)
    regular_count = max(1, ticket_count - INCIDENT_EXTRA_TICKETS)
    rule_weights = [(r.rule_id, r.weight) for r in RULES]

    # Sample timestamps for regular traffic
    regular_days = _sample_day_schedule(rng, START_DATE, END_DATE, regular_count)
    events: List[Tuple[datetime, RuleSpec, bool]] = []

    for d in regular_days:
        ts = _sample_created_timestamp(rng, d)
        # Slight winter boost to billing anomalies and payment issues
        if d.month in (6, 7, 8) and rng.random() < 0.14:
            rule_id = rng.choice(["RULE-004", "RULE-009"])
        else:
            rule_id = _weighted_choice(rng, rule_weights)
        events.append((ts, RULE_BY_ID[rule_id], False))

    # Add synthetic October SFTP gateway incident cluster
    sftp_rule = RULE_BY_ID["RULE-001"]
    for _ in range(INCIDENT_EXTRA_TICKETS):
        inc_day = rng.choice(INCIDENT_DATES)
        hour = rng.randint(7, 16)
        minute = rng.randint(0, 59)
        second = rng.randint(0, 59)
        events.append((datetime(inc_day.year, inc_day.month, inc_day.day, hour, minute, second), sftp_rule, True))

    # Sort chronologically so ticket IDs increase monotonically over time
    events.sort(key=lambda item: item[0])

    tickets: List[Dict[str, object]] = []
    for idx, (created_at, rule, is_incident) in enumerate(events, start=1):
        tickets.append(_build_ticket(rng, idx, created_at, rule, is_incident=is_incident))

    return tickets


def _write_csv(path: Path, rows: List[Dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError(f"Refusing to write empty dataset to {path}")
    fieldnames = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def generate_all(
    out_dir: Path,
    seed: int = DEFAULT_SEED,
    ticket_count: int = DEFAULT_TICKET_COUNT,
) -> Dict[str, int]:
    dim_date = build_dim_date()
    dim_priority = build_dim_priority()
    dim_rule = build_dim_rule()
    dim_group = build_dim_group()
    fact_tickets = build_fact_tickets(seed=seed, ticket_count=ticket_count)

    _write_csv(out_dir / "dim_date.csv", dim_date)
    _write_csv(out_dir / "dim_priority.csv", dim_priority)
    _write_csv(out_dir / "dim_rule.csv", dim_rule)
    _write_csv(out_dir / "dim_group.csv", dim_group)
    _write_csv(out_dir / "fact_tickets.csv", fact_tickets)

    return {
        "dim_date": len(dim_date),
        "dim_priority": len(dim_priority),
        "dim_rule": len(dim_rule),
        "dim_group": len(dim_group),
        "fact_tickets": len(fact_tickets),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate deterministic synthetic support datasets for Rimu Energy (fictional)."
    )
    parser.add_argument("--out", type=Path, default=Path("data"), help="Output directory for CSVs")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="PRNG seed")
    parser.add_argument("--tickets", type=int, default=DEFAULT_TICKET_COUNT, help="Total synthetic tickets")
    args = parser.parse_args()

    counts = generate_all(out_dir=args.out, seed=args.seed, ticket_count=args.tickets)
    print(f"Generated synthetic datasets in {args.out.resolve()} (seed={args.seed}):")
    for table, count in counts.items():
        print(f"  - {table}.csv: {count:,} rows")


if __name__ == "__main__":
    main()
