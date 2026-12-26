"""형식 공통 전처리: 문자 대응표, 줄 연결, 공백 정리.

바꾸는 것은 여기 적힌 것뿐이다. 따옴표·대시·하이픈·숫자는 바꾸지 않는다.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter

BULLET = "•"

# 원래 문자 → 바꾼 문자. 글머리 기호는 위치(글꼴·태그)를 확인한 뒤에만 바꾼다(pdf_extract, html_extract).
SPACE_CHARS = {" ": " ", "\t": " ", "\r": ""}

_MULTI_SPACE = re.compile(r"[ ]{2,}")


class CharLog:
    """문자 대응표 적용 횟수와 추가·제거한 내용을 센다. 품질 검사(E1)가 이 값을 사용한다."""

    def __init__(self) -> None:
        self.mapped: Counter = Counter()     # "원래→바뀐" : 횟수 (비공백 문자만)
        self.added: Counter = Counter()      # 원문에 없는데 넣은 비공백 문자열 (예: 번호 목록 "1.")
        self.removed: list[dict] = []        # 제거한 내용 (쪽 번호 등)

    def map(self, src: str, dst: str, n: int = 1) -> None:
        if n:
            self.mapped[f"{src}→{dst}"] += n

    def as_dict(self) -> dict:
        return {"mapped": dict(self.mapped), "added": dict(self.added), "removed": self.removed}


def clean_spaces(s: str) -> str:
    """보이지 않는 공백 문자를 일반 공백으로 바꾸고 NFC 정규화한다(NFKC는 쓰지 않음)."""
    for a, b in SPACE_CHARS.items():
        s = s.replace(a, b)
    return unicodedata.normalize("NFC", s)


def join_lines(lines: list[str]) -> str:
    """강제 줄바꿈된 줄을 한 문단으로 잇는다.
    - 줄 앞뒤 공백을 지우고 공백 하나로 연결
    - 줄 끝이 단어에 붙은 하이픈('long-')이면 공백 없이 붙이고 하이픈은 남긴다
    - 연속 공백은 하나로
    """
    out = ""
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if not out:
            out = line
        elif len(out) >= 2 and out[-1] == "-" and out[-2] != " ":
            out += line
        else:
            out += " " + line
    return _MULTI_SPACE.sub(" ", out)


def hyphen_joins(lines: list[str]) -> list[str]:
    """join_lines가 하이픈을 남기고 붙인 지점 목록 (사람 확인용)."""
    res = []
    stripped = [l.strip() for l in lines if l.strip()]
    for a, b in zip(stripped, stripped[1:]):
        if len(a) >= 2 and a[-1] == "-" and a[-2] != " ":
            res.append(a.split(" ")[-1] + b.split(" ")[0])
    return res


def keep_layout(lines: list[str]) -> str:
    """표·서명처럼 줄 배치가 의미 있는 블록: 줄바꿈과 줄 안 공백을 그대로 두고 오른쪽 공백만 지운다.
    블록 공통의 왼쪽 들여쓰기는 지운다(정렬 관계는 유지)."""
    lines = [l.rstrip() for l in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    nonblank = [l for l in lines if l.strip()]
    indent = min((len(l) - len(l.lstrip(" ")) for l in nonblank), default=0)
    return "\n".join(l[indent:] if l.strip() else "" for l in lines)
