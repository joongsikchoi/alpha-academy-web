"""Dense 검색 후보의 재정렬(Reranker). 모델 의존 부분과 순서 계산 부분을 나눈다.

흐름 (search.py·evaluate.py·rerank_io.py 공통)
  메타데이터 필터(마스크) → Dense 순위 상위 N개(후보) → (선택) Reranker 점수로 N개만 다시 정렬 → 상위 k개

인터페이스
  Reranker: score(query: str, passages: list[str]) -> list[float]   (클수록 관련성 높음)
  rerank(query, candidates, reranker, top_n)   : 모델로 상위 top_n개를 점수화해 재정렬
  reorder(candidates, scores, top_n)           : 이미 있는 점수(chunk_id → 점수)로 재정렬 (점수 재사용 평가)
  두 함수 모두 같은 reorder 규칙을 써서, 같은 점수면 결과가 반드시 같다.

순서 규칙
- Dense 순위 1..top_n만 재정렬하고, top_n 밖(Dense 순위 > top_n) 후보는 원래 순서 그대로 뒤에 붙는다.
  재정렬이 N 밖 문서를 끌어올리지 않으며, Top-K 확보율(@N 이상)은 재정렬 전과 같다.
- 정렬 키: rerank_score 내림차순, 같으면 dense_rank 오름차순(결정적).
- 결과 항목에는 dense_rank, dense_score, rerank_score(top_n 밖은 None)와 새 rank를 남긴다. "score"는 Dense 점수 그대로 둔다.

passage 입력: chunk.embed_input(row, index_run의 embed_input_mode). 임베딩 입력과 같은 문자열(제목·섹션 머리말,
표 조각의 context_prefix 포함)을 써서 Dense 단계와 Reranker 단계가 같은 정보를 보게 한다(docs/retrieval_guide.md 15절).
"""
from __future__ import annotations

import time
from typing import Callable, Protocol


class Reranker(Protocol):
    def score(self, query: str, passages: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    """sentence_transformers.CrossEncoder 래퍼. import와 모델 로드는 처음 score()를 부를 때만 한다(지연 로드).

    객체 생성만으로는 torch·sentence_transformers를 import하지 않고 다운로드도 일어나지 않는다.
    오프라인 실행: HF_HUB_OFFLINE=1 + 로컬 캐시, 또는 model에 로컬 폴더 경로를 준다.
    """

    def __init__(self, model: str = "BAAI/bge-reranker-v2-m3", max_length: int = 1024, batch_size: int = 16,
                 device: str | None = None, revision: str | None = None, dtype: str | None = None,
                 local_files_only: bool = False):
        self.model_name, self.max_length, self.batch_size = model, max_length, batch_size
        self.device, self.revision, self.dtype = device, revision, dtype
        self.local_files_only = local_files_only
        self._model = None
        self.load_seconds: float | None = None

    @property
    def loaded(self) -> bool:
        return self._model is not None

    def load(self):
        if self._model is None:
            t0 = time.perf_counter()
            from sentence_transformers import CrossEncoder
            m = CrossEncoder(self.model_name, max_length=self.max_length, device=self.device, revision=self.revision,
                             local_files_only=self.local_files_only)
            if self.dtype in ("float16", "bfloat16"):
                import torch
                dt = getattr(torch, self.dtype)
                target = m if isinstance(m, torch.nn.Module) else m.model   # sentence-transformers 버전별 구조 차이
                target.to(dt)
            self._model = m
            self.load_seconds = time.perf_counter() - t0
        return self._model

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not passages:
            return []
        m = self.load()
        s = m.predict([(query, p) for p in passages], batch_size=self.batch_size, show_progress_bar=False,
                      convert_to_numpy=True)
        return [float(x) for x in s]

    def describe(self) -> dict:
        """실행 기록용 설정. 모델이 로드된 뒤에는 실제 장치·버전도 남긴다."""
        from .embed import hf_cache_revision
        d = {"model": self.model_name, "requested_revision": self.revision, "local_files_only": self.local_files_only,
             "hf_cache_refs": hf_cache_revision(self.model_name), "max_length": self.max_length,
             "batch_size": self.batch_size, "requested_device": self.device, "dtype": self.dtype or "float32",
             "load_seconds": None if self.load_seconds is None else round(self.load_seconds, 2)}
        if self._model is not None:
            import sentence_transformers
            import torch
            import transformers
            d["device"] = str(getattr(self._model, "device", self.device))
            d["activation_fn"] = type(getattr(self._model, "activation_fn", None)).__name__
            d["versions"] = {"sentence_transformers": sentence_transformers.__version__,
                             "transformers": transformers.__version__, "torch": torch.__version__,
                             "cuda": torch.version.cuda}
        return d


def reorder(candidates: list[dict], scores: dict[str, float], top_n: int) -> list[dict]:
    """candidates: Dense 순위 순서(각 항목에 rank, score, chunk_id). scores: chunk_id → rerank 점수.

    Dense 상위 top_n개만 점수로 다시 정렬하고 나머지는 Dense 순서로 뒤에 붙인 새 목록을 돌려준다(입력은 바꾸지 않음).
    상위 top_n 안에 점수가 없는 후보가 있으면 오류(점수 파일과 후보가 어긋난 것).
    """
    if top_n <= 0:
        raise ValueError("top_n은 1 이상")
    head, tail = candidates[:top_n], candidates[top_n:]
    missing = [c["chunk_id"] for c in head if c["chunk_id"] not in scores]
    if missing:
        raise KeyError(f"rerank 점수가 없는 후보: {missing[:5]}")
    head = sorted(head, key=lambda c: (-scores[c["chunk_id"]], c["rank"]))
    out = []
    for i, c in enumerate(head + tail):
        out.append({**c, "rank": i + 1, "dense_rank": c["rank"], "dense_score": c["score"],
                    "rerank_score": scores[c["chunk_id"]] if i < len(head) else None})
    return out


def rerank(query: str, candidates: list[dict], reranker: Reranker, top_n: int,
           passage_of: Callable[[dict], str] = lambda c: c["passage"]) -> list[dict]:
    """모델로 Dense 상위 top_n개를 점수화해 재정렬. passage_of: 후보 → Reranker 입력 문자열."""
    head = candidates[:top_n]
    s = reranker.score(query, [passage_of(c) for c in head])
    return reorder(candidates, {c["chunk_id"]: x for c, x in zip(head, s)}, top_n)


def rerank_settings(persona_id: str, overrides: dict | None = None) -> dict:
    """config/personas.json의 공통 기본값 defaults.rerank ← 투자자별 rerank ← 명령행 값(None 제외) 순으로 덮어쓴다.
    설정에 enabled 키가 없으면 false(재정렬 없음). 현재 defaults는 enabled=true·top_n=30(잠정, 결정 020).
    revision이 비어 있고 모델이 config/active_versions.json의 reranker와 같으면 그 고정 커밋·local_files_only를 채운다(결정 024)."""
    from .active import pinned_model
    from .personas import defaults, persona
    cfg = {**defaults().get("rerank", {}), **persona(persona_id).get("rerank", {})}
    cfg.update({k: v for k, v in (overrides or {}).items() if v is not None})
    cfg.setdefault("enabled", False)
    if not cfg.get("revision") and cfg.get("model"):
        pin = pinned_model(cfg["model"], "reranker")
        cfg["revision"] = pin["revision"]
        cfg.setdefault("local_files_only", pin["local_files_only"])
    return cfg


# ---------- 명령행 공통 (search.py · evaluate.py) ----------
def add_rerank_args(ap, multi_top_n: bool) -> None:
    g = ap.add_argument_group("rerank (config/personas.json rerank.enabled=true면 인자 없이 켜짐 · --no-rerank면 Dense만)")
    g.add_argument("--no-rerank", action="store_true",
                   help="설정과 무관하게 재정렬을 끄고 Dense 결과만 사용(평가 기준선 재현 등). 다른 rerank 옵션과 함께 쓸 수 없음")
    g.add_argument("--rerank-model", default=None, help="CrossEncoder 모델 이름 또는 로컬 폴더. 주면 재정렬을 켠다")
    g.add_argument("--rerank-top-n", type=int, default=None, nargs="+" if multi_top_n else None,
                   help="Dense 상위 몇 개를 재정렬할지" + (" (여러 값 가능: 값마다 실행 기록 하나)" if multi_top_n else ""))
    g.add_argument("--rerank-max-length", type=int, default=None, help="(질문, passage) 쌍 최대 토큰 수")
    g.add_argument("--rerank-batch-size", type=int, default=None)
    g.add_argument("--rerank-device", default=None, help="cpu, cuda 등. 생략하면 sentence-transformers가 고름")
    g.add_argument("--rerank-revision", default=None)


def reranker_from_args(ap, args, scores_given: bool = False):
    """(CrossEncoderReranker 또는 None, 병합된 설정). 재정렬 켜짐 = --rerank-model 또는 설정 enabled=true,
    단 --no-rerank면 항상 꺼짐(cfg["enabled"]=False로 돌려줌). scores_given(평가의 --rerank-scores)이면 모델을 만들지 않는다."""
    top_n = args.rerank_top_n
    if getattr(args, "no_rerank", False):
        given = [o for o, v in (("--rerank-model", args.rerank_model), ("--rerank-top-n", top_n),
                                ("--rerank-max-length", args.rerank_max_length), ("--rerank-scores", scores_given or None))
                 if v is not None]
        if given:
            ap.error(f"--no-rerank는 {', '.join(given)}와 함께 쓸 수 없습니다")
        return None, {**rerank_settings(args.persona), "enabled": False}
    cfg = rerank_settings(args.persona, {"model": args.rerank_model, "max_length": args.rerank_max_length,
                                         "batch_size": args.rerank_batch_size, "revision": args.rerank_revision,
                                         "top_n": top_n if not isinstance(top_n, list) else None})
    if isinstance(top_n, list):
        cfg["top_n_list"] = top_n
    active = args.rerank_model is not None or bool(cfg.get("enabled"))
    if scores_given:
        if args.rerank_model is not None:
            ap.error("--rerank-scores와 --rerank-model은 함께 쓸 수 없습니다")
        return None, cfg
    if not active:
        if top_n is not None or args.rerank_max_length is not None:
            ap.error("--rerank-top-n/--rerank-max-length는 --rerank-model(또는 평가의 --rerank-scores)과 함께 써야 합니다")
        return None, cfg
    return CrossEncoderReranker(cfg["model"], max_length=cfg["max_length"], batch_size=cfg["batch_size"],
                                device=args.rerank_device, revision=cfg.get("revision"),
                                local_files_only=bool(cfg.get("local_files_only"))), cfg


def load_scores(path) -> dict[str, dict[str, float]]:
    """scores.jsonl(qid, chunk_id, rerank_score) → {qid: {chunk_id: score}}."""
    import json
    from pathlib import Path
    out: dict[str, dict[str, float]] = {}
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                out.setdefault(r["qid"], {})[r["chunk_id"]] = float(r["rerank_score"])
    return out
