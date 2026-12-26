"""팀원 RAG(persona_rag_6p, RagService)를 한 번만 띄워 두는 작은 로컬 검색 서버.

왜 따로 띄우나: 팀원 RAG는 torch·sentence-transformers(bge-m3 + bge-reranker-v2-m3)가 필요하고 모델 로드에 수십 초가 걸린다.
챗봇 venv(.venv)에는 torch가 없으므로, RAG 전용 venv(.venv-rag)에서 이 서버를 한 번 띄우고
챗봇 쪽 rag_impl.py가 HTTP로 부른다(질문마다 모델을 다시 읽지 않음).

실행(프로젝트 루트에서, 서버는 하나만):
    .venv-rag/bin/python -X utf8 src/rag_server.py --prepare   # 처음 한 번: bge-m3·reranker 고정 revision 다운로드(약 4.5GB)
    .venv-rag/bin/python -X utf8 src/rag_server.py --warmup    # 서버 띄우기(윈도우는 .venv-rag\\Scripts\\python.exe)
  학과 서버(GPU, RAG 팀원 안내 2026-12-09):
    source ~/persona_rag_env.sh                        # torch가 GPU 라이브러리를 찾게 하고 HF_HOME(모델 위치)을 정함
    CUDA_VISIBLE_DEVICES=0 python3 src/rag_server.py   # 우리 팀은 GPU0만. 다른 환경에서는 CUDA_VISIBLE_DEVICES만 뺌

엔드포인트(127.0.0.1만 열림)
  GET  /health                     → {"ok": true, "personas": [...], "load_s": ...}
  POST /search  {"query", "investor", "as_of"?}
       → {"evidence": [...context_package.evidence...], "as_of": {...}, "timings": {...},
          "prompt_text": 카드 상위 5장 + 원문 3개 발췌(화자·근거 성격 포함), "prompt_items": [...], "prompt_est_tokens": int}
       새 번들(retrieval/prompt_evidence.py의 get_prompt_context)을 쓴다. 이 경로에서는 k·rerank_top_n을 쓰지 않고
       RAG 기본값(원문 3개, 재정렬 후보 30개)을 쓴다. 새 번들이 아니면(get_prompt_context 없음) 예전 get_context로 돌아간다.

환경 변수
  PERSONA_RAG_DIR        팀원 RAG 폴더(전체 경로로; 설정 파일에서는 ~가 풀리지 않음).
                         없으면 <프로젝트>/persona_rag_6p → <프로젝트 상위>/persona_rag_6p → ~/persona_rag_6p 중 처음 있는 곳
  PERSONA_RAG_PORT       포트(기본 8765)
  PERSONA_RAG_HF_HOME    모델 캐시. 없으면 이미 잡힌 HF_HOME(persona_rag_env.sh가 정한 값), 그것도 없으면 홈의 persona_rag_models
  PERSONA_RAG_TOP_N      재정렬 후보 수 기본값(기본 15). 예전 get_context 경로에서만 쓰임
  PERSONA_RAG_RERANK     0이면 재정렬 모델을 올리지 않고 임베딩 순위만 씀(GPU 없는 노트북용: 빠르고 메모리가 적게 들지만 검색 품질은 낮음)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _find_rag_dir() -> Path:
    """PERSONA_RAG_DIR가 있으면 그것, 없으면 후보 중 처음 있는 폴더(모두 없으면 첫 후보: 오류 메시지에 그 경로가 나옴)."""
    if os.environ.get("PERSONA_RAG_DIR"):
        return Path(os.path.expanduser(os.environ["PERSONA_RAG_DIR"])).resolve()
    cands = [HERE.parent / "persona_rag_6p", HERE.parent.parent / "persona_rag_6p", Path.home() / "persona_rag_6p",
             HERE.parent.parent / "persona_llm"]  # 최종 통합 저장소: 같은 저장소의 persona_llm(RAG v0.5)
    return next((c for c in cands if c.is_dir()), cands[0]).resolve()


RAG_DIR = _find_rag_dir()
PORT = int(os.environ.get("PERSONA_RAG_PORT") or 8765)
HF_HOME = os.environ.get("PERSONA_RAG_HF_HOME") or os.environ.get("HF_HOME") or str(Path.home() / "persona_rag_models")
TOP_N = int(os.environ.get("PERSONA_RAG_TOP_N") or 15)
RERANK = os.environ.get("PERSONA_RAG_RERANK", "1") != "0"

os.environ.update(USE_TF="0", USE_TORCH="1", HF_HOME=HF_HOME, TOKENIZERS_PARALLELISM="false")


def prepare():
    """팀원 server_rag_demo.py prepare와 같은 파일만 고정 revision으로 받는다."""
    from huggingface_hub import snapshot_download
    models = json.loads((RAG_DIR / "config" / "active_versions.json").read_text(encoding="utf-8"))["models"]
    for role, weights in [("embedding", "pytorch_model.bin"), ("reranker", "model.safetensors")]:
        spec = models[role]
        print("내려받는 중:", spec["name"], spec["revision"][:8], flush=True)
        snapshot_download(spec["name"], revision=spec["revision"],
                          allow_patterns=["*.json", "*.model", weights, "1_Pooling/*"])
    print("모델 준비 완료:", HF_HOME)


_svc = None
_load_s = None


def load_service():
    global _svc, _load_s
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.chdir(RAG_DIR)                       # 팀원 코드가 config/·data/를 상대 경로로 읽는 곳이 있어 맞춰 둔다
    if str(RAG_DIR) not in sys.path:
        sys.path.insert(0, str(RAG_DIR))
    import torch
    torch.set_num_threads(max(1, (os.cpu_count() or 4) - 1))
    from retrieval.service import RagService
    t0 = time.time()
    _svc = RagService() if RERANK else RagService(reranker_factory=lambda spec, cfg: None)
    _load_s = round(time.time() - t0, 1)
    print(f"RagService 준비 완료({_load_s}s), 폴더: {RAG_DIR}, 투자자: {', '.join(_svc.active['personas'])}, "
          f"get_prompt_context: {'있음' if _prompt_fn() else '없음(예전 번들 — get_context로 검색)'}", flush=True)


def _prompt_fn():
    """새 번들의 get_prompt_context(없으면 None → 예전 get_context 경로)."""
    try:
        from retrieval.prompt_evidence import get_prompt_context
        return get_prompt_context
    except ImportError:
        return None


class _DenseOnly:
    """get_prompt_context에는 재정렬 끄기 인자가 없어, get_context 옵션에 rerank=False를 얹어 넘긴다."""

    def __init__(self, svc):
        self._svc = svc

    def __getattr__(self, name):
        return getattr(self._svc, name)

    def get_context(self, question, persona_id, mode="general", options=None):
        return self._svc.get_context(question, persona_id, mode, {**(options or {}), "rerank": False})


def do_search(req: dict) -> dict:
    from retrieval.errors import RagServiceError
    q = str(req.get("query") or "")[:1000]
    pid = str(req.get("investor") or "").strip().lower()
    as_of = str(req["as_of"])[:10] if req.get("as_of") else None
    rerank = RERANK and bool(req.get("rerank", True))
    gpc = _prompt_fn()
    if gpc is not None:  # 새 번들: 검색 한 번으로 evidence와 prompt_text를 함께 받는다
        try:
            r = gpc(_svc if rerank else _DenseOnly(_svc), q, pid, as_of=as_of)
        except RagServiceError as e:
            return {"error": e.to_dict()}
        cp = r["context_package"]
        return {"evidence": cp["evidence"], "as_of": r["as_of"], "coverage": cp.get("coverage"),
                "retrieval_confidence": cp.get("retrieval_confidence"), "timings": r["timings"],
                "prompt_text": r["text"], "prompt_est_tokens": r["est_tokens"],
                "prompt_items": [{k: i.get(k) for k in ("evidence_id", "kind", "card_id", "doc_id", "basis")}
                                 for i in r["prompt_evidence"]["items"]]}
    k = max(1, min(int(req.get("k") or 5), 10))
    opts = {"k": k, "rerank": rerank, "rerank_top_n": int(req.get("rerank_top_n") or TOP_N)}
    if as_of:
        opts["as_of"] = as_of
    try:
        out = _svc.get_context(q, pid, options=opts)
    except RagServiceError as e:
        return {"error": e.to_dict()}
    return {"evidence": out["context_package"]["evidence"], "as_of": out.get("as_of"),
            "coverage": out["context_package"].get("coverage"),
            "retrieval_confidence": out["context_package"].get("retrieval_confidence"),
            "timings": out["timings"]}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict):
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"ok": _svc is not None, "personas": list(_svc.active["personas"]) if _svc else [],
                                    "load_s": _load_s, "rag_dir": str(RAG_DIR), "top_n": TOP_N, "rerank": RERANK,
                                    "prompt_context": _prompt_fn() is not None if _svc else None})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/search":
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            t0 = time.time()
            res = do_search(req)
            print(f"[{time.strftime('%H:%M:%S')}] {req.get('investor')} as_of={req.get('as_of')} "
                  f"{len(res.get('evidence', []))}건{' +prompt' if res.get('prompt_text') else ''} {time.time() - t0:.1f}s :: {str(req.get('query'))[:60]}", flush=True)
            self._send(200, res)
        except Exception as e:  # noqa: BLE001
            self._send(500, {"error": {"code": type(e).__name__, "message": str(e)[:300]}})

    def log_message(self, *a):  # 기본 접근 로그는 끔(위에서 한 줄씩 직접 찍음)
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prepare", action="store_true", help="모델만 내려받고 끝냄")
    ap.add_argument("--warmup", action="store_true", help="시작 때 투자자 인덱스를 모두 미리 읽음")
    a = ap.parse_args()
    if a.prepare:
        return prepare()
    load_service()
    if a.warmup:
        for pid in _svc.active["personas"]:
            do_search({"query": "투자 원칙", "investor": pid, "k": 1, "rerank": False})
        print("인덱스 미리 읽기 완료", flush=True)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"RAG 서버 http://127.0.0.1:{PORT}  (Ctrl+C로 종료)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
