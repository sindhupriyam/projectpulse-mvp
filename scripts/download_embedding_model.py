#!/usr/bin/env python3
"""Explicit, one-time download of the optional local embedding model.

ProjectPulse NEVER downloads a model on its own (not at startup, not during
retrieval). Run this script deliberately if you want semantic or hybrid
retrieval; BM25 works without it.

Model: sentence-transformers/all-MiniLM-L6-v2 (Apache-2.0), official ONNX
export. Only the files needed for inference are fetched (~90 MB), not the
whole repository. Files are written to the model directory (default
``models/all-MiniLM-L6-v2``, git-ignored; override with
``PULSE_EMBEDDING_MODEL_DIR`` or ``--dest``), together with a
``MODEL_MANIFEST.json`` recording the revision and SHA-256 of every file.

Usage (from the repository root, with the venv active):

    python scripts/download_embedding_model.py
    python scripts/download_embedding_model.py --dest /path/to/models/all-MiniLM-L6-v2
    python scripts/download_embedding_model.py --verify     # re-hash local files, no network

Nothing about your project, data or queries is sent: the requests are plain
public file downloads from huggingface.co.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectpulse.core.embeddings import MODEL_FILES, MODEL_ID, default_model_dir  # noqa: E402

BASE = "https://huggingface.co"
USER_AGENT = "projectpulse-model-download/1.0"


def _get(url: str, timeout: int = 60):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_revision(revision: str) -> str:
    with _get(f"{BASE}/api/models/{MODEL_ID}/revision/{revision}") as resp:
        return json.load(resp)["sha"]


def download(dest: Path, revision: str) -> dict:
    sha = resolve_revision(revision)
    dest.mkdir(parents=True, exist_ok=True)
    files = {}
    for remote, local in MODEL_FILES.items():
        url = f"{BASE}/{MODEL_ID}/resolve/{sha}/{remote}"
        target = dest / local
        fd, tmp = tempfile.mkstemp(dir=dest, prefix=".dl-")
        try:
            with _get(url, timeout=300) as resp, os.fdopen(fd, "wb") as out:
                total = 0
                for chunk in iter(lambda: resp.read(1 << 20), b""):
                    out.write(chunk)
                    total += len(chunk)
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        files[local] = {"bytes": target.stat().st_size, "sha256": _sha256(target)}
        print(f"  {local:24} {files[local]['bytes'] / 1e6:8.1f} MB  sha256 {files[local]['sha256'][:16]}...")
    manifest = {"model_id": MODEL_ID, "revision": sha, "format": "onnx", "license": "apache-2.0",
                "files": files}
    (dest / "MODEL_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def verify(dest: Path) -> int:
    mf = dest / "MODEL_MANIFEST.json"
    if not mf.exists():
        print(f"No MODEL_MANIFEST.json in {dest}")
        return 1
    manifest = json.loads(mf.read_text())
    bad = [name for name, meta in manifest["files"].items()
           if not (dest / name).exists() or _sha256(dest / name) != meta["sha256"]]
    print("VERIFIED" if not bad else f"MISMATCH: {bad}")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Explicitly download the optional local embedding model.")
    ap.add_argument("--dest", type=Path, default=None, help="model directory (default: PULSE_EMBEDDING_MODEL_DIR "
                                                            "or models/all-MiniLM-L6-v2)")
    ap.add_argument("--revision", default="main", help="Hugging Face revision to resolve and pin (default: main)")
    ap.add_argument("--verify", action="store_true", help="verify local files against the manifest; no network")
    args = ap.parse_args()
    dest = (args.dest or default_model_dir()).resolve()
    if args.verify:
        return verify(dest)
    print(f"Downloading {MODEL_ID} (ONNX) to {dest}")
    manifest = download(dest, args.revision)
    total = sum(f["bytes"] for f in manifest["files"].values())
    print(f"Done: revision {manifest['revision']}, {total / 1e6:.1f} MB. Semantic retrieval now works offline.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
