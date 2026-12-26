"""새 PDF의 레이아웃 사전 점검 (추출 규칙을 정하기 전에 사람이 볼 곳을 좁힘).

추출기(pdf_extract)와 다른 경로(pdfplumber extract_text·단어 좌표)로 쪽마다 다음을 본다.
  - 쪽 수, 쪽별 글자 수(글자가 거의 없으면 이미지·스캔 의심)
  - 성과표 쪽: 'Performance vs. the S&P 500' 제목 + 숫자 비율이 높은 쪽 → performance_table_pages 제안
  - 서명: 추출 규칙 defaults.signature_names의 이름이 나온 쪽(버핏: 'Warren E. Buffett' / 'Charles T. Munger').
    2026-12-02 공통화로 정규식을 규칙 파일 값에서 만든다(버핏 정규식은 이전 상수와 같음). 결과 키 buffett_sig_pages =
    주 화자(default_speaker) 서명 쪽, munger_sig_pages = 다른 서명 쪽(키 이름은 기존 기록과 호환하려고 유지)
  - 다른 화자 구간 의심: 'Vice Chairman', 멍거 서명, 'Dear Shareholders'가 서명 뒤에 다시 나옴 등
  - 서명 뒤 쪽(부록·안내문 후보): 연차총회 안내, 인수 기준(Acquisition Criteria) 등
  - 반복 머리글·바닥글 후보(여러 쪽 첫·끝 줄이 같음), 2단 편집 의심(본문 단어의 x 위치가 두 덩어리)
출력: data/logs/inspect/inspect_<run>.md (사람이 읽는 표) + .json, 그리고 extract_rules 제안(성과표만 자동 제안.
      화자 구간은 사람이 확인 후 기록)

실행: python -m extractor.inspect_pdf [--doc buffett_letter_1998 ...] [--new-only]
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "logs" / "inspect"

PERF = re.compile(r"(Corporate\s+)?Performance\s+vs\.?\s+the\s+S\s*&\s*P\s*500", re.I)


def signature_patterns(names: list[str]) -> dict[str, re.Pattern]:
    """서명 이름 → {성(소문자): 정규식}. 단어 사이 공백은 '공백 1개 이상', 나머지는 글자 그대로(마침표 포함).
    예: 'Warren E. Buffett' → buffett (2026-12-02 이전 SIG 상수와 같은 정규식 — tests/test_context.py CommonizeTest에서 확인)"""
    return {n.split()[-1].lower(): re.compile(r"\s+".join(re.escape(w) for w in n.split())) for n in names}


SIG = signature_patterns(["Warren E. Buffett", "Charles T. Munger"])   # 하위 호환(버핏 규칙 파일 값과 같음)
OTHER_SPEAKER = re.compile(r"Vice\s+Chairman[’']?s\s+Thoughts|Charlie[’']?s\s+(letter|thoughts)|"
                           r"guest\s+(essay|letter)", re.I)
AFTER_SIG = re.compile(r"Annual\s+Meeting|Acquisition\s+Criteria|Shareholder[- ]Designated|"
                       r"Owner[- ]Related\s+Business\s+Principles|An\s+Owner[’']?s\s+Manual|Appendix", re.I)


def _num_ratio(t: str) -> float:
    s = re.sub(r"[\s.]", "", t)                       # 점선 리더는 빼고 셈
    return sum(c.isdigit() for c in s) / max(len(s), 1)


def _two_column(words: list[dict], width: float) -> bool:
    """본문 줄 시작 x가 쪽 왼쪽과 가운데 근처 두 곳에 몰리면 2단 의심."""
    if len(words) < 150:
        return False
    starts = Counter()
    lines: dict[int, float] = {}
    for w in words:
        y = round(w["top"])
        lines[y] = min(lines.get(y, 1e9), w["x0"])
    for x in lines.values():
        starts[round(x / width * 10)] += 1
    total = sum(starts.values())
    mid = starts[5] + starts[4]
    return total > 30 and mid / total > 0.3


def inspect(doc_id: str, raw_path: Path, sig: dict | None = None, primary: str = "buffett") -> dict:
    import pdfplumber
    sig = sig or SIG
    pages = []
    with pdfplumber.open(raw_path) as pdf:
        for i, pg in enumerate(pdf.pages, 1):
            t = pg.extract_text(x_tolerance=1.5, y_tolerance=4) or ""
            words = pg.extract_words(x_tolerance=1.5, y_tolerance=4)
            lines = [l.strip() for l in t.splitlines() if l.strip()]
            pages.append({
                "page": i, "chars": len(t), "num_ratio": round(_num_ratio(t), 3),
                "first": lines[0][:80] if lines else "", "last": lines[-1][:80] if lines else "",
                "perf_title": bool(PERF.search(t)),
                "year_rows": sum(1 for l in lines if re.match(r"(19|20)\d{2}\b", l)),
                "sig": [k for k, p in sig.items() if p.search(t)],
                "other_speaker": sorted({m.group(0) for m in OTHER_SPEAKER.finditer(t)}),
                "after_sig_kw": sorted({m.group(0) for m in AFTER_SIG.finditer(t)}),
                "two_column": _two_column(words, float(pg.width)),
                "rotated": bool(pg.rotation) if hasattr(pg, "rotation") else False,
            })
    n = len(pages)
    # 반복 머리글·바닥글: 숫자를 지운 첫·끝 줄이 3쪽 이상 같음
    norm = lambda s: re.sub(r"\d+", "#", s)
    fc = Counter(norm(p["first"]) for p in pages if p["first"])
    lc = Counter(norm(p["last"]) for p in pages if p["last"])
    headers = [k for k, v in fc.items() if v >= 3 and k.strip("# ")]
    footers = [k for k, v in lc.items() if v >= 3 and k.strip("# ")]
    perf_pages = [p["page"] for p in pages if p["perf_title"] and p["year_rows"] >= 15]   # 제목 + 연도 행이 많음
    buffett_sig = [p["page"] for p in pages if primary in p["sig"]]                    # 주 화자 서명
    munger_sig = [p["page"] for p in pages if any(k != primary for k in p["sig"])]      # 다른 서명
    low_text = [p["page"] for p in pages if p["chars"] < 200]
    flags = []
    if low_text:
        flags.append(f"글자가 거의 없는 쪽 {low_text} (이미지·빈 쪽·스캔 의심)")
    if any(p["two_column"] for p in pages):
        flags.append(f"2단 편집 의심 쪽 {[p['page'] for p in pages if p['two_column']]}")
    if munger_sig or any(p["other_speaker"] for p in pages):
        flags.append(f"다른 화자 의심: 멍거 서명 {munger_sig}, 표현 "
                     f"{[(p['page'], p['other_speaker']) for p in pages if p['other_speaker']]} → speaker_sections 확인 필요")
    if not buffett_sig:
        flags.append("버핏 서명을 찾지 못함 (서명 형식이 다르거나 이미지)")
    last_sig = max(buffett_sig) if buffett_sig else None
    after = [p["page"] for p in pages if last_sig and p["page"] > last_sig and p["page"] not in perf_pages]
    if after:
        kws = sorted({k for p in pages if p["page"] > last_sig for k in p["after_sig_kw"]})
        flags.append(f"서명 뒤 {len(after)}쪽({after[0]}~{after[-1]}): {kws or '제목 키워드 없음'} → 부록·안내문인지 확인")
    perf_like = [p["page"] for p in pages if p["num_ratio"] >= 0.45 and p["page"] not in perf_pages]
    return {"doc_id": doc_id, "raw_path": str(raw_path.relative_to(ROOT)).replace("\\", "/"), "n_pages": n,
            "perf_pages": perf_pages, "numeric_pages_other": perf_like, "buffett_sig_pages": buffett_sig,
            "munger_sig_pages": munger_sig, "headers": headers, "footers": footers, "flags": flags,
            "suggested_rules": ({"performance_table_pages": perf_pages} if perf_pages else {}), "pages": pages}


def report_md(results: list[dict], run_id: str) -> str:
    lines = [f"# PDF 사전 점검 {run_id}", "",
             "추출 규칙 제안은 성과표 쪽만 자동으로 냅니다. 다른 화자 구간·부록은 표시된 쪽을 사람이 열어 보고 규칙에 기록합니다.", "",
             "| 문서 | 쪽 | 성과표 쪽 | 숫자 위주 다른 쪽 | 버핏 서명 쪽 | 확인 필요 |", "|---|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['doc_id']} | {r['n_pages']} | {r['perf_pages'] or '-'} | {r['numeric_pages_other'] or '-'} | "
                     f"{r['buffett_sig_pages'] or '-'} | {'; '.join(r['flags']) or '-'} |")
    lines += ["", "## 반복 머리글·바닥글 후보", ""]
    for r in results:
        if r["headers"] or r["footers"]:
            lines.append(f"- {r['doc_id']}: 머리글 {r['headers'][:3]} / 바닥글 {r['footers'][:3]}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--persona", required=True, help="config/personas.json의 투자자 id(필수, 2026-12-04 C8: 특정 투자자 기본값 없음)")
    ap.add_argument("--doc", nargs="+")
    ap.add_argument("--new-only", action="store_true", help="추출 규칙 파일에 아직 항목이 없는 PDF만")
    args = ap.parse_args(argv)
    meta: dict[str, dict] = {}
    for line in (DATA / "metadata" / "documents.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            if r.get("persona_id") == args.persona and r.get("format") == "pdf":
                meta[r["doc_id"]] = r
    rules = json.loads((DATA / "manifest" / f"{args.persona}_extract_rules.json").read_text(encoding="utf-8"))
    ids = sorted(meta)
    if args.doc:
        ids = [d for d in ids if d in args.doc]
    if args.new_only:
        ids = [d for d in ids if d not in rules["documents"]]
    results = []
    for d in ids:
        r = inspect(d, ROOT / meta[d]["raw_path"], signature_patterns(rules["defaults"]["signature_names"]),
                    rules["defaults"]["default_speaker"])
        results.append(r)
        print(f"{d}: {r['n_pages']}쪽, 성과표 {r['perf_pages']}, 버핏 서명 {r['buffett_sig_pages']}, 확인 {len(r['flags'])}건")
    run_id = "inspect_" + datetime.now().strftime("%Y%m%dT%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{run_id}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / f"{run_id}.md").write_text(report_md(results, run_id), encoding="utf-8")
    print(f"→ data/logs/inspect/{run_id}.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
