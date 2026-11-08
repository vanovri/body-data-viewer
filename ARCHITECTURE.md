# Architecture: body-data-viewer

Crosscheck: 2026-11-08 WIB. The repository-local offline checks completed with exit code 0 in an interpreter/environment containing the declared dependencies. Hardware, live providers, deployment and unexecuted CI platforms are separate evidence boundaries.

Reviewed on 7 November 2026 against the local working tree. Source files, manifests, entry points, and existing tests inform this document. Graphify provides an AST navigation aid. Runtime behavior described below comes from source inspection and local tests, not deployment evidence.

## Purpose and system context

Body Data Viewer converts an explicit educational BODY_DATA_V1 text/PDF/JSON template into a validated canonical seven-region payload. A build step embeds that payload and a hash-pinned Three.js copy into a standalone offline HTML viewer.

```mermaid
graph TD
    Inputs[Explicit text PDF or JSON template] --> Parser[dexa_report_parser.py]
    Parser --> Gates[Units region partition and Decimal consistency]
    Gates --> Payload[Canonical seven-region JSON]
    Payload --> Builder[build_viewer.py]
    Template[Viewer HTML template] --> Builder
    Vendor[Hash-pinned Three.js] --> Builder
    Builder --> HTML[Standalone dexa_body_twin.html]
    HTML --> WebGL[Local browser Three.js view]
    HTML --> Fallback[Tabular fallback]
    Parser --> Verify[Route and embedded-payload verification]
    HTML --> Verify
```

## Request or pipeline sequence

```mermaid
sequenceDiagram
    actor U as Developer
    participant P as Parser
    participant B as Builder
    participant V as Browser
    U->>P: Explicit template input route
    P->>P: Validate provenance, units, region rows and mass
    P-->>B: Canonical payload
    B->>B: Verify vendor SHA256 and unique tokens
    B->>B: Embed JSON and Three.js source
    B-->>V: Standalone HTML opened locally
    V->>V: Read payload, construct schematic meshes
    U->>V: Select mode or region
    V->>V: Update materials, legend and inspector
```

## Module responsibilities

- `dexa_report_parser.py`: Decimal-aware number validation, explicit unit conversion, disjoint-region and mass reconciliation, strict report parsing, bounded PDF extraction, and CLI JSON output.
- `tools/build_viewer.py`: Pinned vendor integrity check, template token validation, parser normalization, safe JSON embedding, deterministic standalone output, and stale-build checking.
- `viewer/dexa_body_twin.template.html`: Embedded payload reader, mode/selection state, Three.js geometry/materials, mouse and keyboard controls, rendering, and tabular WebGL fallback.
- `tools/verify.py`: Text/PDF/JSON route parity, embedded payload parity, offline asset checks, and build reproduction report.
- `tools/browser_qa.mjs`: Playwright visual/interaction evidence for the generated viewer.
- `tools/package_release.py`: Fixed-timestamp ZIP and checksum manifest; verifies archive content against source files.

## State, ownership, and failure handling

The parser computes fresh normalized objects and summary values from input masses. It uses Decimal while reconciling, then exports JSON floats. The build owns generated HTML; source changes belong in the template. Browser state tracks mode, hovered/selected region, camera targets, drag state, and readiness through window.__DEXA_STATE__. Data stays embedded and the application does not fetch a remote API. WebGL failure exposes the same payload in a table. No patient database or browser persistence exists.

## Execution and verification

Run from the repository root:

```sh
python -m pytest tests -q
python tools/build_viewer.py --check
python tools/verify.py
# Optional installed-browser check: npm run qa
```

tests/test_build_pipeline.py adds build integrity guards, duplicate-template-token rejection, a parser-to-embedded-HTML comparison, and stale-output detection in a temporary file. Existing parser tests retain unit and format coverage.

## Integration boundaries

This is invented educational body-composition data and an explicit template parser. It performs no OCR, vendor ROI inference, diagnosis, treatment recommendation, scanner validation, or hardware measurement. Browser rendering needs WebGL or uses its table fallback.

`TECH_DEBT.md` records proposed improvements. The proposed patches are not production changes.
