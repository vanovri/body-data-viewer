"""Build the standalone viewer from the template, the pinned three.js build and verified data.

The generated `dexa_body_twin.html` embeds three.js and the parser output so it can be
opened from the filesystem with no server, CDN or network access. This script also
asserts that the embedded payload is exactly what the parser produces from the fixture.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import dexa_report_parser as parser  # noqa: E402

TEMPLATE = ROOT / "viewer" / "dexa_body_twin.template.html"
THREE = ROOT / "vendor" / "three.min.js"
DATA = ROOT / "data" / "synthetic.json"
OUTPUT = ROOT / "dexa_body_twin.html"
PAYLOAD_TOKEN = "__DEXA_PAYLOAD__"
THREE_TOKEN = "<!-- INLINE_THREE -->"
THREE_VERSION = "0.128.0"
THREE_SHA256 = "9274bbcec8d96168626c732b5d31c775aa8cfb7eaa0599bec0c175908a2c1ce2"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def render() -> tuple[str, dict]:
    template = TEMPLATE.read_text(encoding="utf-8")
    three_source = THREE.read_text(encoding="utf-8")
    if sha256(THREE) != THREE_SHA256:
        raise SystemExit("vendor/three.min.js does not match the pinned SHA-256")
    if "</script" in three_source.lower():
        raise SystemExit("three.js source contains a script terminator")

    payload = parser.validate_payload(json.loads(DATA.read_text(encoding="utf-8")))
    embedded = json.dumps(payload, ensure_ascii=True, allow_nan=False, sort_keys=False).replace("</", "<\\/")

    if template.count(PAYLOAD_TOKEN) != 1:
        raise SystemExit(f"template must contain exactly one {PAYLOAD_TOKEN} token")
    if template.count(THREE_TOKEN) != 1:
        raise SystemExit(f"template must contain exactly one {THREE_TOKEN} token")

    html = template.replace(PAYLOAD_TOKEN, embedded)
    html = html.replace(THREE_TOKEN, "<script>\n" + three_source + "\n</script>")
    payload_info = {
        "three_version": THREE_VERSION,
        "three_sha256": THREE_SHA256,
        "payload_regions": len(payload["regions"]),
        "payload_total_mass_kg": payload["summary"]["total_mass_kg"],
        "payload_provenance": payload["provenance"]["kind"],
        "mass_gate_percent": payload["summary"]["mass_discrepancy_percent"],
    }
    return html, payload_info


def build(check: bool = False) -> dict:
    html, payload_info = render()
    encoded = html.encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()

    if check:
        if not OUTPUT.exists():
            raise SystemExit(f"{OUTPUT.name} is missing; run python tools/build_viewer.py")
        if OUTPUT.read_bytes() != encoded:
            raise SystemExit(f"{OUTPUT.name} is stale; rebuild it from the template and fixtures")
    else:
        OUTPUT.write_bytes(encoded)

    info = {
        "output": OUTPUT.name,
        "bytes": len(encoded),
        "sha256": digest,
        "checked": check,
        **payload_info,
    }
    return info


if __name__ == "__main__":
    import argparse

    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument("--check", action="store_true", help="fail if the committed viewer is stale")
    arguments = argument_parser.parse_args()
    print(json.dumps(build(check=arguments.check), indent=2))
