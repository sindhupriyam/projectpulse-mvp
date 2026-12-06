"""Optional local sentence embeddings (Phase 4).

``OnnxMiniLMEncoder`` runs the official ONNX export of
sentence-transformers/all-MiniLM-L6-v2 on CPU with ONNX Runtime: tokenise,
run the transformer, mean-pool over the attention mask, L2-normalise. It
produces the same 384-dimensional vectors as the sentence-transformers
library (within float tolerance) without torch.

Rules this module follows:

* **Never downloads.** It only reads files from a local directory
  (``PULSE_EMBEDDING_MODEL_DIR`` or ``models/all-MiniLM-L6-v2``). Downloading
  is an explicit, separate step: ``scripts/download_embedding_model.py``.
* **Optional dependencies.** ``onnxruntime`` and ``tokenizers`` are imported
  lazily; if either (or the model files) is missing, ``probe_encoder`` says why
  and the caller falls back to BM25.
* **No external service.** Text never leaves the process.
* **Cache isolation.** ``EmbeddingCache`` maps SHA-256(model, text) to a
  vector. It stores no text, no record IDs and no access metadata, and it is
  only ever filled with, and queried for, units that were already authorised
  for the caller. A vector is useless without the text, which the caller must
  already be authorised to read.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_NAME = "all-MiniLM-L6-v2"
#: remote path in the model repository -> local file name
MODEL_FILES = {
    "onnx/model.onnx": "model.onnx",
    "tokenizer.json": "tokenizer.json",
    "config.json": "config.json",
}
MAX_TOKENS = 256          # the model's max_seq_length
BATCH_SIZE = 16
MAX_CACHE_ENTRIES = 50_000


def default_model_dir() -> Path:
    env = os.environ.get("PULSE_EMBEDDING_MODEL_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[3] / "models" / MODEL_NAME


@dataclass(frozen=True)
class EncoderStatus:
    available: bool
    reason: str | None          # None, DEPENDENCIES_MISSING, MODEL_FILES_MISSING, LOAD_FAILED
    model_dir: str


def probe_encoder(model_dir: Path | None = None) -> EncoderStatus:
    """Cheap availability check: imports and files only. Loads and downloads nothing."""
    d = Path(model_dir) if model_dir else default_model_dir()
    if importlib.util.find_spec("onnxruntime") is None or importlib.util.find_spec("tokenizers") is None \
            or importlib.util.find_spec("numpy") is None:
        return EncoderStatus(False, "DEPENDENCIES_MISSING", str(d))
    if not all((d / f).is_file() for f in ("model.onnx", "tokenizer.json")):
        return EncoderStatus(False, "MODEL_FILES_MISSING", str(d))
    return EncoderStatus(True, None, str(d))


class EmbeddingCache:
    """Content-addressed vector cache: key = SHA-256(model id + text). Holds no text."""

    def __init__(self, model_key: str, max_entries: int = MAX_CACHE_ENTRIES):
        self._model_key = model_key
        self._max = max_entries
        self._vectors: dict[str, object] = {}
        self._lock = threading.Lock()

    def key(self, text: str) -> str:
        return hashlib.sha256(f"{self._model_key}\x00{text}".encode("utf-8")).hexdigest()

    def get(self, text: str):
        return self._vectors.get(self.key(text))

    def put(self, text: str, vector) -> None:
        with self._lock:
            if len(self._vectors) >= self._max:
                self._vectors.clear()          # simple bound; recomputation is cheap at this scale
            self._vectors[self.key(text)] = vector

    def __len__(self) -> int:
        return len(self._vectors)

    def keys(self) -> tuple[str, ...]:
        return tuple(self._vectors)


class CachedEncoder:
    """Wraps any encoder with an ``EmbeddingCache``. Only uncached texts are encoded."""

    def __init__(self, encoder, model_key: str):
        self._encoder = encoder
        self.cache = EmbeddingCache(model_key)
        self.name = getattr(encoder, "name", "encoder")

    def encode(self, texts: Sequence[str]):
        out = [self.cache.get(t) for t in texts]
        missing = [i for i, v in enumerate(out) if v is None]
        if missing:
            vectors = self._encoder.encode([texts[i] for i in missing])
            for i, v in zip(missing, vectors):
                self.cache.put(texts[i], v)
                out[i] = v
        return out


class OnnxMiniLMEncoder:
    """all-MiniLM-L6-v2 via ONNX Runtime (CPU). Returns L2-normalised numpy vectors."""

    name = MODEL_NAME

    def __init__(self, model_dir: Path | None = None, threads: int | None = None):
        status = probe_encoder(model_dir)
        if not status.available:
            raise RuntimeError(f"embedding model unavailable: {status.reason}")
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        d = Path(status.model_dir)
        self._np = np
        self._tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        self._tok.enable_truncation(max_length=MAX_TOKENS)
        self._tok.enable_padding(pad_id=0, pad_token="[PAD]")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads or min(4, os.cpu_count() or 1)
        opts.log_severity_level = 3
        self._session = ort.InferenceSession(str(d / "model.onnx"), sess_options=opts,
                                             providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._session.get_inputs()}
        self.model_dir = str(d)

    def encode(self, texts: Sequence[str]):
        """Encode in length-sorted batches (less padding), returned in input order."""
        np = self._np
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        out: list = [None] * len(texts)
        for start in range(0, len(order), BATCH_SIZE):
            idx = order[start:start + BATCH_SIZE]
            batch = [texts[i] if texts[i].strip() else " " for i in idx]
            enc = self._tok.encode_batch(batch)
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feeds = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self._inputs:
                feeds["token_type_ids"] = np.zeros_like(ids)
            hidden = self._session.run(None, feeds)[0]                    # (batch, tokens, 384)
            m = mask[..., None].astype(np.float32)
            pooled = (hidden * m).sum(axis=1) / np.clip(m.sum(axis=1), 1e-9, None)
            pooled /= np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)
            for i, v in zip(idx, pooled.astype(np.float32)):
                out[i] = v
        return out


_SHARED: dict[str, CachedEncoder] = {}
_SHARED_LOCK = threading.Lock()


def load_encoder(model_dir: Path | None = None) -> tuple[CachedEncoder | None, EncoderStatus]:
    """Load (once per process and model dir) a cached local encoder, or explain why not."""
    status = probe_encoder(model_dir)
    if not status.available:
        return None, status
    with _SHARED_LOCK:
        if status.model_dir not in _SHARED:
            try:
                _SHARED[status.model_dir] = CachedEncoder(OnnxMiniLMEncoder(Path(status.model_dir)),
                                                          f"{MODEL_ID}@{status.model_dir}")
            except Exception:                          # corrupt files, incompatible runtime, ...
                return None, EncoderStatus(False, "LOAD_FAILED", status.model_dir)
        return _SHARED[status.model_dir], status
