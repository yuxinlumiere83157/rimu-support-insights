"""Validation tests against the committed CSVs in data/."""

from __future__ import annotations

from pathlib import Path

from generator.generate_data import DEFAULT_SEED, DEFAULT_TICKET_COUNT, generate_all
from generator.validate_data import EXPECTED_SCHEMAS, validate_dataset

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"


def test_committed_data_passes_all_validation_checks() -> None:
    errors = validate_dataset(DATA_DIR)
    assert errors == [], f"Committed data/ failed validation: {errors}"


def test_committed_data_matches_default_seed_reproducibly(tmp_path: Path) -> None:
    generate_all(out_dir=tmp_path, seed=DEFAULT_SEED, ticket_count=DEFAULT_TICKET_COUNT)
    for filename in EXPECTED_SCHEMAS:
        committed = (DATA_DIR / filename).read_text(encoding="utf-8")
        regenerated = (tmp_path / filename).read_text(encoding="utf-8")
        assert committed == regenerated, (
            f"Committed data/{filename} is out of sync with generator default seed ({DEFAULT_SEED}). "
            "Run `python -m generator.generate_data` to refresh."
        )
