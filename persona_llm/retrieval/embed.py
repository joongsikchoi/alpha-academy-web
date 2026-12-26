"""임베딩 생성 (모델 의존 부분만 담당).

검색(store.py)과 분리해 두어, 나중에 모델을 바꾸거나 벡터 DB로 옮겨도 이 파일의 인터페이스
`Embedder.encode_passages(texts) / encode_queries(texts) -> float32 (n, dim), L2 정규화`만 지키면 된다.

BGE-M3는 Dense·Sparse·Multi-vector 세 방식을 지원하지만, MVP는 Dense만 사용한다(팀 결정).
sentence-transformers로 불러오면 Dense 출력([CLS] 벡터, 1024차원)만 나온다.
BGE-M3 Dense 검색은 질문에 별도 지시문(instruction)을 붙이지 않는다(모델 카드 권장).
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np


def hf_cache_revision(model_name: str) -> dict:
    """로컬 Hugging Face 캐시에서 refs/main이 가리키는 커밋 해시를 읽는다(네트워크 없이)."""
    try:
        from huggingface_hub.constants import HF_HUB_CACHE
    except ImportError:
        return {}
    d = Path(HF_HUB_CACHE) / ("models--" + model_name.replace("/", "--"))
    out = {}
    refs = d / "refs"
    if refs.exists():
        for p in refs.rglob("*"):
            if p.is_file():
                out[p.relative_to(refs).as_posix()] = p.read_text().strip()
    return out


class Embedder:
    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "cpu", batch_size: int = 16,
                 max_seq_length: int = 1024, revision: str | None = None, local_files_only: bool = False):
        from sentence_transformers import SentenceTransformer
        t0 = time.perf_counter()
        # revision·local_files_only: 결정 024 — config/active_versions.json의 고정 커밋을 오프라인 캐시에서만 읽는다
        self.model = SentenceTransformer(model_name, device=device, revision=revision, local_files_only=local_files_only)
        # Chunk 최대 약 570 토큰 → 1024로 제한해 메모리 사용을 줄인다(8192 기본값은 불필요).
        self.model.max_seq_length = max_seq_length
        self.load_seconds = time.perf_counter() - t0
        self.model_name, self.device, self.batch_size, self.revision = model_name, device, batch_size, revision
        self.local_files_only = local_files_only
        get_dim = getattr(self.model, "get_embedding_dimension", None) or self.model.get_sentence_embedding_dimension
        self.dim = get_dim()

    def _encode(self, texts: list[str], show_progress: bool = False) -> np.ndarray:
        v = self.model.encode(texts, batch_size=self.batch_size, normalize_embeddings=True,
                              convert_to_numpy=True, show_progress_bar=show_progress)
        return v.astype(np.float32, copy=False)

    def encode_passages(self, texts: list[str], show_progress: bool = True) -> np.ndarray:
        return self._encode(texts, show_progress)

    def encode_queries(self, texts: list[str]) -> np.ndarray:
        return self._encode(texts)

    def describe(self) -> dict:
        import sentence_transformers
        import torch
        import transformers
        return {
            "model": self.model_name, "requested_revision": self.revision, "local_files_only": self.local_files_only,
            "hf_cache_refs": hf_cache_revision(self.model_name),
            "embedding_type": "dense", "pooling": "cls (sentence-transformers config)", "normalize": True,
            "similarity": "cosine (= inner product of L2-normalized vectors)", "query_instruction": None,
            "dim": self.dim, "max_seq_length": self.model.max_seq_length, "batch_size": self.batch_size,
            "device": self.device, "dtype": "float32",
            "torch_threads": torch.get_num_threads(),
            "versions": {"sentence_transformers": sentence_transformers.__version__,
                         "transformers": transformers.__version__, "torch": torch.__version__,
                         "numpy": np.__version__},
            "env": {"HF_HUB_OFFLINE": os.environ.get("HF_HUB_OFFLINE")},
        }
