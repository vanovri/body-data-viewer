import json
from pathlib import Path

import pytest

import dexa_report_parser as parser
from tools import build_viewer
from tools.verify import embedded_payload


def test_render_rejects_tampered_vendor_before_embedding(monkeypatch):
    monkeypatch.setattr(build_viewer, 'THREE_SHA256', '0' * 64)
    with pytest.raises(SystemExit, match='pinned SHA-256'):
        build_viewer.render()


def test_render_rejects_duplicate_payload_placeholder(tmp_path, monkeypatch):
    template = tmp_path / 'template.html'
    template.write_text('__DEXA_PAYLOAD____DEXA_PAYLOAD__<!-- INLINE_THREE -->', encoding='utf-8')
    monkeypatch.setattr(build_viewer, 'TEMPLATE', template)
    with pytest.raises(SystemExit, match='exactly one'):
        build_viewer.render()


def test_parser_render_and_stale_build_detection_share_one_payload(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    expected = parser.parse_text((root / 'examples/synthetic_report.txt').read_text(encoding='utf-8'))
    output = tmp_path / 'viewer.html'
    monkeypatch.setattr(build_viewer, 'OUTPUT', output)
    built = build_viewer.build()
    assert embedded_payload(output.read_text(encoding='utf-8')) == expected
    assert built['payload_regions'] == 7
    assert build_viewer.build(check=True)['sha256'] == built['sha256']
    output.write_text('stale output', encoding='utf-8')
    with pytest.raises(SystemExit, match='stale'):
        build_viewer.build(check=True)
