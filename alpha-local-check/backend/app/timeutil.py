"""DB에는 UTC(naive)로 저장하고, 거래일·마감 판단은 KST로 한다 (RDS 시간대 UTC 고정)."""
from datetime import date, datetime, time, timedelta, timezone

KST = timezone(timedelta(hours=9))


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_kst(dt_utc_naive: datetime) -> datetime:
    return dt_utc_naive.replace(tzinfo=timezone.utc).astimezone(KST)


def kst_today() -> date:
    return datetime.now(KST).date()


def kst_cutoff_utc(d: date, hhmm: str) -> datetime:
    """KST 날짜 d의 hh:mm 을 UTC naive 로."""
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(d, time(h, m), KST).astimezone(timezone.utc).replace(tzinfo=None)
