"""The committed JSON must be exactly what the deterministic builder produces."""

from __future__ import annotations

import json

from synthetic_content.build import MANAGED_DIRS, build, generate


def test_committed_data_matches_generator(data_root):
    expected = generate()
    for rel, doc in expected.items():
        on_disk = (data_root / rel).read_text(encoding="utf-8")
        assert on_disk == json.dumps(doc, indent=2, ensure_ascii=False) + "\n", f"{rel} is stale; run scripts/build_synthetic_data.py"
    present = {
        p.relative_to(data_root).as_posix()
        for d in MANAGED_DIRS for p in (data_root / d).rglob("*.json")
    }
    assert present == set(expected), f"unexpected files: {present - set(expected)}"


def test_generator_is_deterministic(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    build(a)
    build(b)
    for f in a.rglob("*.json"):
        assert f.read_bytes() == (b / f.relative_to(a)).read_bytes()
