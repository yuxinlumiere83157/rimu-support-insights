"""Unit tests for the seeded synthetic ticket generator."""

from __future__ import annotations

import csv
from pathlib import Path

from generator.generate_data import (
    DEFAULT_SEED,
    DEFAULT_TICKET_COUNT,
    build_fact_tickets,
    generate_all,
)
from generator.validate_data import EXPECTED_SCHEMAS, validate_dataset


def test_generator_is_deterministic_byte_for_byte(tmp_path: Path) -> None:
    run_a = tmp_path / "run_a"
    run_b = tmp_path / "run_b"

    generate_all(out_dir=run_a, seed=DEFAULT_SEED, ticket_count=DEFAULT_TICKET_COUNT)
    generate_all(out_dir=run_b, seed=DEFAULT_SEED, ticket_count=DEFAULT_TICKET_COUNT)

    for filename in EXPECTED_SCHEMAS:
        bytes_a = (run_a / filename).read_bytes()
        bytes_b = (run_b / filename).read_bytes()
        assert bytes_a == bytes_b, f"{filename} differed across identical seeded runs"


def test_different_seed_changes_output(tmp_path: Path) -> None:
    run_a = tmp_path / "seed_a"
    run_b = tmp_path / "seed_b"

    generate_all(out_dir=run_a, seed=101, ticket_count=2100)
    generate_all(out_dir=run_b, seed=202, ticket_count=2100)

    assert (run_a / "fact_tickets.csv").read_bytes() != (run_b / "fact_tickets.csv").read_bytes()


def test_generated_output_passes_validator(tmp_path: Path) -> None:
    generate_all(out_dir=tmp_path, seed=DEFAULT_SEED, ticket_count=DEFAULT_TICKET_COUNT)
    errors = validate_dataset(tmp_path)
    assert errors == [], f"Unexpected validation errors: {errors}"


def test_sla_pause_and_mdc_rules_hold() -> None:
    tickets = build_fact_tickets(seed=DEFAULT_SEED, ticket_count=DEFAULT_TICKET_COUNT)

    p1_tickets = [t for t in tickets if t["priority_id"] == "P1"]
    mdc_overrides = [t for t in tickets if t["modifier_applied"] == "MOD-MDC-01"]
    disc_overrides = [t for t in tickets if t["modifier_applied"] == "MOD-DISC-02"]

    assert len(p1_tickets) > 50
    assert len(mdc_overrides) > 20
    assert len(disc_overrides) > 20

    # P1 tickets never pause
    assert all(t["pause_minutes"] == 0 for t in p1_tickets)

    # MOD-MDC-01 always elevates to P1, disables pause, and routes at least L2
    for t in mdc_overrides:
        assert t["is_mdc"] == 1
        assert t["priority_id"] == "P1"
        assert t["pause_minutes"] == 0
        assert t["final_tier"] in ("L2", "L3")

    # MOD-DISC-02 always upgrades P3/P4 to P2 and routes at least L2
    for t in disc_overrides:
        assert t["is_disconnection_risk"] == 1
        assert t["base_priority"] in ("P3", "P4")
        assert t["priority_id"] == "P2"
        assert t["final_tier"] in ("L2", "L3")


def test_value_ranges_and_distribution_sanity(tmp_path: Path) -> None:
    generate_all(out_dir=tmp_path, seed=DEFAULT_SEED, ticket_count=DEFAULT_TICKET_COUNT)
    with (tmp_path / "fact_tickets.csv").open("r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == DEFAULT_TICKET_COUNT

    # Every rule from SwitchDesk NZ is represented
    rules_seen = {r["rule_id"] for r in rows}
    assert "RULE-001" in rules_seen
    assert "RULE-010" in rules_seen
    assert "RULE-999" in rules_seen
    assert len(rules_seen) == 11

    # Reasonable operational rates (not degenerate 0% or 100%)
    resolved = [r for r in rows if r["status"] == "Resolved"]
    sla_attainment = sum(1 for r in resolved if r["sla_met"] == "1") / len(resolved)
    escalation_rate = sum(1 for r in rows if r["was_escalated"] == "1") / len(rows)
    reopen_rate = sum(1 for r in rows if r["was_reopened"] == "1") / len(rows)

    assert 0.65 <= sla_attainment <= 0.95
    assert 0.25 <= escalation_rate <= 0.75
    assert 0.02 <= reopen_rate <= 0.20
