"""NumPy 벡터 저장소와 코사인 Top-K 검색 (모델과 무관한 부분만 담당).

저장 구조 (index_run 폴더)
  embeddings.npy   float32 (N, dim), 행마다 L2 정규화된 벡터
  rows.jsonl       i번째 줄 = embeddings의 i번째 행에 해당하는 Chunk 메타데이터(chunk_id, doc_id, 위치, 텍스트 등)
  index_run.json   모델·설정·해시·소요 시간

행 번호가 벡터와 메타데이터를 잇는 유일한 연결 고리이므로, 저장할 때 행 수·chunk_id 순서·해시를 함께 기록하고
불러올 때 다시 확인한다. 같은 인터페이스(add / search)를 벡터 DB 구현으로 바꿔 끼울 수 있다.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .sources import read_jsonl, write_jsonl


@dataclass
class Hit:
    rank: int
    score: float                       # Dense(코사인) 점수. 재정렬해도 이 값은 그대로 둔다
    row: dict
    dense_rank: int | None = None      # 재정렬했을 때만: Dense 단계 순위
    rerank_score: float | None = None  # 재정렬했을 때만: Reranker 점수


class NumpyVectorStore:
    def __init__(self, vectors: np.ndarray, rows: list[dict]):
        if vectors.ndim != 2 or len(vectors) != len(rows):
            raise ValueError(f"벡터 {vectors.shape}와 메타데이터 {len(rows)}행의 개수가 다름")
        norms = np.linalg.norm(vectors, axis=1)
        if not np.allclose(norms, 1.0, atol=1e-3):
            raise ValueError("벡터가 L2 정규화되어 있지 않음 (코사인 = 내적 전제가 깨짐)")
        self.vectors = vectors.astype(np.float32, copy=False)
        self.rows = rows

    # ---- 저장/불러오기 ----
    @staticmethod
    def vectors_sha256(v: np.ndarray) -> str:
        return hashlib.sha256(np.ascontiguousarray(v).tobytes()).hexdigest()

    def save(self, d: Path) -> dict:
        d.mkdir(parents=True, exist_ok=True)
        np.save(d / "embeddings.npy", self.vectors)
        write_jsonl(d / "rows.jsonl", self.rows)
        return {"n_rows": len(self.rows), "dim": int(self.vectors.shape[1]),
                "vectors_sha256": self.vectors_sha256(self.vectors),
                "row_chunk_ids_sha256": hashlib.sha256("\n".join(r["chunk_id"] for r in self.rows).encode()).hexdigest()}

    @classmethod
    def load(cls, d: Path) -> "NumpyVectorStore":
        v = np.load(d / "embeddings.npy")
        rows = read_jsonl(d / "rows.jsonl")
        meta = json.loads((d / "index_run.json").read_text(encoding="utf-8"))["store"]
        if cls.vectors_sha256(v) != meta["vectors_sha256"]:
            raise ValueError("embeddings.npy 해시가 index_run.json 기록과 다름")
        ids = hashlib.sha256("\n".join(r["chunk_id"] for r in rows).encode()).hexdigest()
        if ids != meta["row_chunk_ids_sha256"]:
            raise ValueError("rows.jsonl의 chunk_id 순서가 index_run.json 기록과 다름")
        return cls(v, rows)

    # ---- 검색 ----
    def search(self, q: np.ndarray, k: int = 5, masks: list[np.ndarray | None] | None = None) -> list[list[Hit]]:
        """q: (m, dim) 정규화된 질문 벡터. 반환: 질문마다 점수 내림차순 상위 k개.

        masks: 질문마다 검색 허용 행(bool, 길이 N) 또는 None(전체). 메타데이터 필터(filters.py)에 쓴다.
        허용 행이 k개보다 적으면 그만큼만 돌려준다.
        """
        if q.ndim == 1:
            q = q[None, :]
        scores = q.astype(np.float32) @ self.vectors.T          # (m, N) 코사인 유사도
        out = []
        for i, s in enumerate(scores):
            m = masks[i] if masks is not None else None
            if m is not None:
                s = np.where(m, s, -np.inf)
                kk = min(k, int(m.sum()))
            else:
                kk = min(k, s.shape[0])
            if kk <= 0:
                out.append([])
                continue
            top = np.argpartition(-s, kk - 1)[:kk]                # 전수 비교 후 상위 k개만 정렬
            top = top[np.argsort(-s[top], kind="stable")]
            out.append([Hit(rank=r + 1, score=float(s[j]), row=self.rows[j]) for r, j in enumerate(top)])
        return out
