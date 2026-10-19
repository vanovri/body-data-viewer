"""Create a deterministic release ZIP and checksum manifest, then verify both."""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.0"
ZIP_PATH = ROOT / "dist" / f"body-data-viewer-v{VERSION}.zip"
SUMS_PATH = ROOT / "dist" / f"SHA256SUMS-v{VERSION}.txt"

FILES = [
    ".gitattributes",
    ".gitignore",
    "LICENSE",
    "README.md",
    "dexa_body_twin.html",
    "dexa_report_parser.py",
    "data/synthetic.json",
    "docs/browser-qa.json",
    "docs/preview-bmd.png",
    "docs/preview-lean.png",
    "docs/preview-region.png",
    "docs/preview.png",
    "examples/synthetic_report.txt",
    "output/pdf/synthetic_report.pdf",
    "package-lock.json",
    "package.json",
    "requirements-dev.txt",
    "requirements.txt",
    "tests/test_dexa_report_parser.py",
    "tools/build_viewer.py",
    "tools/browser_qa.mjs",
    "tools/create_example_pdf.py",
    "tools/package_release.py",
    "tools/verify.py",
    "vendor/three.min.js",
    "viewer/dexa_body_twin.template.html",
]

FIXED_TIME = (2026, 10, 19, 0, 0, 0)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build() -> dict:
    for relative in FILES:
        if not (ROOT / relative).is_file():
            raise SystemExit(f"missing release file: {relative}")

    ZIP_PATH.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for relative in sorted(FILES):
            info = zipfile.ZipInfo(relative, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, (ROOT / relative).read_bytes())

    checksums = {relative: sha256_bytes((ROOT / relative).read_bytes()) for relative in FILES}
    SUMS_PATH.write_text(
        "".join(f"{digest}  {name}\n" for name, digest in sorted(checksums.items())),
        encoding="utf-8", newline="\n",
    )

    # Verify the archive against the working tree, entry by entry.
    mismatches = []
    with zipfile.ZipFile(ZIP_PATH) as archive:
        names = archive.namelist()
        if sorted(names) != sorted(FILES):
            mismatches.append("archive entry list differs from the release manifest")
        if archive.testzip() is not None:
            mismatches.append("archive failed its CRC test")
        for name in names:
            if sha256_bytes(archive.read(name)) != checksums.get(name):
                mismatches.append(f"archive entry differs: {name}")

    return {
        "version": VERSION,
        "zip": str(ZIP_PATH.relative_to(ROOT)),
        "zip_bytes": ZIP_PATH.stat().st_size,
        "zip_sha256": sha256_bytes(ZIP_PATH.read_bytes()),
        "sums": str(SUMS_PATH.relative_to(ROOT)),
        "sums_sha256": sha256_bytes(SUMS_PATH.read_bytes()),
        "files": len(FILES),
        "verified": not mismatches,
        "mismatches": mismatches,
    }


if __name__ == "__main__":
    result = build()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["verified"] else 1)
