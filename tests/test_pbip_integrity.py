"""Structural and field-binding integrity checks for the PBIP / TMDL / PBIR project."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, Set

REPO_ROOT = Path(__file__).resolve().parent.parent
PBI_DIR = REPO_ROOT / "pbi"
MODEL_DEF_DIR = PBI_DIR / "RimuSupportInsights.SemanticModel" / "definition"
REPORT_DEF_DIR = PBI_DIR / "RimuSupportInsights.Report" / "definition"


def _parse_tmdl_symbols() -> tuple[Dict[str, Set[str]], Dict[str, Set[str]]]:
    """Return (columns_by_table, measures_by_table) parsed from TMDL table definitions."""
    columns: Dict[str, Set[str]] = {}
    measures: Dict[str, Set[str]] = {}

    for tmdl_path in (MODEL_DEF_DIR / "tables").glob("*.tmdl"):
        text = tmdl_path.read_text(encoding="utf-8")
        table_match = re.search(r"^table\s+'?([^'\r\n]+)'?", text, re.MULTILINE)
        assert table_match, f"Could not parse table name in {tmdl_path.name}"
        table_name = table_match.group(1).strip()

        cols = set(re.findall(r"^\tcolumn\s+'?([^'\r\n]+)'?", text, re.MULTILINE))
        meas = set(re.findall(r"^\tmeasure\s+'([^']+)'\s*=", text, re.MULTILINE))
        meas |= set(re.findall(r"^\tmeasure\s+([^\s'=\r\n]+)\s*=", text, re.MULTILINE))

        columns[table_name] = cols
        measures[table_name] = meas

    return columns, measures


def test_all_pbip_json_files_parse_cleanly() -> None:
    json_files = list(PBI_DIR.rglob("*.json")) + list(PBI_DIR.rglob("*.pbip")) + list(
        PBI_DIR.rglob("*.pbism")
    ) + list(PBI_DIR.rglob("*.pbir")) + list(PBI_DIR.rglob(".platform"))

    assert len(json_files) >= 50
    for path in json_files:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), f"{path} did not parse as a JSON object"


def test_tmdl_tables_and_csv_sources_exist() -> None:
    model_tmdl = (MODEL_DEF_DIR / "model.tmdl").read_text(encoding="utf-8")
    ref_tables = re.findall(r"^ref table\s+'?([^'\r\n]+)'?", model_tmdl, re.MULTILINE)
    assert set(ref_tables) == {
        "DimDate",
        "DimPriority",
        "DimRule",
        "DimGroup",
        "FactTickets",
        "_Measures",
    }

    for table in ref_tables:
        tmdl_file = MODEL_DEF_DIR / "tables" / f"{table}.tmdl"
        assert tmdl_file.exists(), f"Missing TMDL file for table {table}"
        content = tmdl_file.read_text(encoding="utf-8")
        for csv_name in re.findall(r'\\([a-z_]+\.csv)"', content):
            assert (REPO_ROOT / "data" / csv_name).exists(), f"Referenced CSV {csv_name} missing in data/"


def test_pbir_pages_and_visual_bindings_match_tmdl_model() -> None:
    columns_by_table, measures_by_table = _parse_tmdl_symbols()

    pages_meta = json.loads((REPORT_DEF_DIR / "pages" / "pages.json").read_text(encoding="utf-8"))
    page_order = pages_meta["pageOrder"]
    assert len(page_order) == 4

    for page_id in page_order:
        page_dir = REPORT_DEF_DIR / "pages" / page_id
        assert (page_dir / "page.json").exists(), f"Missing page.json for {page_id}"
        visual_files = list((page_dir / "visuals").glob("*/visual.json"))
        assert len(visual_files) >= 8, f"Expected visuals on page {page_id}"

        for vf in visual_files:
            vdata = json.loads(vf.read_text(encoding="utf-8"))
            query_state = vdata.get("visual", {}).get("query", {}).get("queryState", {})
            for role_obj in query_state.values():
                for proj in role_obj.get("projections", []):
                    field = proj.get("field", {})
                    if "Column" in field:
                        entity = field["Column"]["Expression"]["SourceRef"]["Entity"]
                        prop = field["Column"]["Property"]
                        assert entity in columns_by_table, f"{vf}: unknown entity '{entity}'"
                        assert prop in columns_by_table[entity], f"{vf}: unknown column '{entity}.{prop}'"
                    if "Measure" in field:
                        entity = field["Measure"]["Expression"]["SourceRef"]["Entity"]
                        prop = field["Measure"]["Property"]
                        assert entity in measures_by_table, f"{vf}: unknown measure entity '{entity}'"
                        assert prop in measures_by_table[entity], f"{vf}: unknown measure '{entity}.{prop}'"
