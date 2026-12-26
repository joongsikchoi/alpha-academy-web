"""달리오(Bridgewater) 정량 근거 공통 설정: 경로, 13F 읽기, ETF 자산군 분류.

모든 출력은 '과거 공시 행동 사실·서술 통계'용입니다. 매수·매도·목표가 판단에 쓰지 않습니다.
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

import sys  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import ROOT as REPO, F13_DIR as DATA, MACRO_DIR  # noqa: E402  13F 엑셀·우드 업종표(재생성용)는 프로젝트 루트에 둔다
XLSX = REPO / "old_레이달리오_데이터.xlsx"
SECTOR_MAP = REPO / "old_캐시우드" / "data" / "us_cusip_sector.csv"  # CUSIP → 11개 업종(SEC SIC 기반, 우드 패키지 공유)

SRC_13F = "SEC EDGAR Form 13F-HR, Bridgewater Associates (CIK 0001350694), 팀 공유 정리본 old_레이달리오_데이터.xlsx"

# ── ETF(ETP) 자산군 분류: 티커 기준. 13F에는 채권·선물·공매도·해외 직접보유가 없으므로
#    여기서 말하는 '채권·금'은 미국 상장 ETF로 보유한 부분뿐입니다.
ETF_CLASS = {
    # 미국 주식 지수
    "SPY": ("주식ETF_미국지수", "미국"), "IVV": ("주식ETF_미국지수", "미국"), "VOO": ("주식ETF_미국지수", "미국"),
    # 신흥국 주식(광역)
    "VWO": ("주식ETF_신흥국", "신흥국"), "EEM": ("주식ETF_신흥국", "신흥국"), "IEMG": ("주식ETF_신흥국", "신흥국"),
    "EMXC": ("주식ETF_신흥국", "신흥국(중국 제외)"),
    # 신흥국 주식(국가)
    "EWZ": ("주식ETF_신흥국", "브라질"), "FXI": ("주식ETF_신흥국", "중국"), "MCHI": ("주식ETF_신흥국", "중국"),
    "EWT": ("주식ETF_신흥국", "대만"), "EWY": ("주식ETF_신흥국", "한국"), "INDA": ("주식ETF_신흥국", "인도"),
    "EWW": ("주식ETF_신흥국", "멕시코"),
    # 미국 외 선진국 주식
    "EFA": ("주식ETF_선진국", "미국 외 선진국"), "IEFA": ("주식ETF_선진국", "미국 외 선진국"),
    "VEA": ("주식ETF_선진국", "미국 외 선진국"),
    # 업종·테마 주식
    "URA": ("주식ETF_테마", "우라늄"), "URNM": ("주식ETF_테마", "우라늄"), "URNJ": ("주식ETF_테마", "우라늄"),
    "IGV": ("주식ETF_테마", "소프트웨어"),
    # 금
    "GLD": ("금ETF", "금"), "IAU": ("금ETF", "금"), "IAUUSD": ("금ETF", "금"),
    # 채권
    "TLT": ("채권ETF", "미국 장기국채"), "TIP": ("채권ETF", "미국 물가연동국채"), "LQD": ("채권ETF", "미국 투자등급 회사채"),
    "HYG": ("채권ETF", "미국 하이일드"), "JNK": ("채권ETF", "미국 하이일드"), "EMB": ("채권ETF", "신흥국 달러채"),
    "MBB": ("채권ETF", "미국 MBS"),
}
ASSET_CLASS_ORDER = ["개별주식_미국", "개별주식_해외ADR", "개별주식_REIT", "주식ETF_미국지수", "주식ETF_신흥국",
                     "주식ETF_선진국", "주식ETF_테마", "금ETF", "채권ETF", "기타ETF"]


def _classify_etf(row) -> tuple[str, str]:
    t = row["티커"]
    if isinstance(t, str) and t in ETF_CLASS:
        return ETF_CLASS[t]
    name = f"{row['종목명(공시)']} {row['증권 종류']}".upper()
    if "HIGH Y" in name or "HI YD" in name:  # 티커가 비어 있는 JNK 행 등
        return ("채권ETF", "미국 하이일드")
    if "GOLD" in name:
        return ("금ETF", "금")
    return ("기타ETF", "미분류")


def asset_class(row) -> tuple[str, str]:
    """(자산군, 세부) 반환."""
    typ = row["증권 유형"]
    kind = str(row["증권 종류"]).upper()
    if typ == "ETP" or (pd.isna(typ) and ("ETF" in kind or "TR UNIT" in kind)):
        return _classify_etf(row)
    if typ == "ADR" or "ADR" in kind or "ADS" in kind:
        return ("개별주식_해외ADR", "ADR")
    if typ == "REIT":
        return ("개별주식_REIT", "REIT")
    return ("개별주식_미국", "보통주 등")


def quarter_of(d: pd.Series) -> pd.Series:
    d = pd.to_datetime(d)
    return d.dt.year.astype(str) + "-Q" + ((d.dt.month - 1) // 3 + 1).astype(str)


def load_13f(xlsx: Path | str = XLSX) -> dict[str, pd.DataFrame]:
    """원본 엑셀에서 달리오 보유·변화·공시요약을 읽어 표준 열을 붙인다(옵션 행 제외)."""
    sheets = pd.read_excel(xlsx, sheet_name=["공시요약", "분기지표", "달리오_보유", "달리오_변화"], dtype={"CUSIP": str})
    filings = sheets["공시요약"]
    filings = filings[filings["투자자"] == "달리오"].copy()
    qstats = sheets["분기지표"]
    qstats = qstats[qstats["투자자"] == "달리오"].copy()
    h = sheets["달리오_보유"]
    h = h[h["옵션(PUT/CALL)"].isna()].copy()
    ac = h.apply(asset_class, axis=1, result_type="expand")
    h["asset_class"], h["asset_detail"] = ac[0], ac[1]
    sec = pd.read_csv(SECTOR_MAP, encoding="utf-8-sig", dtype=str).set_index("CUSIP")["sector"]
    stock = h["asset_class"].str.startswith("개별주식")
    h["sector"] = None
    h.loc[stock, "sector"] = h.loc[stock, "CUSIP"].map(sec).fillna("업종미확인")
    h.loc[h["asset_class"] == "개별주식_REIT", "sector"] = h.loc[h["asset_class"] == "개별주식_REIT", "sector"].replace("업종미확인", "부동산")
    c = sheets["달리오_변화"]
    c = c[c["옵션(PUT/CALL)"].isna()].copy()
    return {"filings": filings, "qstats": qstats, "hold": h, "chg": c}


KEY_ALIASES = {"ECOS_API_KEY": ("BOK_ECOS_API_KEY",)}  # 사용자가 다른 이름으로 등록한 경우(이 PC는 BOK_ECOS_API_KEY)


def get_env_key(name: str) -> str | None:
    """환경 변수에서 API 키를 읽는다. 현재 프로세스에 없으면 Windows 사용자 환경 변수(HKCU\\Environment)도 확인.
    KEY_ALIASES의 다른 이름도 차례로 본다. 키 값은 절대 출력·저장하지 않는다."""
    for alt in KEY_ALIASES.get(name, ()):
        v = _get_env_key_one(name) or _get_env_key_one(alt)
        if v:
            return v
    return _get_env_key_one(name)


def _get_env_key_one(name: str) -> str | None:
    v = os.environ.get(name)
    if v:
        return v.strip()
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                v, _ = winreg.QueryValueEx(k, name)
                return str(v).strip() or None
        except OSError:
            return None
    return None
