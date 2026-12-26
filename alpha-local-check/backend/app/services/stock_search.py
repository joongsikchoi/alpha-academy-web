"""종목 이름 한글 검색: 'NAVER'를 '네이버'로, 'SK하이닉스'를 '에스케이하이닉스'로도 찾게 한다.

종목 이름의 영문을 한글 읽기로 바꾼 값을 만들어 두고, 검색어가 원래 이름이나 한글 읽기에 들어 있으면 찾는다.
상장 종목은 2,600개 남짓이라 메모리에 두고 1시간마다 새로 읽는다.
"""
import re
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Stock

# 영문 단어를 통째로 읽는 경우(글자마다 읽지 않는 이름)
WORDS = {"NAVER": "네이버", "POSCO": "포스코", "S-OIL": "에쓰오일", "NICE": "나이스", "KISCO": "키스코", "SIMPAC": "심팩",
         "WON": "원", "INVENI": "인베니", "SUN": "선", "HANJIN": "한진", "SAMSUNG": "삼성", "HYUNDAI": "현대", "KAKAO": "카카오",
         "TV": "티브이", "AI": "에이아이", "IT": "아이티", "AX": "에이엑스", "DX": "디엑스", "IB": "아이비"}
LETTERS = {"A": "에이", "B": "비", "C": "씨", "D": "디", "E": "이", "F": "에프", "G": "지", "H": "에이치", "I": "아이", "J": "제이",
           "K": "케이", "L": "엘", "M": "엠", "N": "엔", "O": "오", "P": "피", "Q": "큐", "R": "알", "S": "에스", "T": "티", "U": "유",
           "V": "브이", "W": "더블유", "X": "엑스", "Y": "와이", "Z": "제트", "&": "앤"}
# 같은 글자를 다르게 적는 경우는 검색어 쪽을 위 표기로 맞춘다
SPELL = [("에치", "에이치"), ("애프", "에프"), ("쥐", "지"), ("시제이", "씨제이"), ("더블류", "더블유"), ("에스오일", "에쓰오일"),
         ("에스-오일", "에쓰오일"), ("앤드", "앤")]
WORD_RE = re.compile(r"[A-Za-z][A-Za-z\-]*")

_cache: dict = {"at": 0.0, "rows": []}
TTL_S = 3600


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s).lower()


def reading(name: str) -> str:
    """종목 이름의 영문을 한글 읽기로. 예: SK하이닉스 → 에스케이하이닉스, NAVER → 네이버, 삼성SDI → 삼성에스디아이"""
    def word(m):
        w = m.group().upper()
        if w in WORDS:
            return WORDS[w]
        return "".join(LETTERS.get(ch, "") for ch in w)
    return norm(WORD_RE.sub(word, name.replace("&", "앤")))


def query_forms(q: str) -> list[str]:
    q = norm(q)
    forms = {q}
    k = q
    for a, b in SPELL:
        k = k.replace(a, b)
    forms.add(k)
    if WORD_RE.search(q):  # 'sk하이닉스' 처럼 영문을 섞어 써도 한글 읽기로 비교
        forms.add(reading(q))
    return [f for f in forms if f]


def _rows(db: Session) -> list[tuple[str, str, str]]:
    if not _cache["rows"] or time.monotonic() - _cache["at"] > TTL_S:
        _cache["rows"] = [(code, norm(name), reading(name)) for code, name in
                          db.execute(select(Stock.code, Stock.name).where(Stock.is_listed.is_(True)))]
        _cache["at"] = time.monotonic()
    return _cache["rows"]


def match_codes(db: Session, q: str, limit: int = 500) -> list[str]:
    """이름(공백 무시·대소문자 무시)이나 한글 읽기에 검색어가 들어 있는 종목 코드."""
    forms = query_forms(q)
    out = []
    for code, name, read in _rows(db):
        if any(f in name or f in read for f in forms):
            out.append(code)
            if len(out) >= limit:
                break
    return out
