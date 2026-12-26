"""2차 자료·팀 조사 등록부 data/manifest/secondary_sources.json 작성 (결정 028).

입력: 팀 조사 docx 6개(data/raw/team_research/)의 출처 목록(기존 4개 8절, 데니스·애스니스 11절). 자료 성격(source_type·content_kind)과
원 저자·원 날짜·재게시처는 아래 CLASSIFY 표에 사람이 적은 값(출처 제목·주소로 판단, 원문은 열어 보지 않음 → original_verified=null,
content_checked_at=null). 이용 조건은 전부 not_reviewed. 이미 등록부가 있으면 사람이 채운 확인 필드는 보존한다.

  python -m knowledge.build_registry            # 검증 후 쓰기(오류 있으면 쓰지 않음)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from knowledge import team_research as T  # noqa: E402
from knowledge.schema import REGISTRY_PATH, validate_registry  # noqa: E402
from retrieval.sources import sha256_file  # noqa: E402

PERSONAS = ("buffett", "dalio", "burry", "wood", "dennis", "asness")
TEAM_DATE = {"buffett": "2026-11-19", "dalio": "2026-11-21", "burry": "2026-11-21", "wood": "2026-11-20",
             "dennis": "2026-11-23", "asness": "2026-11-23"}
TEAM_NAME = {"buffett": "워런 버핏", "dalio": "레이 달리오", "burry": "마이클 버리", "wood": "캐시 우드",
             "dennis": "리처드 데니스", "asness": "클리프 애스니스"}
# 2026-12-05: 데니스·애스니스 조사 문서(04·05, 새 양식)는 출처 목록이 11절이고 칸이 [번호, 제목 <주소>, 팀 표기, 확인일]
SOURCE_SECTION = {"dennis": "11", "asness": "11"}

# (persona, 번호) → (source_type, content_kind, original_author, original_date, republisher, primary_doc_id)
# None = 모름. 날짜는 제목·주소에 적힌 값만(확인 전).
OWN, INST, FIL, REP, REF, ANA, DAT = ("investor_own_words", "institution_publication", "regulatory_filing", "reporting",
                                      "reference_work", "analysis", "data_record")
CLASSIFY = {
    # 버핏
    ("buffett", 1): ("news", REP, "CNBC", None, None, None),
    ("buffett", 2): ("official_web", INST, "Berkshire Hathaway", "2026-09", None, None),
    ("buffett", 3): ("video", OWN, "Warren Buffett (CNBC 영상)", "2013-05-04", "CNBC", None),
    ("buffett", 4): ("video", OWN, "Warren Buffett (CNBC 발언 편집)", "2018-06-26", "CNBC", None),
    ("buffett", 5): ("other", REP, "Bill Gates", None, None, None),
    ("buffett", 6): ("other", REP, "Bill Gates", "2017", None, None),
    ("buffett", 7): ("news", REP, "Fortune", "2015-02-25", None, None),
    ("buffett", 8): ("news", REP, "Washington Post", "2017-08-04", None, None),
    ("buffett", 9): ("official_web", OWN, "Warren Buffett", "1989", None, "buffett_letter_1988"),
    ("buffett", 10): ("official_web", OWN, "Warren Buffett", "1990", None, "buffett_letter_1989"),
    ("buffett", 11): ("official_web", OWN, "Warren Buffett", "1996", None, "buffett_letter_1995"),
    ("buffett", 12): ("official_web", OWN, "Warren Buffett", "2015-02-28", None, "buffett_letter_2014"),
    ("buffett", 13): ("official_web", INST, "Berkshire Hathaway", "2008", None, None),
    ("buffett", 14): ("official_web", OWN, "Warren Buffett", "2012", None, "buffett_letter_2011"),
    ("buffett", 15): ("official_web", OWN, "Warren Buffett", "2021", None, "buffett_letter_2020"),
    ("buffett", 16): ("official_web", OWN, "Warren Buffett", "2024-02-24", None, "buffett_letter_2023"),
    ("buffett", 17): ("official_web", OWN, "Warren Buffett", "2025", None, "buffett_letter_2024"),
    ("buffett", 18): ("video", OWN, "CNBC (버핏 영상 아카이브)", None, "CNBC", None),
    ("buffett", 19): ("official_web", OWN, "Warren Buffett", None, "The Giving Pledge", None),
    ("buffett", 20): ("official_web", OWN, "Warren Buffett", "2008", None, "buffett_letter_2007"),
    ("buffett", 21): ("news", REP, "Washington Post", "2007-05-06", None, None),
    ("buffett", 22): ("news", REP, "Fortune", "2013-05-03", None, None),
    # 달리오
    ("dalio", 1): ("encyclopedia", REF, "Wikipedia", None, None, None),
    ("dalio", 2): ("official_web", INST, "Bridgewater Associates", None, None, None),
    ("dalio", 3): ("official_web", OWN, "Ray Dalio", None, "LinkedIn", None),
    ("dalio", 4): ("official_web", OWN, "Ray Dalio", None, None, "dalio_essay_countries_go_broke_5min"),
    ("dalio", 5): ("official_web", OWN, "Ray Dalio", None, None, None),
    ("dalio", 6): ("republished_letter", INST, "Bridgewater Associates", None, "finanzwesir.com",
                   "dalio_report_all_weather_story"),
    ("dalio", 7): ("official_web", INST, "Bridgewater Associates", "2022-10-04", None, None),
    ("dalio", 8): ("news", REP, "Bloomberg Government", "2025-07-31", None, None),
    ("dalio", 9): ("interview_transcript", OWN, "Ray Dalio (Tim Ferriss Show #264)", "2018-02-01", "tim.blog", None),
    ("dalio", 10): ("book", OWN, "Ray Dalio", None, "principles.com", None),
    ("dalio", 11): ("social_post", OWN, "Ray Dalio", "2022-10-03", "X", None),
    ("dalio", 12): ("news", REP, "The Acquirer's Multiple", "2020-01-22", None, None),
    ("dalio", 13): ("news", REP, "BeInCrypto", "2022-05-25", None, None),
    ("dalio", 14): ("news", REP, "Fortune", "2009-03-19", None, None),
    ("dalio", 15): ("news", REP, "Kitco", "2025-07-28", None, None),
    ("dalio", 16): ("news", REP, "Benzinga (Reuters 재보도)", "2025-09-12", None, None),
    ("dalio", 17): ("news", REP, "Fortune", "2022-10-04", None, None),
    ("dalio", 18): ("news", REP, "Reuters", "2022-07-06", "Yahoo Finance", None),
    ("dalio", 19): ("news", REP, "NBR", "2025-07", None, None),
    ("dalio", 20): ("news", REP, "Institutional Investor", None, None, None),
    ("dalio", 21): ("news", REP, "Benzinga (FT 성명 인용)", "2020-03", None, None),
    ("dalio", 22): ("news", REP, "Fox Business / Dow Jones", "2020-03-18", None, None),
    ("dalio", 23): ("official_web", OWN, "Ray Dalio", None, "Substack", None),
    ("dalio", 24): ("official_web", OWN, "Ray Dalio", None, None, None),
    ("dalio", 25): ("regulatory_filing", FIL, "Bridgewater Associates", "2026-11-16", "SEC EDGAR", None),
    ("dalio", 26): ("official_web", OWN, "Ray Dalio", None, None, None),
    ("dalio", 27): ("news", ANA, "etf.com", "2023", None, None),
    ("dalio", 28): ("encyclopedia", REF, "Wikipedia", None, None, None),
    ("dalio", 29): ("news", REP, "Fortune", "2021-12-05", None, None),
    ("dalio", 30): ("social_post", OWN, "Ray Dalio", "2021-12-05", "X", None),
    ("dalio", 31): ("news", REP, "Fortune", "2023-11-30", None, None),
    # 버리
    ("burry", 1): ("encyclopedia", REF, "Wikipedia", None, None, None),
    ("burry", 2): ("official_web", OWN, "Michael Burry", None, "Substack", None),
    ("burry", 3): ("news", REP, "Reuters", "2025-11-13", None, None),
    ("burry", 4): ("speech_transcript", OWN, "Michael Burry", "2011-04-13", "Vanderbilt University",
                   "burry_lecture_vanderbilt_2011"),
    ("burry", 5): ("republished_letter", OWN, "Michael Burry (Scion Capital)", "2001", "valuebeast.co.kr", None),
    ("burry", 6): ("republished_letter", OWN, "Michael Burry (New York Times 기고)", "2010-04", "blogs.lawrence.edu", None),
    ("burry", 7): ("regulatory_filing", FIL, "Scion Asset Management", "2020", "SEC EDGAR",
                   "burry_filing_gamestop_13d_2020"),
    ("burry", 8): ("news", REP, "Reuters", "2021-10-15", "investing.com", None),
    ("burry", 9): ("regulatory_filing", FIL, "Scion Asset Management", "2025-11-03", "SEC EDGAR", None),
    ("burry", 10): ("analysis", DAT, "gemral.com", None, None, None),
    ("burry", 11): ("speech_transcript", OWN, "Michael Burry", "2012-06", "bishoprockcap.com", None),
    ("burry", 12): ("news", REP, "Vanderbilt University Medical Center", "2014", None, None),
    # 우드
    ("wood", 1): ("encyclopedia", REF, "Wikipedia", None, None, None),
    ("wood", 2): ("official_web", INST, "ARK Invest", None, None, None),
    ("wood", 3): ("news", REP, "Financial Times", None, None, None),
    ("wood", 4): ("official_web", OWN, "Cathie Wood", None, "LinkedIn", None),
    ("wood", 5): ("news", REP, "Yahoo Finance", None, None, None),
    ("wood", 6): ("official_web", OWN, "Cathie Wood (ARK)", None, None, None),
    ("wood", 7): ("interview_transcript", OWN, "Cathie Wood (Fortune 인터뷰)", "2023-05-20", "Fortune", None),
    ("wood", 8): ("official_web", INST, "ARK Invest", None, None, None),
    ("wood", 9): ("news", REP, "Morningstar", "2021", None, None),
    ("wood", 10): ("official_web", INST, "ARK Invest", "2025-04", None, None),
    ("wood", 11): ("news", REP, "Business Insider", "2021-11-18", None, None),
    ("wood", 12): ("news", REP, "CNBC", "2021-11-18", None, None),
    ("wood", 13): ("news", REP, "Post and Courier", "2024-06-26", None, None),
    ("wood", 14): ("official_web", INST, "ARK Invest", None, None, None),
    ("wood", 15): ("news", REP, "The Block", "2024-08-02", None, None),
    ("wood", 16): ("news", REP, "TheStreet (Macon Telegraph)", "2025-07-07", None, None),
    ("wood", 17): ("news", REP, "Bloomberg", "2020-12-31", "Yahoo Finance", None),
    ("wood", 18): ("news", REP, "Yahoo Finance", "2026-06-01", None, None),
    ("wood", 19): ("news", REP, "University of Miami", "2022-01", None, None),
    ("wood", 20): ("interview_transcript", OWN, "Cathie Wood (CNBC TechCheck)", "2021-08-19", "CNBC", None),
    ("wood", 21): ("interview_transcript", OWN, "Cathie Wood (Inside the ICE House)", "2021-06-21", "ICE", None),
    ("wood", 22): ("data_record", INST, "ARK Invest", None, None, None),
    ("wood", 23): ("regulatory_filing", FIL, "ARK Investment Management", None, "SEC EDGAR", None),
    ("wood", 24): ("official_web", REF, "SEC (Investor.gov)", None, None, None),
    ("wood", 25): ("official_web", REF, "SEC", None, None, None),
    ("wood", 26): ("official_web", INST, "ARK Invest", None, None, None),
    ("wood", 27): ("social_post", INST, "ARK Invest", None, "X", None),
    ("wood", 28): ("social_post", OWN, "Cathie Wood", None, "X", None),
    ("wood", 29): ("official_web", INST, "ARK Invest", None, None, None),
    ("wood", 30): ("video", INST, "ARK Invest", None, None, None),
    ("wood", 31): ("video", INST, "ARK Invest", "2025", None, None),
    ("wood", 32): ("news", REP, "CNBC", "2022-08-24", None, None),
    ("wood", 33): ("official_web", INST, "ARK Invest", None, None, None),
    # 데니스(04 조사 문서 11절, 2026-12-05 등록)
    ("dennis", 1): ("encyclopedia", REF, "Wikipedia", None, None, "dennis_encyclopedia_wikipedia"),
    ("dennis", 2): ("encyclopedia", REF, "Wikipedia (Wikiwand 재게시)", None, "Wikiwand", None),
    ("dennis", 3): ("official_web", REF, "FIA", None, None, "dennis_profile_fia_hall_of_fame"),
    ("dennis", 4): ("analysis", ANA, "MQL5", None, None, None),
    ("dennis", 5): ("analysis", ANA, "The 7 Circles (Covel 저서 요약)", None, None, None),
    ("dennis", 6): ("analysis", ANA, "The 7 Circles (Market Wizards 요약)", None, None, None),
    ("dennis", 7): ("analysis", ANA, "Dr Wealth", None, None, None),
    ("dennis", 8): ("analysis", ANA, "New Trader U", "2020-08-01", None, None),
    ("dennis", 9): ("book", OWN, "Jack D. Schwager (Market Wizards, 데니스 인터뷰 장)", "1989", "issuu", None),
    ("dennis", 10): ("republished_letter", ANA, "Curtis Faith / OriginalTurtles.org (규칙 발췌)", "2009-01",
                     "turtletradersystem.blogspot.com", None),
    ("dennis", 11): ("republished_letter", ANA, "Curtis Faith / OriginalTurtles.org (규칙 요약)", None, "studylib", None),
    ("dennis", 12): ("analysis", ANA, "Trading With Rayner (Trading Blox 테스트)", "2014-11", None, None),
    ("dennis", 13): ("news", REP, "HuffPost", None, None, None),
    ("dennis", 14): ("news", REP, "이코노미스트·Glasswallet", "2025-12", None, None),
    ("dennis", 15): ("analysis", ANA, "TradingView 스크립트", None, None, None),
    ("dennis", 16): ("analysis", ANA, "TradingView 스크립트(Way of the Turtle 기반)", None, None, None),
    # 애스니스(05 조사 문서 11절, 2026-12-05 등록)
    ("asness", 1): ("encyclopedia", REF, "Wikipedia", None, None, None),
    ("asness", 2): ("official_web", INST, "AQR Capital Management", None, None, None),
    ("asness", 3): ("official_web", REF, "Chicago Booth", None, None, None),
    ("asness", 4): ("official_web", REF, "CFA Institute", None, None, None),
    ("asness", 5): ("news", REP, "Institutional Investor", None, None, None),
    ("asness", 6): ("interview_transcript", OWN, "Cliff Asness (Excess Returns 인터뷰)", None, "Substack", None),
    ("asness", 7): ("official_web", OWN, "Cliff Asness (Bubble Logic, AQR 게시)", "2000", "AQR", None),
    ("asness", 8): ("official_web", OWN, "Cliff Asness (AQR Perspectives)", "2020", "AQR", None),
    ("asness", 9): ("news", REP, "Institutional Investor", None, None, None),
    ("asness", 10): ("other", ANA, "Asness·Moskowitz·Pedersen (공저 논문)", "2013-06", "NYU Stern(공저자 페이지)",
                     "asness_paper_value_momentum_everywhere_2013"),
    ("asness", 11): ("analysis", ANA, "개인 강의 노트(논문 리뷰)", None, None, None),
    ("asness", 12): ("data_record", DAT, "AQR Capital Management", None, None, None),
    ("asness", 13): ("data_record", DAT, "AQR Capital Management", None, None, None),
    ("asness", 14): ("news", REP, "Chicago Booth Review", "2012-10-01", None, "asness_article_booth_review_2012"),
    ("asness", 15): ("other", ANA, "Asness·Frazzini·Israel·Moskowitz (공저 논문, AQR 게시)", "2014", "AQR", None),
    ("asness", 16): ("news", REP, "Morningstar India", None, None, None),
    ("asness", 17): ("other", ANA, "Kent Daniel·Tobias Moskowitz (NBER 작업 논문)", None, "NBER", None),
    ("asness", 18): ("other", ANA, "WikiDocs", None, None, None),
    ("asness", 19): ("official_web", REF, "한국거래소(KRX KIND)", None, None, None),
    ("asness", 20): ("official_web", OWN, "Cliff Asness (AQR Perspectives)", None, "AQR", None),
}

KEEP = ("original_verified", "content_checked_at", "usage_terms", "derived_from", "notes", "available_from",
        "file", "sha256", "content_check_note", "filing")   # 사람이 확인·저장하며 채운 값(재생성해도 보존)


def team_id(p: str) -> str:
    return f"team_research_{p}_v0_1"


def build(existing: dict | None = None) -> dict:
    old = (existing or {}).get("sources", {})
    sources: dict[str, dict] = {}
    for p in PERSONAS:
        tp = T.path(p)
        sources[team_id(p)] = {
            "persona_ids": [p], "source_type": "team_research", "content_kind": "team_research",
            "title": f"알파팀 투자자 조사 양식 — {TEAM_NAME[p]} v0.1", "url": None,
            "file": str(tp.relative_to(ROOT)).replace("\\", "/"), "sha256": sha256_file(tp),
            "original_author": f"알파팀 조사자({TEAM_NAME[p]} 담당)", "original_date": TEAM_DATE[p],
            "republisher": None, "original_verified": None, "available_from": TEAM_DATE[p],
            "content_checked_at": None, "primary_doc_id": None, "derived_from": [],
            "usage_terms": {"status": "internal_team_document", "note": "팀 내부 조사 문서. 카드의 출처 표시용"},
            "cited_as": None,
        }
        sec = SOURCE_SECTION.get(p, "8")
        for row in T.tables(p)[sec]:
            m = re.match(r"^\s*(\d+)\.?\s*$", row[0])
            if not m:
                raise ValueError(f"{p} {sec}절 번호 칸 해석 실패: {row[0]!r}")
            n = int(m.group(1))
            st, ck, author, odate, repub, pdoc = CLASSIFY[(p, n)]
            if sec == "11":      # 새 양식: [번호, 제목 <주소>, 팀 표기, 확인일] → 기존 칸 순서 [번호, 제목, 주소, 팀 표기, 확인일]
                row = [row[0], re.sub(r"\s*<https?://[^>]*>", "", row[1]), row[1], row[2], row[3]]
            url = re.search(r"https?://\S+?(?=>|\s|$)", row[2])
            sid = f"{p}_ref{n:02d}"
            sources[sid] = {
                "persona_ids": [p], "source_type": st, "content_kind": ck, "title": row[1].strip(),
                "url": url.group(0) if url else None, "file": None, "sha256": None,
                "original_author": author, "original_date": odate, "republisher": repub,
                "original_verified": None, "available_from": odate, "content_checked_at": None,
                "primary_doc_id": pdoc, "derived_from": [],
                "usage_terms": {"status": "not_reviewed", "note": None},
                "cited_as": {"team_research": team_id(p), "number": n, "team_label": row[3].strip(),
                             "team_checked_on": re.sub(r"\s+", "", row[4]) or None},
            }
    for sid, e in sources.items():
        for k in KEEP:
            if k in (old.get(sid) or {}):
                e[k] = old[sid][k]
    # 팀 조사 8절 밖에서 사람이 직접 등록한 자료(cited_as 없음, 예: 팀원이 브라우저로 저장한 SEC 13F)는 그대로 둔다
    for sid, e in old.items():
        if sid not in sources and e.get("cited_as") is None and e.get("source_type") != "team_research":
            sources[sid] = e
    return {
        "schema_version": "1.0",
        "updated_at": "2026-12-04",
        "decision": "docs/decisions/028-knowledge-card-schema.md",
        "description": "지식 카드가 참조하는 원문 밖 자료(2차 자료·팀 조사 문서) 등록부. 카드는 source_id로만 참조한다. "
                       "원문(1차) 수집 자료는 여기가 아니라 투자자별 manifest·documents.jsonl.",
        "field_definitions": {
            "source_type": "자료 형식(team_research·news·encyclopedia·official_web·interview_transcript·speech_transcript·"
                           "regulatory_filing·data_record·book·social_post·video·republished_letter·analysis·other)",
            "content_kind": "카드 claim_basis 판정에 쓰는 내용 성격: investor_own_words(본인 말·글), institution_publication"
                            "(기관 명의), regulatory_filing, reporting(보도), reference_work(백과·규정 안내), analysis, "
                            "data_record, team_research",
            "original_author / original_date / republisher": "원 저자·원 날짜·재게시처. 제목·주소로 적은 값이며 확인 전",
            "original_verified": "재게시본이 원본과 같은지 확인했는가(true·false), null = 확인 안 함",
            "available_from": "이 자료를 볼 수 있게 된 시점(확인 전에는 original_date와 같게 둠)",
            "content_checked_at": "카드 작성자가 자료 내용을 직접 확인한 날짜. 없으면 이 자료만으로 supported를 줄 수 없음",
            "primary_doc_id": "같은 문서가 원문 수집 자료(documents.jsonl)에 있으면 그 doc_id — 카드는 원문 구간 참조를 우선",
            "derived_from": "이 자료가 다른 등록 자료를 옮긴 것이면 그 source_id(독립 출처 셈에서 하나로 침)",
            "usage_terms": "이용 조건 검토 상태(not_reviewed·internal_team_document 등). 원문 자료는 usage_terms.json",
            "cited_as": "팀 조사 문서 8절의 번호·팀 표기(1차/2차)·팀 확인 날짜. null = 팀 목록 밖에서 직접 등록한 자료",
            "content_check_note": "내용 확인 위치·확인한 문구(2026-12-04 추가)",
            "filing": "규제 공시만: form·accession·filed(접수일 = 공개일)·period_of_report(보고 기간 말)·filer(공시 명의)",
        },
        "sources": sources,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="쓰지 않고 검증만")
    a = ap.parse_args(argv)
    existing = json.loads(REGISTRY_PATH.read_text(encoding="utf-8")) if REGISTRY_PATH.exists() else None
    reg = build(existing)
    issues = validate_registry(reg)
    for i in issues:
        print(f"{i['level']:5} {i['card_id']} {i['rule']}: {i['msg']}")
    if any(i["level"] == "error" for i in issues):
        print("오류가 있어 쓰지 않음")
        return 1
    n = {p: sum(1 for e in reg["sources"].values() if e["persona_ids"] == [p]) for p in PERSONAS}
    print(f"등록 자료 {len(reg['sources'])}개 {n}")
    if not a.check:
        REGISTRY_PATH.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"→ {REGISTRY_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
