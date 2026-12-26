"""네이버 금융 차트(fchart) 일봉. 수정주가. quant/src/naver.py와 같은 형식(requests·pandas 없이 httpx만)."""
import re
import time
from datetime import date

import httpx

URL = "https://fchart.stock.naver.com/sise.nhn"
_ITEM = re.compile(r'data="(\d{8})\|([^|]*)\|([^|]*)\|([^|]*)\|([^|]*)\|([^"]*)"')
_NAME = re.compile(r'name="([^"]*)"')


def fetch(client: httpx.Client, symbol: str, count: int = 5, retries: int = 3):
    """반환: (이름, [(date, o, h, l, c, v)]) 또는 (None, [])"""
    for i in range(retries):
        try:
            r = client.get(URL, params=dict(symbol=symbol, timeframe="day", count=count, requestType=0), timeout=20)
            txt = r.content.decode("euc-kr", errors="replace")
            m = _NAME.search(txt)
            rows = []
            for d, o, h, l, c, v in _ITEM.findall(txt):
                try:
                    rows.append((date(int(d[:4]), int(d[4:6]), int(d[6:])), float(o), float(h), float(l), float(c),
                                 int(float(v or 0))))
                except ValueError:
                    continue
            return (m.group(1) if m else None), rows
        except httpx.HTTPError:
            time.sleep(1 + i * 2)
    raise RuntimeError(f"fetch failed: {symbol}")
