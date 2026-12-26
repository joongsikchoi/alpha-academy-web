"""검색 메타데이터 필터.

원칙: 필터 조건은 **질문 문장과 투자자 설정에서만** 만든다. 평가 정답(gold)의 doc_id·연도·화자는 절대 쓰지 않는다
(정답을 미리 보고 후보를 좁히면 평가가 무의미해짐). 서비스에서도 사용자가 고른 투자자와 질문 문장만 알 수 있다.

필터 종류
- persona  : 투자자. Chunk의 persona_id (투자자별 인덱스를 쓰면 자연히 적용됨)
- years    : 질문이 '특정 연도의 서한'을 가리킬 때만(예: '1988년 주주서한', 'the 1988 letter') 그 연도의 문서로 제한.
             '1992년과 2023년 사이'처럼 서한을 지목하지 않은 연도는 쓰지 않는다(보수적).
             연도 + 문서 유형 단어(서한/편지/letter) 정규식은 투자자 설정 retrieval.year_doc_patterns(2026-12-02 공통화,
             버핏 값은 이전 상수와 같음). 패턴이 없거나 retrieval.year_filter=false인 투자자는 연도 조건을 만들지 않는다.
- speakers : 투자자 본인 발언만 (primary_speaker). 다른 화자(예: 멍거)의 글을 빼고 싶을 때.
             'speaker'·'year+speaker' 모드는 모든 질문에 적용한다(기존 동작).
             'speaker_q'·'year+speaker_q' 모드(2026-12-02 후보, 기본값 아님)는 질문이 투자자 본인의 견해·판단·설명을
             물을 때만 적용한다(asks_own_view). 가이드 3.3: 견해 질문의 근거는 그 인물의 말이어야 하고, 사실 질문은 화자 무관.
"""
from __future__ import annotations

import re
from functools import lru_cache

import numpy as np

from .personas import resolve, retrieval_settings

FILTER_MODES = ("none", "year", "speaker", "year+speaker", "speaker_q", "year+speaker_q")


@lru_cache(maxsize=32)
def _year_patterns(ko: str | None, en: str | None) -> tuple:
    return (re.compile(ko) if ko else None, re.compile(en, re.I) if en else None)


def letter_years(question: str, persona_cfg: dict | None = None) -> list[int]:
    """질문이 지목한 '연도의 문서'(버핏: 주주서한)의 연도. 패턴은 투자자 설정 retrieval.year_doc_patterns.
    persona_cfg를 생략하면 기본 투자자(buffett) 설정을 쓴다(공통화 이전 호출과 같은 결과)."""
    pats = retrieval_settings(persona_cfg).get("year_doc_patterns") or {}
    ko, en = _year_patterns(pats.get("ko"), pats.get("en"))
    ys = [int(m.group(1)) for m in ko.finditer(question)] if ko else []
    for m in (en.finditer(question) if en else ()):
        ys.append(int(next(g for g in m.groups() if g)))
    return sorted(set(ys))


# 견해·판단·설명을 묻는 표현 (언어별 공통, 투자자와 무관)
_VIEW_KO = re.compile(r"견해|시각|태도|입장|생각|평가|설명|말했|말하|말한|보나요|보는|보지\s*않|보았|봤|지적|표현|기대|비판|"
                      r"고집|원칙|회고|꺼린|꺼리|선호|구분|들었|(?:다|라)고\s*했")
_VIEW_EN = re.compile(r"\b(?:say|said|says|describe[sd]?|view(?:s|ed)?|think|thinks|thought|mean|means|follow|follows|insist|"
                      r"insists|avoid|avoids|distinguish|distinguishes|attitude|opinion|believe[sd]?|explain(?:s|ed)?|"
                      r"criticiz\w*|consider(?:s|ed)?|wish|prefer(?:s|red)?|regard(?:s|ed)?|stance|position)\b", re.I)
# 투자자 본인 견해가 아닌 질문 표시: '버핏 외에 누가', 'Besides Buffett', 'According to the letter'
_EXCLUDE = re.compile(r"외에|말고|\bbesides\b|\bother than\b|\baccording to\b", re.I)


def asks_own_view(question: str, persona_cfg: dict) -> bool:
    """질문이 투자자 본인의 견해·판단·설명을 묻는가 (질문 문장과 투자자 설정만 사용, 정답 정보 미사용).

    적용: 투자자 이름이 주어·소유격(한국어 '버핏은/이/의', 영어 'Buffett'·"Buffett's")으로 나오고, 견해 표현이 있을 때.
    제외: 다른 화자 이름(persona_cfg['other_speaker_aliases'], 예: 멍거·찰리)이 나올 때 — '버핏과 멍거'처럼 함께 묻는 경우 포함,
          '버핏 외에 누가'·'according to' 같은 사실 질문 표시가 있을 때, 투자자 이름이 없을 때('버크셔는 …' 회사 차원 사실 포함).
    """
    others = [a for al in (persona_cfg.get("other_speaker_aliases") or {}).values() for a in al]
    if any(re.search(rf"(?<![A-Za-z]){re.escape(a)}(?![a-z])", question, re.I) for a in others):
        return False
    if _EXCLUDE.search(question):
        return False
    ko = any(re.search(rf"{re.escape(a)}\s*(?:은|는|이|가|의)", question) for a in persona_cfg.get("name_aliases_ko", []))
    en = any(re.search(rf"\b{re.escape(a)}(?:'s|’s)?\b", question) for a in persona_cfg.get("name_aliases_en", []))
    return (ko and bool(_VIEW_KO.search(question))) or (en and bool(_VIEW_EN.search(question)))


def infer_filters(question: str, mode: str, persona_cfg: dict) -> dict:
    """질문 문장 + 투자자 설정 → 필터 조건. 조건이 없으면 빈 dict."""
    if mode not in FILTER_MODES:
        raise ValueError(f"알 수 없는 필터 모드: {mode}")
    f: dict = {}
    rs = retrieval_settings(persona_cfg)
    if mode in ("year", "year+speaker", "year+speaker_q") and rs.get("year_filter", True):
        ys = letter_years(question, persona_cfg)
        if ys:
            f["fiscal_years"] = ys
    if mode in ("speaker", "year+speaker"):
        f["speakers"] = [persona_cfg["primary_speaker"]]
    if mode in ("speaker_q", "year+speaker_q") and _multi_speaker(persona_cfg, rs) \
            and asks_own_view(question, persona_cfg):
        f["speakers"] = [persona_cfg["primary_speaker"]]
    return f


def _multi_speaker(persona_cfg: dict, rs: dict) -> bool:
    """speaker_q는 알려진 화자가 2명 이상인 투자자에서만 적용(1명이면 거를 대상이 없음).
    부분 설정에 known_speakers가 없으면 설정 파일의 투자자 항목에서 채운다(personas.resolve)."""
    known = resolve(persona_cfg).get("known_speakers") or []
    return len(known) >= rs.get("speaker_q_min_known_speakers", 2)


def build_mask(rows: list[dict], f: dict) -> np.ndarray | None:
    """조건을 만족하는 행 True. 조건이 없으면 None(전체)."""
    if not f:
        return None
    m = np.ones(len(rows), dtype=bool)
    if "persona_ids" in f:
        m &= np.array([r.get("persona_id") in f["persona_ids"] for r in rows])
    if "fiscal_years" in f:
        m &= np.array([r.get("fiscal_year") in f["fiscal_years"] for r in rows])
    if "speakers" in f:
        m &= np.array([r.get("speaker") in f["speakers"] for r in rows])
    if "doc_types" in f:
        m &= np.array([r.get("doc_type") in f["doc_types"] for r in rows])
    return m
