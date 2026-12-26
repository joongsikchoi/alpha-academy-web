"""네이버 금융 차트 API(fchart) 수집 유틸. 수정주가 일봉(OHLCV)을 돌려준다.
상장폐지 종목도 마지막 거래일까지 조회된다(예: 067250 STX조선해양, 2014-04 마지막).
"""
import re, time, requests
import pandas as pd

URL = "https://fchart.stock.naver.com/sise.nhn"
_S = requests.Session()
_S.headers["User-Agent"] = "Mozilla/5.0"
_ITEM = re.compile(r'data="(\d{8})\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^"]*)"')
_NAME = re.compile(r'name="([^"]*)"')

def fetch(symbol: str, count: int = 1, retries: int = 3):
    for i in range(retries):
        try:
            r = _S.get(URL, params=dict(symbol=symbol, timeframe="day", count=count, requestType=0), timeout=30)
            txt = r.content.decode("euc-kr", errors="replace")
            m = _NAME.search(txt)
            rows = _ITEM.findall(txt)
            if not m or not rows:
                return None, None
            df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
            df["date"] = pd.to_datetime(df["date"])
            for c in ["open", "high", "low", "close", "volume"]:
                df[c] = pd.to_numeric(df[c], errors="coerce")
            return m.group(1), df
        except requests.RequestException:
            time.sleep(1 + i * 2)
    raise RuntimeError(f"fetch failed: {symbol}")
