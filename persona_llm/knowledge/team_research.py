"""팀 조사 문서(docx) 읽기 — 표준 라이브러리만(zipfile + XML). 지식 카드 초안 변환과 등록부 작성에 쓴다.

원본: data/raw/team_research/team_research_{persona}_v0_1.docx (팀 공유 docx 사본, sha256은 등록부에 기록)
위치 표기(locator): "{절}#{행}" — 절은 가장 가까운 제목의 번호(예: 4-2, 8), 행은 표의 머리줄을 뺀 1부터 센 행 번호.
예) "4-2#1" = 4-2절 표의 첫 행(판단 기준 1순위), "8#20" = 출처 목록 20번 행.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
TEAM_DIR = ROOT / "data" / "raw" / "team_research"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
SECTION = re.compile(r"^(\d+(?:-\d+)?)\.\s")


def path(persona_id: str) -> Path:
    return TEAM_DIR / f"team_research_{persona_id}_v0_1.docx"


def _ptext(p, rels: dict) -> str:
    out = []
    for node in p.iter():
        if node.tag == W + "t" and node.text:
            out.append(node.text)
        elif node.tag == W + "br":
            out.append("\n")
        elif node.tag == W + "hyperlink" and node.get(R + "id") in rels:
            pass
    s = "".join(out)
    links = [rels[h.get(R + "id")] for h in p.iter(W + "hyperlink") if h.get(R + "id") in rels]
    return s + "".join(f" <{u}>" for u in links)


def tables(persona_id: str, p: Path | None = None) -> dict[str, list[list[str]]]:
    """{절 번호: [행(셀 목록) …]} — 머리줄 제외. 한 절에 표가 여럿이면 첫 표만(대표 발언 표 등은 '5b'처럼 b를 붙임)."""
    z = zipfile.ZipFile(p or path(persona_id))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("word/_rels/document.xml.rels"))
            if r.get("TargetMode") == "External"}
    body = ET.fromstring(z.read("word/document.xml")).find(W + "body")
    out: dict[str, list[list[str]]] = {}
    section = "0"
    for el in body:
        if el.tag == W + "p":
            m = SECTION.match(_ptext(el, rels).strip())
            if m:
                section = m.group(1)
        elif el.tag == W + "tbl":
            rows = []
            for tr in el.iter(W + "tr"):
                rows.append([" / ".join(t for t in (_ptext(p, rels).strip() for p in tc.iter(W + "p")) if t)
                             for tc in tr.findall(W + "tc")])
            key = section
            while key in out:
                key += "b"
            out[key] = rows[1:]
    return out


def cell(persona_id: str, locator: str, _cache: dict = {}) -> list[str]:
    """locator "4-2#1" → 그 행의 셀 목록. 없으면 KeyError."""
    if persona_id not in _cache:
        _cache[persona_id] = tables(persona_id)
    sec, row = locator.split("#")
    return _cache[persona_id][sec][int(row) - 1]
