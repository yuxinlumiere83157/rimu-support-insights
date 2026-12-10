"""Data quality, referential integrity, SLA logic, and synthetic-guard validator.

Usage:
    python -m generator.validate_data --data-dir data
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path
from typing import Dict, List, Set

from generator.taxonomy import FORBIDDEN_REAL_ENTITIES

ICP_PATTERN = re.compile(r"^999\d{7}Z[1-4]\d{3}$")
COUNTERPARTY_PATTERN = re.compile(r"^(ZRMU|ZTR[1-4]|ZMP[1-3]|ZDN[1-4])$")

EXPECTED_SCHEMAS: Dict[str, List[str]] = {
    "dim_date.csv": [
        "date_key",
        "date",
        "year",
        "quarter",
        "month_number",
        "month_name",
        "month_short",
        "year_month",
        "year_month_sort",
        "week_of_year",
        "day_of_week_num",
        "day_of_week",
        "is_weekend",
        "nz_fy",
    ],
    "dim_priority.csv": [
        "priority_id",
        "priority_label",
        "priority_rank",
        "first_response_minutes",
        "resolution_target_minutes",
        "resolution_target_hours",
        "can_pause",
    ],
    "dim_rule.csv": [
        "rule_id",
        "rule_order",
        "rule_name",
        "category",
        "category_label",
        "default_priority",
        "default_tier",
        "primary_kb",
    ],
    "dim_group.csv": [
        "group_id",
        "group_name",
        "support_tier",
        "tier_rank",
        "domain_focus",
    ],
    "fact_tickets.csv": [
        "ticket_id",
        "icp_number",
        "created_at",
        "created_date_key",
        "resolved_at",
        "resolved_date_key",
        "status",
        "rule_id",
        "base_priority",
        "priority_id",
        "modifier_applied",
        "is_mdc",
        "is_disconnection_risk",
        "initial_tier",
        "final_tier",
        "escalation_path",
        "was_escalated",
        "assignment_group_id",
        "sla_target_minutes",
        "gross_duration_minutes",
        "pause_minutes",
        "net_resolution_minutes",
        "effective_elapsed_minutes",
        "sla_status",
        "sla_met",
        "sla_breached",
        "reopen_count",
        "was_reopened",
        "counterparty_code",
        "is_synthetic",
    ],
}


def _read_csv(path: Path) -> tuple[List[str], List[Dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def validate_dataset(data_dir: Path) -> List[str]:
    """Return a list of validation errors (empty list means all checks passed)."""
    errors: List[str] = []

    tables: Dict[str, List[Dict[str, str]]] = {}
    for filename, expected_cols in EXPECTED_SCHEMAS.items():
        path = data_dir / filename
        if not path.exists():
            errors.append(f"Missing required CSV: {path}")
            continue
        cols, rows = _read_csv(path)
        if cols != expected_cols:
            errors.append(f"{filename}: schema mismatch. Expected {expected_cols}, got {cols}")
        if not rows:
            errors.append(f"{filename}: file has 0 data rows")
        tables[filename] = rows

        # Guard against accidental real NZ market entity names
        raw_lower = path.read_text(encoding="utf-8").lower()
        for forbidden in FORBIDDEN_REAL_ENTITIES:
            if forbidden in raw_lower:
                errors.append(f"{filename}: forbidden real market entity string detected: '{forbidden}'")

    if errors:
        return errors

    date_keys: Set[str] = {r["date_key"] for r in tables["dim_date.csv"]}
    priority_targets: Dict[str, int] = {
        r["priority_id"]: int(r["resolution_target_minutes"]) for r in tables["dim_priority.csv"]
    }
    priority_can_pause: Dict[str, int] = {
        r["priority_id"]: int(r["can_pause"]) for r in tables["dim_priority.csv"]
    }
    rule_ids: Set[str] = {r["rule_id"] for r in tables["dim_rule.csv"]}
    group_tiers: Dict[str, str] = {r["group_id"]: r["support_tier"] for r in tables["dim_group.csv"]}

    tickets = tables["fact_tickets.csv"]
    if not (2000 <= len(tickets) <= 3000):
        errors.append(f"fact_tickets.csv row count {len(tickets)} outside expected 2,000-3,000 range")

    seen_ids: Set[str] = set()
    for i, row in enumerate(tickets, start=1):
        tid = row["ticket_id"]
        if tid in seen_ids:
            errors.append(f"Row {i}: duplicate ticket_id {tid}")
        seen_ids.add(tid)

        if not ICP_PATTERN.match(row["icp_number"]):
            errors.append(f"{tid}: non-synthetic ICP format '{row['icp_number']}'")

        if not COUNTERPARTY_PATTERN.match(row["counterparty_code"]):
            errors.append(f"{tid}: invalid synthetic counterparty '{row['counterparty_code']}'")

        if row["is_synthetic"] != "1":
            errors.append(f"{tid}: is_synthetic must be 1")

        # Referential integrity
        if row["created_date_key"] not in date_keys:
            errors.append(f"{tid}: created_date_key {row['created_date_key']} missing from dim_date")
        if row["resolved_date_key"] and row["resolved_date_key"] not in date_keys:
            errors.append(f"{tid}: resolved_date_key {row['resolved_date_key']} missing from dim_date")
        if row["priority_id"] not in priority_targets:
            errors.append(f"{tid}: invalid priority_id {row['priority_id']}")
        if row["rule_id"] not in rule_ids:
            errors.append(f"{tid}: invalid rule_id {row['rule_id']}")
        if row["assignment_group_id"] not in group_tiers:
            errors.append(f"{tid}: invalid assignment_group_id {row['assignment_group_id']}")
        elif group_tiers[row["assignment_group_id"]] != row["final_tier"]:
            errors.append(
                f"{tid}: assignment_group_id {row['assignment_group_id']} tier mismatch with final_tier {row['final_tier']}"
            )

        # SLA & modifier invariants
        prio = row["priority_id"]
        target = int(row["sla_target_minutes"])
        gross = int(row["gross_duration_minutes"])
        pause = int(row["pause_minutes"])
        eff = int(row["effective_elapsed_minutes"])
        breached = int(row["sla_breached"])

        if target != priority_targets[prio]:
            errors.append(f"{tid}: sla_target_minutes {target} != DimPriority target {priority_targets[prio]}")
        if priority_can_pause[prio] == 0 and pause != 0:
            errors.append(f"{tid}: non-pausable priority {prio} has pause_minutes={pause}")
        if pause < 0 or gross <= 0 or eff < 0:
            errors.append(f"{tid}: invalid duration values gross={gross}, pause={pause}, eff={eff}")
        if eff != gross - pause:
            errors.append(f"{tid}: effective_elapsed_minutes ({eff}) != gross ({gross}) - pause ({pause})")
        if breached != (1 if eff > target else 0):
            errors.append(f"{tid}: sla_breached ({breached}) inconsistent with eff={eff} vs target={target}")

        # Safety modifier invariants
        if row["modifier_applied"] == "MOD-MDC-01":
            if row["is_mdc"] != "1" or prio != "P1" or pause != 0 or row["final_tier"] == "L1":
                errors.append(f"{tid}: MOD-MDC-01 invariant violated")
        if row["modifier_applied"] == "MOD-DISC-02":
            if row["is_disconnection_risk"] != "1" or prio != "P2" or row["base_priority"] not in ("P3", "P4"):
                errors.append(f"{tid}: MOD-DISC-02 invariant violated")

        # Resolved vs Open consistency
        if row["status"] == "Resolved":
            if not row["resolved_at"] or not row["resolved_date_key"] or not row["net_resolution_minutes"]:
                errors.append(f"{tid}: Resolved ticket missing resolved timestamp/net_resolution_minutes")
            elif int(row["net_resolution_minutes"]) != eff:
                errors.append(f"{tid}: net_resolution_minutes != effective_elapsed_minutes")
            expected_met = "0" if breached else "1"
            expected_status = "Breached" if breached else "Met"
            if row["sla_met"] != expected_met or row["sla_status"] != expected_status:
                errors.append(f"{tid}: Resolved ticket SLA status/met mismatch")
        else:
            if row["resolved_at"] or row["resolved_date_key"] or row["net_resolution_minutes"]:
                errors.append(f"{tid}: Open ticket should not have resolved timestamp/net_resolution_minutes")

        # Escalation & reopen flags
        if (row["was_escalated"] == "1") != (row["escalation_path"] != "None"):
            errors.append(f"{tid}: was_escalated inconsistent with escalation_path '{row['escalation_path']}'")
        if (row["was_reopened"] == "1") != (int(row["reopen_count"]) > 0):
            errors.append(f"{tid}: was_reopened inconsistent with reopen_count {row['reopen_count']}")

    return errors


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate generated synthetic support CSVs.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Directory containing CSVs")
    args = parser.parse_args()

    errors = validate_dataset(args.data_dir)
    if errors:
        print(f"Data validation FAILED with {len(errors)} error(s):", file=sys.stderr)
        for err in errors[:25]:
            print(f"  - {err}", file=sys.stderr)
        sys.exit(1)
    print(f"Data validation PASSED for {args.data_dir.resolve()}.")


if __name__ == "__main__":
    main()
