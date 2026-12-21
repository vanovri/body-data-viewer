# Body Data Viewer — seven-region DEXA-style teaching twin

A small, offline tool that reads a **documented synthetic text template**, validates its arithmetic, and draws the result on a **schematic 3D mannequin**. The viewer has three heatmap layers, a raycast inspector and an explicit missing-data rule.

![Fat-percent layer on the schematic mannequin](docs/preview.png)

It is not a medical device, not a DEXA scanner vendor adapter, not OCR, and not a diagnostic aid. The sample data is invented. Nothing here is validated against a real scanner or population.

## What it does

**1. Strict parser (`dexa_report_parser.py`)**

- Accepts only the documented `BODY_DATA_V1` template, as UTF-8 text, a text-layer PDF or a JSON payload.
- Requires seven **disjoint** regions — `head`, `left_arm`, `right_arm`, `trunk`, `pelvis`, `left_leg`, `right_leg` — and rejects any partition where trunk and pelvis overlap.
- Requires explicit units (`g`/`kg` for mass, `g/cm2` for areal BMD), an explicit fat-percent basis (`soft_tissue` or `region_total`) and an explicit provenance label (`synthetic` or `local_import`).
- Recomputes every region total from fat + lean soft tissue + BMC, sums the seven regions, and rejects the payload when the result differs from the reported total by **more than 0.5 %**.
- Rejects a reported fat percentage that conflicts with the declared basis by more than **0.2 percentage points**.
- Keeps `NA` as `null`. Missing values are never estimated from other segments, and never rendered as zero.

**2. Schematic viewer (`dexa_body_twin.html`, generated)**

- One self-contained file: three.js, the CSS and the verified payload are embedded, so it opens from disk with no server, CDN or network.
- Three layers: tissue fat %, lean soft-tissue mass, and skeletal BMD with the soft tissue made translucent.
- Hover or click any of the seven segments for the region inspector. Segments without a value are grey and labelled `not reported`.
- Whole-body KPIs and left/right lean deltas come from the payload's `summary`, never from hard-coded numbers.

![Skeletal BMD layer](docs/preview-bmd.png)

## Run it

Python 3.11+ for the parser; Node 20+ only for the optional browser QA.

```sh
python -m pip install -r requirements-dev.txt

# Parse the three fixture routes; the outputs must be identical
python dexa_report_parser.py --text examples/synthetic_report.txt --out output/from_text.json
python dexa_report_parser.py --pdf output/pdf/synthetic_report.pdf --out output/from_pdf.json
python dexa_report_parser.py --json data/synthetic.json --out output/from_json.json

# Rebuild the standalone viewer from the template + fixtures, then open it
python tools/build_viewer.py
start dexa_body_twin.html        # Windows
```

To regenerate the PDF fixture and the viewer in one pass:

```sh
python tools/create_example_pdf.py
python tools/build_viewer.py --check   # fails if the committed HTML is stale
```

## Verification

- `pytest` runs **40 referee tests**: the three input routes, unit conversion, missing-value preservation, fat-basis consistency, mass-gate boundaries, structural rejections (missing/duplicate/unknown region, bad schema, bad units, overlapping partition, boolean or out-of-range numbers), PDF/CLI corruption handling, CLI output protection and clean CLI error handling.
- The three routes produce byte-identical JSON for the same fixture.
- Browser QA (`npm ci && npx playwright install chromium && npm run qa`) drives a real Chromium session, captures console errors, switches all three layers, and raycasts the trunk. Evidence lands in `docs/browser-qa.json` and four screenshots in `docs/`.
- `tools/verify.py` re-runs the parser, checks the embedded payload byte-for-byte, confirms no external URLs in the artifact, and writes `reports/verification.json`.

Latest local run on 2026-12-22:

| Check | Result |
| --- | --- |
| Tests | 40 passed |
| Text = PDF = JSON | identical |
| Computed total vs reported | 80.000 kg vs 80.000 kg (0.000 %) |
| Fat / lean soft tissue / BMC | 17.45 / 59.65 / 2.90 kg |
| Browser console errors | 0 |
| WebGL renderer used by QA | SwiftShader (software) in headless Chromium |
| Viewer payload regions | 7, provenance `synthetic` |

## Data contract

| Field | Meaning | Unit / rule |
| --- | --- | --- |
| `fat_pct` | Fat mass over the declared basis | %, optional |
| `fat_kg`, `lean_soft_kg`, `bmc_kg` | Region masses | kg after conversion |
| `total_kg` | Sum of the three masses | kg, recomputed |
| `bmd_g_cm2` | **Areal** bone density | g/cm², optional |
| `z_score` | Supplied Z-score | SD, optional |
| `reported_total_mass_kg` | Table total for reconciliation | kg |
| `region_partition` | Must be `disjoint_7` | — |
| `fat_percent_basis` | `soft_tissue` or `region_total` | — |

Things the parser deliberately does **not** do:

- It does not treat BMC as BMD. BMC is a mass in kilograms; BMD is an areal density in g/cm².
- It does not call lean soft tissue "skeletal muscle". It is not a direct muscle measurement.
- It does not infer a vendor region map. The seven-region partition is invented for this template.
- It does not reconcile by silently adjusting numbers. A failed gate is an error, not a correction.

## Limits

- Text must follow the template exactly; this is not a general DEXA report reader or OCR pipeline.
- PDF support requires an embedded text layer, 1–3 pages, ≤5 MB, unencrypted. Scanned reports are rejected.
- JSON duplicate keys are silently collapsed by `json.loads`; the parser cannot detect them.
- Schema version 1 only. No DXA device metadata, scan date, reference population or precision error.
- Geometry is a schematic mannequin, not an anatomical model. It is not a scanner ROI projection.
- Z-scores are displayed only when the report supplies them; no classification is derived.
- Browser QA uses software WebGL in headless Chromium, so frame timing is not a performance measurement.

## Layout

```
dexa_report_parser.py        strict parser + CLI
dexa_body_twin.html          generated standalone viewer (do not edit)
viewer/…template.html        viewer source
vendor/three.min.js          pinned three.js r128 (SHA-256 checked at build)
data/synthetic.json          canonical synthetic payload
examples/synthetic_report.txt documented text fixture
output/pdf/…pdf              single-page PDF fixture (generated)
tools/build_viewer.py        embeds three.js + verified payload
tools/create_example_pdf.py  regenerates the PDF fixture
tools/verify.py              verification report
tools/package_release.py     reproducible ZIP + SHA-256
tools/browser_qa.mjs         Playwright QA and screenshots
tests/                       40 referee tests
docs/                        previews and browser evidence
```

## Provenance and licence

All numbers are invented teaching data, labelled `SYNTHETIC`. No patient, scan or vendor report is included. The parser, viewer and fixtures were built for this portfolio piece with AI assistance, then tested locally.

MIT — see [LICENSE](LICENSE).
