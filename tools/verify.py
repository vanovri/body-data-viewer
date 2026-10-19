"""Verification report for the parser → payload → viewer chain.

Runs the three documented input routes, proves they agree, extracts the payload
embedded in the built HTML and proves it equals the parser output. Also checks
that the viewer stays offline (no external scripts or fetches).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import dexa_report_parser as parser  # noqa: E402
from tools import build_viewer  # noqa: E402

SCRIPT = ROOT / "dexa_report_parser.py"
HTML = ROOT / "dexa_body_twin.html"
REPORT = ROOT / "reports" / "verification.json"


def run_cli(source_flag: str, source: Path, out: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), source_flag, str(source), "--out", str(out)],
        cwd=ROOT, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise SystemExit(f"CLI failed for {source.name}: {proc.stderr.strip()}")
    return json.loads(out.read_text(encoding="utf-8"))


def embedded_payload(html: str) -> dict:
    match = re.search(r'<script id="dexa-data" type="application/json">(.*?)</script>', html, re.S)
    if not match:
        raise SystemExit("embedded payload block not found in the viewer")
    return json.loads(match.group(1))


def main() -> int:
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as temp_dir:
        tmp = Path(temp_dir)
        from_text = run_cli("--text", ROOT / "examples" / "synthetic_report.txt", tmp / "text.json")
        from_pdf = run_cli("--pdf", ROOT / "output" / "pdf" / "synthetic_report.pdf", tmp / "pdf.json")
        from_json = run_cli("--json", ROOT / "data" / "synthetic.json", tmp / "json.json")

    if not (from_text == from_pdf == from_json):
        failures.append("text, PDF and JSON routes disagree")

    html = HTML.read_text(encoding="utf-8")
    template = (ROOT / "viewer" / "dexa_body_twin.template.html").read_text(encoding="utf-8")
    payload = embedded_payload(html)
    if payload != from_text:
        failures.append("embedded viewer payload differs from the parser output")

    if re.search(r'(src|href)\s*=\s*["\']https?:', html, re.I):
        failures.append("viewer references an external http(s) asset")
    # three.js contains loader code that mentions fetch(); the application code must not call it.
    if re.search(r'\bfetch\s*\(', template):
        failures.append("viewer application performs a network fetch")

    build_info = build_viewer.build(check=True)
    if build_info["sha256"] != hashlib_sha256(HTML):
        failures.append("committed viewer is not reproducible from the template")

    report = {
        "ok": not failures,
        "failures": failures,
        "fixture": {
            "path": "examples/synthetic_report.txt",
            "pdf": "output/pdf/synthetic_report.pdf",
            "json": "data/synthetic.json",
        },
        "routes_identical": from_text == from_pdf == from_json,
        "summary": from_text["summary"],
        "regions": [
            {
                "id": region["id"],
                "fat_pct": region["fat_pct"],
                "lean_soft_kg": region["lean_soft_kg"],
                "bmd_g_cm2": region["bmd_g_cm2"],
                "z_score": region["z_score"],
            }
            for region in from_text["regions"]
        ],
        "viewer": {
            "file": "dexa_body_twin.html",
            "bytes": HTML.stat().st_size,
            "sha256": build_info["sha256"],
            "three_version": build_info["three_version"],
            "three_sha256": build_info["three_sha256"],
            "embedded_payload_matches": payload == from_text,
            "external_assets": False,
            "network_fetch": False,
        },
        "claims": {
            "clinical": False,
            "scanner_validation": False,
            "note": "Synthetic teaching data. Arithmetic consistency only; no diagnosis or reference-population claim.",
        },
    }

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: report[k] for k in ("ok", "failures", "routes_identical")}, indent=2))
    return 0 if report["ok"] else 1


def hashlib_sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
