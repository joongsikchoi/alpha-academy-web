"""투자자(persona) 설정 읽기: config/personas.json.

투자자마다 달라지는 값(주 화자, 이름, manifest 위치, 검색 덮어쓰기, attribution 규칙)만 설정으로 두고,
수집·추출·Chunking·검색 코드는 공통으로 쓴다.

병합 규칙(2026-12-02 공통화): defaults.<항목> 위에 투자자 항목의 같은 이름 dict를 키 단위로 덮어쓴다.
  rerank    → rerank.rerank_settings
  retrieval → retrieval_settings (필터 모드, 연도 필터, 연도 지목 정규식)
  context   → context_settings (Context Builder 길이 예산 등, 임시값)
"""
from __future__ import annotations

import json
from functools import lru_cache

from .sources import ROOT

CONFIG = ROOT / "config" / "personas.json"
DEFAULT_PERSONA = "buffett"     # 명령행 --persona 기본값과 같음


@lru_cache(maxsize=1)
def _load_all() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _load() -> dict:
    return _load_all()["personas"]


def defaults() -> dict:
    """모든 투자자에 공통인 기본 설정(예: rerank). 투자자 항목에 같은 키가 있으면 그쪽이 우선한다."""
    return _load_all().get("defaults", {})


def persona(persona_id: str) -> dict:
    p = _load().get(persona_id)
    if p is None:
        raise KeyError(f"config/personas.json에 없는 투자자: {persona_id}")
    return {"persona_id": persona_id, **p}


def all_personas(enabled_only: bool = False) -> list[str]:
    return [k for k, v in _load().items() if v.get("enabled") or not enabled_only]


def resolve(persona_cfg: dict | None) -> dict:
    """부분 설정(dict)을 설정 파일의 투자자 항목으로 채운다. 넘긴 값이 우선한다.

    persona_id가 없는 부분 설정(예: 테스트의 {"primary_speaker": "buffett"})은 기본 투자자(buffett) 항목으로 채운다
    — 공통화 이전 호출과 결과를 같게 하기 위함."""
    cfg = persona_cfg or {}
    pid = cfg.get("persona_id") or DEFAULT_PERSONA
    try:
        base = persona(pid)
    except KeyError:
        base = {"persona_id": pid}
    return {**base, **cfg}


def _merged(section: str, persona_cfg: dict | None) -> dict:
    full = resolve(persona_cfg)
    return {**defaults().get(section, {}), **(full.get(section) or {})}


def retrieval_settings(persona_cfg: dict | None) -> dict:
    """defaults.retrieval ← 투자자 retrieval. 키: filter_mode, year_filter, year_doc_patterns, speaker_q_min_known_speakers."""
    return _merged("retrieval", persona_cfg)


def context_settings(persona_cfg: dict | None, overrides: dict | None = None) -> dict:
    """defaults.context ← 투자자 context ← overrides(None 제외)."""
    cfg = _merged("context", persona_cfg)
    cfg.update({k: v for k, v in (overrides or {}).items() if v is not None})
    return cfg


def derive_attribution(speaker: str | None, persona_cfg: dict | None, doc_attribution: str | None = None) -> str:
    """블록·Chunk의 speaker → attribution (스키마 1.1, 결정 021). 규칙은 defaults.attribution.note 참고.

    한계: speaker는 블록 단위라 블록 안의 짧은 인용(버핏 글 속 그레이엄 문장 등)은 구분하지 못한다."""
    full = resolve(persona_cfg)
    rules = defaults().get("attribution", {})
    if speaker and speaker == full.get("primary_speaker"):
        return "self"
    roles = rules.get("role_speakers", {})
    if speaker in roles:
        return roles[speaker]
    if speaker and speaker in (full.get("institution_speakers") or []):
        return "institution"
    if speaker and speaker in (full.get("known_speakers") or []):
        return "other_person"
    return doc_attribution or rules.get("fallback", "unknown")
