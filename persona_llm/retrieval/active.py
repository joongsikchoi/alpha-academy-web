"""활성 버전(config/active_versions.json) 읽기와 검증 — 결정 024.

서비스 경로(search·Context Builder·RagService)는 투자자별 인덱스를 이 파일로만 정한다.
'가장 최근 폴더'(index.latest_run)로 대체하지 않으며, 지정 버전이 없거나 기록과 다르면 ActiveVersionError를 낸다.
실험·평가는 --index-run으로 다른 버전을 명시할 수 있다(resolve_index_dir). 명시하지 않으면 활성 버전.

검증 항목(active_index_dir): 폴더 존재, index_run.json의 chunk_run_id, embeddings.npy·rows.jsonl sha256, rows.jsonl 행 수.
모델: models.embedding/reranker의 revision과 local_files_only(오프라인 캐시의 고정 커밋만 사용).
"""
from __future__ import annotations

import json
from pathlib import Path

from .errors import ActiveVersionError
from .sources import DATA, ROOT

ACTIVE_PATH = ROOT / "config" / "active_versions.json"


def _sha256(p: Path) -> str:
    from .sources import sha256_file          # C8: 파일 해시 함수 하나로
    return sha256_file(p)


def load_active(path: Path | None = None) -> dict:
    p = Path(path) if path else ACTIVE_PATH
    if not p.exists():
        raise ActiveVersionError(f"활성 버전 파일이 없음: {p.name}", code="ACTIVE_CONFIG_MISSING")
    return json.loads(p.read_text(encoding="utf-8"))


def active_entry(persona_id: str, active: dict | None = None) -> dict:
    a = active if active is not None else load_active()
    e = (a.get("personas") or {}).get(persona_id)
    if not e or not e.get("index_run") or not e.get("chunk_run"):
        raise ActiveVersionError(f"활성 버전이 지정되지 않은 투자자: {persona_id} (최신 버전으로 대체하지 않음)",
                                 code="ACTIVE_VERSION_MISSING", persona_id=persona_id)
    return e


def verify_index_dir(d: Path, entry: dict, persona_id: str) -> dict:
    """index 폴더가 활성 버전 기록과 같은지 확인. 다르면 ActiveVersionError(INDEX_MISMATCH)."""
    if not (d / "index_run.json").exists():
        raise ActiveVersionError(f"활성 인덱스 폴더가 없음: {persona_id}/{entry['index_run']}",
                                 code="INDEX_NOT_FOUND", persona_id=persona_id, index_run=entry["index_run"])
    ir = json.loads((d / "index_run.json").read_text(encoding="utf-8"))
    probs = []
    if ir.get("index_run_id") != entry["index_run"]:
        probs.append(f"index_run_id {ir.get('index_run_id')} ≠ {entry['index_run']}")
    if ir.get("chunk_run_id") != entry["chunk_run"]:
        probs.append(f"chunk_run {ir.get('chunk_run_id')} ≠ {entry['chunk_run']}")
    if entry.get("embeddings_npy_sha256") and _sha256(d / "embeddings.npy") != entry["embeddings_npy_sha256"]:
        probs.append("embeddings.npy sha256 다름")
    if entry.get("rows_jsonl_sha256") and _sha256(d / "rows.jsonl") != entry["rows_jsonl_sha256"]:
        probs.append("rows.jsonl sha256 다름")
    if entry.get("n_rows") is not None:
        with (d / "rows.jsonl").open(encoding="utf-8") as f:
            n = sum(1 for line in f if line.strip())
        if n != entry["n_rows"]:
            probs.append(f"행 수 {n} ≠ {entry['n_rows']}")
    if probs:
        raise ActiveVersionError(f"활성 인덱스가 기록과 다름({persona_id}): " + "; ".join(probs),
                                 code="INDEX_MISMATCH", persona_id=persona_id, problems=probs)
    return ir


def active_index_dir(persona_id: str, active: dict | None = None, verify: bool = True,
                     index_root: Path | None = None) -> Path:
    """index_root: 인덱스 상위 폴더(기본 data/index). 테스트에서 임시 폴더를 쓸 때만 바꾼다."""
    e = active_entry(persona_id, active)
    d = (Path(index_root) if index_root else DATA / "index") / persona_id / e["index_run"]
    if verify:
        verify_index_dir(d, e, persona_id)
    elif not d.exists():
        raise ActiveVersionError(f"활성 인덱스 폴더가 없음: {persona_id}/{e['index_run']}", code="INDEX_NOT_FOUND")
    return d


def active_chunk_dir(persona_id: str, active: dict | None = None) -> Path:
    e = active_entry(persona_id, active)
    d = DATA / "chunks" / persona_id / e["chunk_run"]
    if not d.exists():
        raise ActiveVersionError(f"활성 Chunk 폴더가 없음: {persona_id}/{e['chunk_run']}", code="INDEX_NOT_FOUND")
    return d


def resolve_index_dir(persona_id: str, index_run: str | None = None) -> Path:
    """실험·평가 경로: index_run을 명시하면 그 폴더(존재만 확인), 없으면 활성 버전(검증 포함)."""
    if index_run:
        d = DATA / "index" / persona_id / index_run
        if not d.exists():
            raise ActiveVersionError(f"인덱스 폴더가 없음: {persona_id}/{index_run}", code="INDEX_NOT_FOUND")
        return d
    return active_index_dir(persona_id)


def model_spec(kind: str, active: dict | None = None) -> dict:
    """kind: embedding | reranker → {name, revision, local_files_only}."""
    a = active if active is not None else load_active()
    m = (a.get("models") or {}).get(kind)
    if not m or not m.get("revision"):
        raise ActiveVersionError(f"모델 revision이 고정되지 않음: {kind}", code="ACTIVE_VERSION_MISSING")
    return {"name": m["name"], "revision": m["revision"], "local_files_only": bool(m.get("local_files_only", True))}


def pinned_model(model_name: str, kind: str) -> dict:
    """model_name이 활성 설정의 kind 모델과 같으면 그 고정값, 다르면(로컬 폴더 등) 고정 없음."""
    try:
        m = model_spec(kind)
    except ActiveVersionError:
        return {"revision": None, "local_files_only": False}
    if m["name"] != model_name:
        return {"revision": None, "local_files_only": False}
    return {"revision": m["revision"], "local_files_only": m["local_files_only"]}


def check_index_embedder(index_run: dict, revision: str | None) -> None:
    """인덱스를 만든 임베딩 모델 커밋(index_run.json hf_cache_refs.main)과 질문 임베딩에 쓸 고정 커밋이 같은지."""
    if not revision:
        return
    built = (index_run.get("embedder", {}).get("hf_cache_refs") or {}).get("main")
    req = index_run.get("embedder", {}).get("requested_revision")
    built = req or built
    if built and built != revision:
        raise ActiveVersionError(f"인덱스 임베딩 모델 커밋 {built[:8]} ≠ 고정 커밋 {revision[:8]}",
                                 code="MODEL_REVISION_MISMATCH", index_run=index_run.get("index_run_id"))
