"""실행 환경 확인과 소량 임베딩 속도·메모리 측정.

사용법 (persona_llm 폴더에서)
  python -m retrieval.bench                 # 환경 정보 + 모델 로드 + 텍스트 32개 임베딩
  python -m retrieval.bench --n 64 --batch 8

출력: 화면 + data/logs/retrieval/bench_{시각}.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def rss_mb() -> float | None:
    try:
        import psutil
        return psutil.Process(os.getpid()).memory_info().rss / 2**20
    except ImportError:
        return None


def env_info() -> dict:
    info = {"python": platform.python_version(), "platform": platform.platform(),
            "processor": platform.processor(), "cpu_count": os.cpu_count()}
    try:
        import psutil
        info["ram_total_gb"] = round(psutil.virtual_memory().total / 2**30, 1)
        info["ram_available_gb"] = round(psutil.virtual_memory().available / 2**30, 1)
    except ImportError:
        pass
    try:
        import torch
        info["torch"] = torch.__version__
        info["torch_threads"] = torch.get_num_threads()
        info["cuda_available"] = torch.cuda.is_available()
        if torch.cuda.is_available():
            info["gpu"] = torch.cuda.get_device_name(0)
    except ImportError:
        info["torch"] = None
    for mod in ("sentence_transformers", "transformers", "numpy", "huggingface_hub", "tokenizers"):
        try:
            info[mod] = __import__(mod).__version__
        except ImportError:
            info[mod] = None
    return info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="BAAI/bge-m3")
    ap.add_argument("--n", type=int, default=32)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--chars", type=int, default=1500)
    args = ap.parse_args(argv)

    result = {"env": env_info(), "args": vars(args)}
    print(json.dumps(result["env"], ensure_ascii=False, indent=2))
    from sentence_transformers import SentenceTransformer
    m0 = rss_mb()
    t0 = time.perf_counter()
    model = SentenceTransformer(args.model, device="cpu")
    load_s = time.perf_counter() - t0
    m1 = rss_mb()
    base = ("This synthetic benchmark sentence measures embedding speed and memory on long English inputs only, "
            "and it does not quote any investor letter or interview. ")   # 2026-12-04 원문 인용 → 합성 문장
    texts = [(f"[{i}] " + base * 20)[: args.chars] for i in range(args.n)]
    tok = model.tokenizer
    n_tokens = [len(tok(t, add_special_tokens=True)["input_ids"]) for t in texts]
    t1 = time.perf_counter()
    emb = model.encode(texts, batch_size=args.batch, normalize_embeddings=True, show_progress_bar=False)
    enc_s = time.perf_counter() - t1
    m2 = rss_mb()
    q = model.encode(["버핏이 장기 보유를 선호하는 이유는?"], normalize_embeddings=True)
    sim = float((emb[:1] @ q.T)[0, 0])
    result.update({
        "model_load_seconds": round(load_s, 1), "encode_seconds": round(enc_s, 2),
        "seconds_per_text": round(enc_s / args.n, 3), "texts": args.n, "tokens_per_text": n_tokens[0],
        "embedding_dim": int(emb.shape[1]), "max_seq_length": model.max_seq_length,
        "rss_mb_before_load": m0, "rss_mb_after_load": m1, "rss_mb_after_encode": m2,
        "sample_cross_lingual_similarity": round(sim, 4),
    })
    print(json.dumps({k: v for k, v in result.items() if k != "env"}, ensure_ascii=False, indent=2))
    out = ROOT / "data" / "logs" / "retrieval" / f"bench_{datetime.now().strftime('%Y%m%dT%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"기록: {out.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
