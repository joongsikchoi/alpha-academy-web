"""임베딩 캐시: 같은 모델 + 같은 입력 문자열이면 다시 계산하지 않는다.

왜 필요한가
- CPU에서 Chunk당 약 0.75~1.3초. 31개 문서 전체 인덱스에 44분이 걸렸다.
- 추출 수정·Chunk 설정 비교를 반복하면 대부분의 Chunk 입력은 그대로인데 매번 전부 다시 계산했다.

설계
- 키 = sha256(모델 이름 + 모델 커밋 + 임베딩 입력 문자열). 입력 문자열에는 머리말(제목·섹션)까지 들어가므로
  머리말 방식이나 Chunk 경계가 바뀐 Chunk는 자동으로 '새 입력'이 되어 다시 계산된다(잘못 재사용될 수 없음).
- max_seq_length는 키에 넣지 않는다. 인덱스가 잘림(입력 토큰 > max_seq_length)을 허용하지 않으므로
  잘리지 않은 입력의 벡터는 max_seq_length와 무관하다(배치 padding 차이로 생기는 1e-6 수준 차이만 있음, verify로 확인).
- 저장: data/embed_cache/<모델>/shard_<번호>.npy (float32, L2 정규화) + shard_<번호>.jsonl (행마다 key·토큰 수·출처).
  shard는 '쓰기 → 이름 바꾸기' 순서로 저장해, 중간에 멈춰도 반쯤 쓰인 shard가 남지 않는다.
- 중간 저장(checkpoint): index.py가 일정 개수마다 새 shard를 저장한다. 다시 실행하면 저장된 것은 캐시에서 읽고
  나머지만 계산한다(재시작 = 같은 명령을 다시 실행).
- 기존 인덱스 재사용(seed): 기존 index_run의 embeddings.npy와 rows.jsonl로 입력 문자열을 다시 만들어 캐시에 넣는다.
  index_run.json의 해시(벡터·chunk_id 순서)를 먼저 확인하고, 머리말 방식이 기록과 같을 때만 넣는다.
- 검증(verify): 캐시에서 표본을 뽑아 지금 모델로 다시 계산하고 코사인 유사도를 비교한다.

실행
  python -m retrieval.embed_cache seed --index-run index_20261201T211325
  python -m retrieval.embed_cache verify --sample 24
  python -m retrieval.embed_cache stats
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

import numpy as np

from .sources import DATA, read_jsonl

CACHE_ROOT = DATA / "embed_cache"


def model_slug(model: str) -> str:
    return model.replace("/", "--")


def cache_key(model: str, revision: str | None, text: str) -> str:
    h = hashlib.sha256()
    h.update(f"{model}\x00{revision or ''}\x00".encode("utf-8"))
    h.update(text.encode("utf-8"))
    return h.hexdigest()


class EmbeddingCache:
    def __init__(self, model: str, revision: str | None, root: Path = CACHE_ROOT):
        self.model, self.revision = model, revision
        self.dir = root / model_slug(model)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._vecs: list[np.ndarray] = []
        self._index: dict[str, tuple[int, int]] = {}      # key -> (shard 순번, 행)
        self._meta: dict[str, dict] = {}
        self._load()

    # ---- 읽기 ----
    def _shards(self) -> list[Path]:
        return sorted(self.dir.glob("shard_*.npy"))

    def _load(self) -> None:
        for si, p in enumerate(self._shards()):
            meta_p = p.with_suffix(".jsonl")
            if not meta_p.exists():
                continue                                   # 짝이 없는 shard는 쓰다 멈춘 것: 무시
            v = np.load(p)
            rows = read_jsonl(meta_p)
            if len(rows) != len(v):
                continue
            self._vecs.append(v)
            k = len(self._vecs) - 1
            for i, r in enumerate(rows):
                if r.get("model") != self.model or (r.get("revision") or None) != (self.revision or None):
                    continue
                self._index.setdefault(r["key"], (k, i))
                self._meta.setdefault(r["key"], r)

    def __len__(self) -> int:
        return len(self._index)

    def key(self, text: str) -> str:
        return cache_key(self.model, self.revision, text)

    def get(self, key: str) -> np.ndarray | None:
        loc = self._index.get(key)
        return None if loc is None else self._vecs[loc[0]][loc[1]]

    # ---- 쓰기 ----
    def add(self, keys: list[str], vecs: np.ndarray, meta: list[dict]) -> Path | None:
        """새 키만 shard 하나로 저장한다(원자적). 반환: 저장한 shard 경로."""
        keep, seen = [], set()
        for i, k in enumerate(keys):                       # 이미 있거나 같은 호출 안에서 중복된 키는 건너뜀
            if k not in self._index and k not in seen:
                keep.append(i); seen.add(k)
        if not keep:
            return None
        v = np.ascontiguousarray(vecs[keep].astype(np.float32))
        if not np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-3):
            raise ValueError("정규화되지 않은 벡터는 캐시에 넣지 않음")
        n = len(self._shards())
        stem = f"shard_{datetime.now().strftime('%Y%m%dT%H%M%S%f')}_{n:05d}"
        npy, jl = self.dir / f"{stem}.npy", self.dir / f"{stem}.jsonl"
        tmp = self.dir / f"{stem}.tmp.npy"
        np.save(tmp, v)
        os.replace(tmp, npy)
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        lines = [json.dumps({"key": keys[i], "model": self.model, "revision": self.revision, "created_at": now,
                             **meta[i]}, ensure_ascii=False) for i in keep]
        tmpj = self.dir / f"{stem}.tmp.jsonl"
        tmpj.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(tmpj, jl)                               # jsonl이 생겨야 shard가 유효해진다
        self._vecs.append(v)
        k = len(self._vecs) - 1
        for j, i in enumerate(keep):
            self._index[keys[i]] = (k, j)
            self._meta[keys[i]] = {"key": keys[i], **meta[i]}
        return npy

    def sample_keys(self, n: int, seed: int = 20261201) -> list[str]:
        rng = np.random.default_rng(seed)
        ks = sorted(self._index)
        return [ks[i] for i in rng.choice(len(ks), size=min(n, len(ks)), replace=False)]

    def meta(self, key: str) -> dict:
        return self._meta.get(key, {})


# ---------------------------------------------------------------- 명령
def _index_dir(persona: str, run: str) -> Path:
    return DATA / "index" / persona / run


def seed(persona: str, index_run: str) -> dict:
    """기존 index_run의 벡터를 캐시에 넣는다. 해시·머리말 방식을 확인한 뒤에만."""
    from .chunk import embed_input
    from .store import NumpyVectorStore
    d = _index_dir(persona, index_run)
    run = json.loads((d / "index_run.json").read_text(encoding="utf-8"))
    store = NumpyVectorStore.load(d)                       # 벡터·chunk_id 순서 해시 확인 포함
    mode = run.get("embed_input_mode", "title_section")    # 이 필드가 없는 초기 인덱스는 title_section(결정 015)
    e = run["embedder"]
    rev = (e.get("hf_cache_refs") or {}).get("main")
    cache = EmbeddingCache(e["model"], rev)
    before = len(cache)
    texts = [embed_input(r, mode) for r in store.rows]
    keys = [cache.key(t) for t in texts]
    meta = [{"n_tokens": r.get("n_tokens_embed_input"), "source": f"seed:{index_run}", "chunk_id": r["chunk_id"],
             "max_seq_length": e.get("max_seq_length")} for r in store.rows]
    cache.add(keys, store.vectors, meta)
    return {"index_run": index_run, "embed_input_mode": mode, "rows": len(keys), "added": len(cache) - before,
            "cache_size": len(cache), "model": e["model"], "revision": rev}


def verify(model: str, revision: str | None, n: int, persona: str = "buffett") -> dict:
    """캐시 표본을 다시 계산해 코사인 비교. 입력 문자열은 seed 출처 인덱스의 rows에서 다시 만든다."""
    from .chunk import embed_input
    from .embed import Embedder
    cache = EmbeddingCache(model, revision)
    keys = cache.sample_keys(n)
    by_src: dict[str, list[str]] = {}
    for k in keys:
        by_src.setdefault(cache.meta(k).get("source", ""), []).append(k)
    texts, kk, maxseq = [], [], []
    for src, ks in by_src.items():
        if not src.startswith("seed:") and not src.startswith("index:"):
            continue
        run_id = src.split(":", 1)[1]
        d = _index_dir(persona, run_id)
        if not d.exists():
            continue
        run = json.loads((d / "index_run.json").read_text(encoding="utf-8"))
        rows = {r["chunk_id"]: r for r in read_jsonl(d / "rows.jsonl")}
        mode = run.get("embed_input_mode", "title_section")
        for k in ks:
            r = rows.get(cache.meta(k).get("chunk_id"))
            if r is None:
                continue
            t = embed_input(r, mode)
            if cache.key(t) != k:
                continue
            texts.append(t); kk.append(k); maxseq.append(cache.meta(k).get("n_tokens") or 0)
    emb = Embedder(model, max_seq_length=max(1024, max(maxseq or [0]) + 8))
    fresh = emb.encode_passages(texts, show_progress=False)
    cos = [float(np.dot(fresh[i], cache.get(k))) for i, k in enumerate(kk)]
    return {"n_checked": len(cos), "cos_min": round(min(cos), 6) if cos else None,
            "cos_mean": round(float(np.mean(cos)), 6) if cos else None, "ok": bool(cos) and min(cos) >= 0.9999}


def main(argv=None) -> int:
    import io
    import sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=("seed", "verify", "stats"))
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8: 특정 투자자 기본값 없음)")
    ap.add_argument("--index-run", action="append", help="seed: 넣을 index_run (여러 번 지정 가능)")
    ap.add_argument("--model", default="BAAI/bge-m3")
    ap.add_argument("--sample", type=int, default=24)
    args = ap.parse_args(argv)
    from .embed import hf_cache_revision
    rev = hf_cache_revision(args.model).get("main")
    if args.command == "seed":
        for r in args.index_run or []:
            print(json.dumps(seed(args.persona, r), ensure_ascii=False))
    elif args.command == "verify":
        res = verify(args.model, rev, args.sample, args.persona)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res["ok"] else 1
    else:
        c = EmbeddingCache(args.model, rev)
        print(json.dumps({"model": args.model, "revision": rev, "entries": len(c), "shards": len(c._shards()),
                          "dir": str(c.dir)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
