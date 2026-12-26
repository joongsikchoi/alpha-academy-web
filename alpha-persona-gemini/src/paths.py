"""경로 설정 한곳. 다른 코드는 경로를 직접 만들지 않고 여기 값을 쓴다.

폴더 구조(프로젝트 루트 = src/의 상위):
  src/        챗봇 코드(이 파일 포함)
  data/       챗봇이 읽는 자료(실행 중 쓰지 않음)
    criteria/   투자자별 정량 기준 JSON(persona-criteria/v2) + schema.json
    methods/    판단 순서 명세(specs/), 한국 시장 규칙(kr_adjustments.json), 답변 틀(answer_template.json)
    summaries/  원칙 요약 문서(*.yaml, doc_id로 찾음)
    config/     페르소나 지시문(persona_prompts.json), 종목 별칭·투자자 이름(kr_alias.json), 논쟁 전달 형식(debate_api.schema.json)
    13f/        13F 표(<투자자>_change|hold|summary.csv.gz), 버핏 행동 통계, 달리오 ETF 배분표(dalio_13f_*),
                달리오 보유·미보유 기업 비교 통계(dalio_model_results/)
    macro/      거시 지표(미국 FRED/ALFRED, 한국 ECOS·BIS), _manifest.json
    evidence/   한국 종목 근거 CSV(버핏·우드·버리, 2026-Q3)
    eval/       평가 문항·채점 기준·도구 목록
    market/       팀 시세: daily_price_<연도>.csv.gz, index_daily.csv.gz, stocks.csv   (팀 브랜치 ai-data의 ai/data/market/)
    fundamentals/ 팀 재무·월말 지표: stock_financial.csv.gz, stock_metric.csv.gz      (ai/data/fundamentals/)
    criteria/v1/  팀 원본 기준 JSON v1(6인)                                           (ai/train/criteria/)
logs/       질문별 로그(실행 중 씀, git에 넣지 않음)
content/    만든 콘텐츠(대가들의 논쟁 주간 결과 JSON·Markdown·HTML)
환경 변수로 바꿀 수 있는 것: PERSONA_DATA_DIR(data/ 전체), PERSONA_13F_DIR(13F 표),
TEAM_DATA_DIR(팀 브랜치와 같은 ai/... 구조의 폴더를 따로 쓸 때).
"""
from __future__ import annotations

import os
from pathlib import Path

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent                      # 프로젝트 루트(git 저장소 루트로도 씀: criteria_tool이 팀 데이터를 git show로 꺼낼 때)
REPO_ROOT = ROOT
DATA = Path(os.environ.get("PERSONA_DATA_DIR") or ROOT / "data")

CRITERIA_DIR = DATA / "criteria"
METHODS_DIR = DATA / "methods"
SPECS_DIR = METHODS_DIR / "specs"
SUMMARIES_DIR = DATA / "summaries"
CONFIG_DIR = DATA / "config"
F13_DIR = Path(os.environ.get("PERSONA_13F_DIR") or DATA / "13f")
EVIDENCE_DIR = DATA / "evidence"
MACRO_DIR = DATA / "macro"
EVAL_DIR = DATA / "eval"
DOCS_DIR = ROOT / "docs"
LOG_DIR = ROOT / "logs"                # 질문별 로그(qa_YYYYMMDD.jsonl). 실행 중 쓰는 유일한 폴더(PERSONA_QA_LOG로 바꿈)
DEBATE_API_SCHEMA = CONFIG_DIR / "debate_api.schema.json"  # 대가들의 논쟁 전달 형식(백엔드와 약속, docs/debate_api.md)
CONTENT_DIR = ROOT / "content"         # 만든 콘텐츠(대가들의 논쟁: content/debate/<주차>/). scripts/debate/run_debate.py만 씀

MARKET_DIR = DATA / "market"
FUNDAMENTALS_DIR = DATA / "fundamentals"
CRITERIA_V1_DIR = CRITERIA_DIR / "v1"

# 팀 브랜치(ai-data) 경로 → 이 프로젝트 안 위치. 출처 표기는 팀 브랜치 경로 그대로 쓰고, 읽기는 여기 위치에서 한다.
TEAM_LAYOUT = {"ai/data/market/": MARKET_DIR, "ai/data/fundamentals/": FUNDAMENTALS_DIR, "ai/train/criteria/": CRITERIA_V1_DIR}
TEAM_DATA_DIR = Path(os.environ["TEAM_DATA_DIR"]) if os.environ.get("TEAM_DATA_DIR") else None


def team_path(rel: str) -> Path:
    """팀 브랜치 상대 경로(예: ai/data/market/stocks.csv) → 실제로 읽을 파일 경로."""
    if TEAM_DATA_DIR is not None:
        return TEAM_DATA_DIR / rel
    for pre, d in TEAM_LAYOUT.items():
        if rel.startswith(pre):
            return d / rel[len(pre):]
    return DATA / rel


def rel(p: Path) -> str:
    """출처 표기용: 프로젝트 루트 기준 상대 경로(슬래시)."""
    try:
        return Path(p).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(p)
