"""Referee tests for the BODY_DATA_V1 teaching parser.

These tests check data consistency and parser strictness only. They make no
claim about clinical accuracy, body-composition reference values or diagnoses.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import dexa_report_parser as parser  # noqa: E402

TEXT_FIXTURE = ROOT / "examples" / "synthetic_report.txt"
PDF_FIXTURE = ROOT / "output" / "pdf" / "synthetic_report.pdf"
JSON_FIXTURE = ROOT / "data" / "synthetic.json"
SCRIPT = ROOT / "dexa_report_parser.py"


def base_text() -> str:
    return TEXT_FIXTURE.read_text(encoding="utf-8")


def replace_once(text: str, old: str, new: str) -> str:
    assert old in text, old
    return text.replace(old, new, 1)


def region_block(text: str) -> list[str]:
    section = text.split("REGIONS_BEGIN", 1)[1].split("REGIONS_END", 1)[0]
    return [line for line in section.splitlines() if line.strip()]


# --------------------------------------------------------------------------
# Happy paths
# --------------------------------------------------------------------------
def test_text_fixture_parses_all_seven_regions():
    result = parser.parse_text(base_text())
    assert [region["id"] for region in result["regions"]] == list(parser.REGIONS)
    assert len(result["regions"]) == 7


def test_region_masses_reconcile_with_reported_total():
    result = parser.parse_text(base_text())
    summary = result["summary"]
    assert summary["total_mass_kg"] == pytest.approx(80.0, abs=1e-9)
    assert summary["reported_total_mass_kg"] == pytest.approx(80.0, abs=1e-9)
    assert summary["mass_discrepancy_percent"] == pytest.approx(0.0, abs=1e-9)


def test_tissue_components_are_kept_separate():
    summary = parser.parse_text(base_text())["summary"]
    assert summary["fat_kg"] == pytest.approx(17.45, abs=1e-9)
    assert summary["lean_soft_kg"] == pytest.approx(59.65, abs=1e-9)
    assert summary["bmc_kg"] == pytest.approx(2.9, abs=1e-9)
    assert summary["fat_kg"] + summary["lean_soft_kg"] + summary["bmc_kg"] == pytest.approx(
        summary["total_mass_kg"], abs=1e-9
    )


def test_grams_are_converted_to_kilograms():
    result = parser.parse_text(base_text())
    trunk = next(r for r in result["regions"] if r["id"] == "trunk")
    assert trunk["fat_kg"] == pytest.approx(7.5)
    assert trunk["lean_soft_kg"] == pytest.approx(23.7)
    assert trunk["bmc_kg"] == pytest.approx(0.8)
    assert trunk["total_kg"] == pytest.approx(32.0)


def test_fat_fraction_uses_declared_basis_not_bmc():
    result = parser.parse_text(base_text())
    trunk = next(r for r in result["regions"] if r["id"] == "trunk")
    # 7.5 / (7.5 + 23.7) = 24.03 %, BMC excluded from a soft-tissue basis.
    assert trunk["fat_pct"] == pytest.approx(24.0)
    assert result["fat_percent_basis"] == "soft_tissue"


def test_missing_values_stay_missing():
    regions = {r["id"]: r for r in parser.parse_text(base_text())["regions"]}
    assert regions["right_leg"]["fat_pct"] is None
    assert regions["right_leg"]["bmd_g_cm2"] is None
    assert regions["right_leg"]["z_score"] is None
    assert regions["head"]["z_score"] is None
    assert regions["left_arm"]["z_score"] == pytest.approx(0.2)


def test_limb_symmetry_is_reported_per_limb_pair():
    summary = parser.parse_text(base_text())["summary"]
    assert summary["arms"]["left_lean_kg"] == pytest.approx(3.5)
    assert summary["arms"]["right_lean_kg"] == pytest.approx(3.55)
    assert summary["arms"]["difference_percent_of_larger"] == pytest.approx(
        0.05 / 3.55 * 100
    )
    assert summary["legs"]["difference_percent_of_larger"] == pytest.approx(
        0.1 / 9.1 * 100
    )


def test_bmd_and_bmc_are_not_interchanged():
    result = parser.parse_text(base_text())
    trunk = next(r for r in result["regions"] if r["id"] == "trunk")
    assert trunk["bmc_kg"] == pytest.approx(0.8)  # mass, kg
    assert trunk["bmd_g_cm2"] == pytest.approx(1.05)  # areal density, g/cm2
    assert result["units"] == {"mass": "kg", "bmd": "g/cm2"}


def test_pdf_route_matches_text_route():
    assert parser.read_pdf(PDF_FIXTURE).strip()
    from_pdf = parser.parse_text(parser.read_pdf(PDF_FIXTURE))
    from_text = parser.parse_text(base_text())
    assert from_pdf == from_text


def test_json_route_matches_text_route():
    payload = json.loads(JSON_FIXTURE.read_text(encoding="utf-8"))
    assert parser.validate_payload(payload) == parser.parse_text(base_text())


def test_totals_are_sum_of_rows_not_a_second_source():
    result = parser.parse_text(base_text())
    rows = result["regions"]
    for key in ("fat_kg", "lean_soft_kg", "bmc_kg"):
        assert sum(r[key] for r in rows) == pytest.approx(result["summary"][key], abs=1e-9)


def test_provenance_and_validation_are_explicit():
    result = parser.parse_text(base_text())
    assert result["provenance"] == {"kind": "synthetic"}
    assert result["validation"]["status"] == "pass"
    assert "no clinical interpretation" in result["validation"]["meaning"].lower()


# --------------------------------------------------------------------------
# Mass conservation gate
# --------------------------------------------------------------------------
def test_total_mass_mismatch_beyond_half_percent_is_rejected():
    text = replace_once(base_text(), "TOTAL_REPORTED_MASS: 80.000", "TOTAL_REPORTED_MASS: 79.000")
    with pytest.raises(ValueError, match="Mass reconciliation failed"):
        parser.parse_text(text)


def test_total_mass_mismatch_exactly_at_tolerance_is_accepted():
    # 80.0 kg computed vs 79.6 kg reported = 0.5025 % -> reject; 79.61 -> ~0.49 %.
    text = replace_once(base_text(), "TOTAL_REPORTED_MASS: 80.000", "TOTAL_REPORTED_MASS: 79.610")
    result = parser.parse_text(text)
    assert result["summary"]["mass_discrepancy_percent"] <= 0.5


def test_total_mass_far_off_is_rejected():
    text = replace_once(base_text(), "TOTAL_REPORTED_MASS: 80.000", "TOTAL_REPORTED_MASS: 70.000")
    with pytest.raises(ValueError, match="Mass reconciliation failed"):
        parser.parse_text(text)


# --------------------------------------------------------------------------
# Fat-percentage basis consistency
# --------------------------------------------------------------------------
def test_fat_percent_conflicting_with_soft_tissue_basis_is_rejected():
    text = replace_once(base_text(), "Left Arm     18.6", "Left Arm     28.6")
    with pytest.raises(ValueError, match="fat percent conflicts"):
        parser.parse_text(text)


def valid_payload() -> dict:
    return json.loads(JSON_FIXTURE.read_text(encoding="utf-8"))


def test_region_total_basis_is_supported():
    payload = valid_payload()
    payload["fat_percent_basis"] = "region_total"
    for row in payload["regions"]:
        total = row["fat_kg"] + row["lean_soft_kg"] + row["bmc_kg"]
        row["fat_pct"] = round(row["fat_kg"] / total * 100, 4)
    result = parser.validate_payload(payload)
    assert result["fat_percent_basis"] == "region_total"
    assert result["regions"][0]["fat_pct"] == pytest.approx(20.0)


def test_region_total_basis_rejects_soft_tissue_percentage():
    payload = valid_payload()
    payload["fat_percent_basis"] = "region_total"  # percentages still soft-tissue based
    with pytest.raises(ValueError, match="fat percent conflicts"):
        parser.validate_payload(payload)


# --------------------------------------------------------------------------
# Structural strictness
# --------------------------------------------------------------------------
def test_missing_region_row_is_rejected():
    lines = [line for line in base_text().splitlines() if not line.startswith("Pelvis")]
    with pytest.raises(ValueError, match="seven region rows"):
        parser.parse_text("\n".join(lines))


def test_duplicate_region_row_is_rejected():
    text = base_text()
    block = region_block(text)
    duplicated = text.replace(block[0], block[0] + "\n" + block[0], 1)
    with pytest.raises(ValueError, match="seven region rows"):
        parser.parse_text(duplicated)


def test_unknown_region_label_is_rejected():
    text = replace_once(base_text(), "Pelvis       26.0", "Waist        26.0")
    with pytest.raises(ValueError, match="Unknown region row"):
        parser.parse_text(text)


def test_unsupported_schema_label_is_rejected():
    text = replace_once(base_text(), "REPORT_SCHEMA: BODY_DATA_V1", "REPORT_SCHEMA: VENDOR_V9")
    with pytest.raises(ValueError, match="Unsupported report template"):
        parser.parse_text(text)


def test_overlapping_partition_is_rejected():
    text = replace_once(base_text(), "REGION_PARTITION: DISJOINT_7", "REGION_PARTITION: VENDOR_TRUNK_INCLUDES_PELVIS")
    with pytest.raises(ValueError, match="Overlapping or unknown region partition"):
        parser.parse_text(text)


def test_unknown_mass_unit_is_rejected():
    text = replace_once(base_text(), "MASS_UNIT: g", "MASS_UNIT: lb")
    with pytest.raises(ValueError, match="Unsupported report units"):
        parser.parse_text(text)


def test_duplicate_metadata_key_is_rejected():
    text = base_text().replace("PROVENANCE: SYNTHETIC", "PROVENANCE: SYNTHETIC\nPROVENANCE: LOCAL_IMPORT", 1)
    with pytest.raises(ValueError, match="Missing or duplicate metadata: PROVENANCE"):
        parser.parse_text(text)


def test_unlabelled_provenance_is_rejected():
    text = replace_once(base_text(), "PROVENANCE: SYNTHETIC", "PROVENANCE: REAL_PATIENT")
    with pytest.raises(ValueError, match="Unsupported provenance label"):
        parser.parse_text(text)


def test_negative_mass_is_rejected():
    text = replace_once(base_text(), "Left Arm     18.6     800", "Left Arm     18.6    -800")
    with pytest.raises(ValueError, match="outside supported numeric range"):
        parser.parse_text(text)


def test_region_row_needs_exactly_seven_fields():
    text = replace_once(base_text(), "Left Arm     18.6     800    3500   200   0.90   +0.2", "Left Arm     18.6     800    3500   200   0.90")
    with pytest.raises(ValueError, match="six numeric/NA fields"):
        parser.parse_text(text)


def test_region_total_above_bounds_is_rejected():
    payload = json.loads(JSON_FIXTURE.read_text(encoding="utf-8"))
    payload["regions"][0].update({"fat_kg": 200.0, "lean_soft_kg": 200.0, "bmc_kg": 1.0})
    with pytest.raises(ValueError, match="positive and bounded"):
        parser.validate_payload(payload)


def test_oversized_text_is_rejected():
    with pytest.raises(ValueError, match="Text exceeds supported size"):
        parser.parse_text("x" * 2_000_001)


def test_boolean_numbers_are_rejected():
    payload = json.loads(JSON_FIXTURE.read_text(encoding="utf-8"))
    payload["regions"][0]["fat_kg"] = True
    with pytest.raises(ValueError, match="JSON number required"):
        parser.validate_payload(payload)


def test_unknown_json_field_is_rejected():
    payload = json.loads(JSON_FIXTURE.read_text(encoding="utf-8"))
    payload["diagnosis"] = "none"
    with pytest.raises(ValueError, match="Unknown top-level field"):
        parser.validate_payload(payload)


def test_region_count_must_be_seven_in_json():
    payload = json.loads(JSON_FIXTURE.read_text(encoding="utf-8"))
    payload["regions"] = payload["regions"][:6]
    with pytest.raises(ValueError, match="seven region rows"):
        parser.validate_payload(payload)


# --------------------------------------------------------------------------
# CLI behaviour
# --------------------------------------------------------------------------
def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )


def test_cli_writes_json_and_prints_summary(tmp_path):
    out = tmp_path / "out.json"
    proc = run_cli("--text", str(TEXT_FIXTURE), "--out", str(out))
    assert proc.returncode == 0, proc.stderr
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["summary"]["total_mass_kg"] == pytest.approx(80.0)
    assert "total_mass_kg" in proc.stdout


def test_cli_refuses_to_overwrite_its_source(tmp_path):
    source = tmp_path / "report.txt"
    source.write_text(base_text(), encoding="utf-8")
    proc = run_cli("--text", str(source), "--out", str(source))
    assert proc.returncode != 0
    assert proc.returncode == 2
    assert source.read_text(encoding="utf-8") == base_text()


def test_cli_reports_invalid_input_without_traceback():
    proc = run_cli("--text", str(ROOT / "README.md"), "--out", str(ROOT / "output" / "nope.json"))
    assert proc.returncode == 1
    assert "Traceback" not in proc.stderr
    assert "error:" in proc.stderr.lower()

def test_read_pdf_rejects_non_pdf_and_corrupted_pdf(tmp_path, monkeypatch):
    from pypdf.errors import PdfReadError

    fake = tmp_path / "not_a_pdf.pdf"
    fake.write_bytes(b"not-a-pdf")
    with pytest.raises(ValueError, match="Expected a PDF file"):
        parser.read_pdf(fake)

    valid_header = tmp_path / "corrupt.pdf"
    valid_header.write_bytes(b"%PDF-1.7\n%%EOF")
    for exc in (PdfReadError("malformed xref"), RecursionError("nested objects"), TypeError("invalid object")):
        monkeypatch.setattr("pypdf.PdfReader", lambda _p, e=exc: (_ for _ in ()).throw(e))
        with pytest.raises(ValueError, match="Invalid or corrupted PDF"):
            parser.read_pdf(valid_header)
        proc = run_cli("--pdf", str(fake), "--out", str(tmp_path / "out.json"))
        assert proc.returncode == 1
        assert "Traceback" not in proc.stderr


def test_read_pdf_reports_any_pypdf_error_and_keeps_its_cause(monkeypatch):
    def fail(_path):
        raise KeyError("900")  # pypdf raised this for a damaged PDF with a form field

    monkeypatch.setattr("pypdf.PdfReader", fail)
    with pytest.raises(ValueError, match="Invalid or corrupted PDF") as caught:
        parser.read_pdf(PDF_FIXTURE)
    assert isinstance(caught.value.__cause__, KeyError)


@pytest.mark.parametrize(("old", "new"), [
    (b"/FlateDecode", b"/QlateDecode"),  # pypdf raises NotImplementedError
    (b"/F1 2 0 R", b"/F1 99 0 R"),  # pypdf raises AttributeError
])
def test_cli_rejects_damaged_pdf_without_traceback(tmp_path, old, new):
    original = PDF_FIXTURE.read_bytes()
    assert old in original
    damaged = tmp_path / "damaged.pdf"
    damaged.write_bytes(original.replace(old, new))
    proc = run_cli("--pdf", str(damaged), "--out", str(tmp_path / "out.json"))
    assert proc.returncode == 1
    assert "error: Invalid or corrupted PDF" in proc.stderr
    assert "Traceback" not in proc.stderr


@pytest.mark.parametrize("problem", ["encrypted", "four pages"])
def test_read_pdf_names_the_unsupported_feature(tmp_path, problem):
    from pypdf import PdfWriter

    writer = PdfWriter(clone_from=PDF_FIXTURE)
    if problem == "encrypted":
        writer.encrypt("secret", algorithm="RC4-128")
    else:
        for _ in range(4 - len(writer.pages)):
            writer.add_page(writer.pages[0])
    unsupported = tmp_path / "unsupported.pdf"
    writer.write(unsupported)
    with pytest.raises(ValueError, match="Only unencrypted 1-3-page"):
        parser.read_pdf(unsupported)
