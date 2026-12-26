"""서비스 DB 스키마 (PostgreSQL, RDS 프리티어).

- 시간은 모두 UTC(naive)로 저장, 화면 표시 때 KST로 바꾼다.
- 종목 식별자는 한국거래소 6자리 코드(code).
- AI 결과는 ai_content 한 테이블에 종류(kind)별로 담고, 사용자용(payload)과 관리자용(admin_payload)을 분리한다.
  사용자 API는 payload만 내보낸다. 손절·청산선, 모델 점수는 admin_payload에만 있다.
- 앱이 서버가 꺼진 시간에 만든 쓰기(주문·노트·이벤트·진단)는 client_ref(UUID)로 중복 없이 받는다.
"""
from datetime import date, datetime

from sqlalchemy import (JSON, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint)
from sqlalchemy.dialects.mysql import DATETIME as MY_DATETIME, DOUBLE
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base
from .timeutil import utcnow

ID = BigInteger().with_variant(Integer, "sqlite")
J = JSON().with_variant(JSONB(), "postgresql")
# MySQL의 FLOAT는 4바이트(유효숫자 7자리)라 현금·가격이 틀어진다 → DOUBLE
F = Float().with_variant(DOUBLE(asdecimal=False), "mysql", "mariadb")
# MySQL DATETIME 기본은 초 단위 → 동기화(updated_at > since) 비교가 틀어지므로 마이크로초(fsp=6)
DT = DateTime().with_variant(MY_DATETIME(fsp=6), "mysql", "mariadb")


def pk():
    return mapped_column(ID, primary_key=True, autoincrement=True)


# ======================= 계정 =======================
class AppUser(Base):
    __tablename__ = "app_user"
    id: Mapped[int] = pk()
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))  # Google로만 가입하면 "!" (비밀번호 로그인 불가)
    nickname: Mapped[str] = mapped_column(String(50))
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)  # Google 계정 고유 id
    consent_at: Mapped[datetime] = mapped_column(DT)  # 고지·이용 동의 시각 (필수)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AdminUser(Base):
    __tablename__ = "admin_user"
    id: Mapped[int] = pk()
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(50))
    role: Mapped[str] = mapped_column(String(20))  # operator(전체) / reviewer(검수·게시만)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = pk()
    admin_id: Mapped[int | None] = mapped_column(ForeignKey("admin_user.id"))
    action: Mapped[str] = mapped_column(String(50))
    target: Mapped[str] = mapped_column(String(200))
    detail: Mapped[dict | None] = mapped_column(J)
    at: Mapped[datetime] = mapped_column(DT, default=utcnow, index=True)


# ======================= 콘텐츠 (관리자 등록) =======================
class Persona(Base):
    __tablename__ = "persona"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)  # buffett, dalio, wood, burry, dennis, asness
    name: Mapped[str] = mapped_column(String(50))
    track: Mapped[str] = mapped_column(String(20))  # fundamental(LLM 4인) / quant(규칙+모델 2인)
    org: Mapped[str] = mapped_column(String(100))
    tagline: Mapped[str] = mapped_column(String(200))
    bio: Mapped[str] = mapped_column(Text, default="")          # 생애
    philosophy: Mapped[str] = mapped_column(Text, default="")   # 철학
    data_note: Mapped[str | None] = mapped_column(Text)         # 데이터 한계 안내
    image_key: Mapped[str | None] = mapped_column(String(200))  # 일반 이미지
    card_image_key: Mapped[str | None] = mapped_column(String(200))  # 카드 이미지
    profile_vector: Mapped[list] = mapped_column(J, default=list)    # 성향 진단 축 벡터
    learning_path: Mapped[list] = mapped_column(J, default=list)     # 추천 레슨 id 순서
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_visible: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow, index=True)


class Lesson(Base):
    __tablename__ = "lesson"
    id: Mapped[int] = pk()
    category: Mapped[str] = mapped_column(String(20))  # concept(개념 11, 화면 기준) / person(인물 6)
    course_key: Mapped[str | None] = mapped_column(String(30), unique=True)  # 화면 코스 id(course-1~11)
    persona_id: Mapped[str | None] = mapped_column(ForeignKey("persona.id"))
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(String(500), default="")
    body_md: Mapped[str] = mapped_column(Text, default="")
    minutes: Mapped[int] = mapped_column(Integer, default=5)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow, index=True)


class Quiz(Base):
    __tablename__ = "quiz"
    id: Mapped[int] = pk()
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lesson.id", ondelete="CASCADE"), index=True)
    question: Mapped[str] = mapped_column(Text)
    choices: Mapped[list] = mapped_column(J)
    answer_idx: Mapped[int] = mapped_column(Integer)
    explanation: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow, index=True)


class GlossaryTerm(Base):
    __tablename__ = "glossary_term"
    id: Mapped[int] = pk()
    term: Mapped[str] = mapped_column(String(100), unique=True)
    definition: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow, index=True)


class DiagnosisItem(Base):
    """성향 진단 문항(6개). options = [{label, vector:[축별 값]}]"""
    __tablename__ = "diagnosis_item"
    id: Mapped[int] = pk()
    sort_order: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(J)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow, index=True)


# ======================= 시장 데이터 (EC2 batch 일 1회) =======================
class Stock(Base):
    __tablename__ = "stock"
    code: Mapped[str] = mapped_column(String(6), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), index=True)
    market: Mapped[str] = mapped_column(String(10))  # KOSPI / KOSDAQ
    sector: Mapped[str | None] = mapped_column(String(50))
    corp_code: Mapped[str | None] = mapped_column(String(8))  # DART 고유번호
    is_listed: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow, index=True)


class DailyPrice(Base):
    __tablename__ = "daily_price"
    code: Mapped[str] = mapped_column(String(6), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[float] = mapped_column(F)
    high: Mapped[float] = mapped_column(F)
    low: Mapped[float] = mapped_column(F)
    close: Mapped[float] = mapped_column(F)
    volume: Mapped[int] = mapped_column(BigInteger)
    __table_args__ = (Index("ix_daily_price_date", "date"),)


class IndexDaily(Base):
    __tablename__ = "index_daily"
    index_code: Mapped[str] = mapped_column(String(10), primary_key=True)  # KOSPI / KOSDAQ
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    close: Mapped[float] = mapped_column(F)
    change_pct: Mapped[float | None] = mapped_column(F)
    open: Mapped[float | None] = mapped_column(F, nullable=True)
    high: Mapped[float | None] = mapped_column(F, nullable=True)
    low: Mapped[float | None] = mapped_column(F, nullable=True)
    volume: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # 지수 거래량(천 주, 네이버 fchart 값 그대로)


class Disclosure(Base):
    __tablename__ = "disclosure"
    rcept_no: Mapped[str] = mapped_column(String(14), primary_key=True)
    code: Mapped[str] = mapped_column(String(6), index=True)
    corp_name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(300))
    rcept_date: Mapped[date] = mapped_column(Date, index=True)
    url: Mapped[str] = mapped_column(String(300))


class StockFinancial(Base):
    """연간 재무(DART 사업보고서). rcept_date(공시일) 이후 시점에서만 보여 준다(미래 정보 차단)."""
    __tablename__ = "stock_financial"
    code: Mapped[str] = mapped_column(String(6), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)  # 사업연도
    rcept_date: Mapped[date] = mapped_column(Date)
    fs_div: Mapped[str] = mapped_column(String(3))  # CFS 연결 / OFS 별도
    revenue: Mapped[float | None] = mapped_column(F)  # 원
    assets: Mapped[float | None] = mapped_column(F)
    capex: Mapped[float | None] = mapped_column(F)
    ppe: Mapped[float | None] = mapped_column(F)
    # 12-02 추가: OpenDART 다중회사 주요계정(fnlttMultiAcnt)·배당에 관한 사항(alotMatter). batch/load_dart_financials.py
    operating_income: Mapped[float | None] = mapped_column(F)  # 영업이익(원)
    net_income: Mapped[float | None] = mapped_column(F)  # 당기순이익(원)
    liabilities: Mapped[float | None] = mapped_column(F)  # 부채총계(원)
    equity: Mapped[float | None] = mapped_column(F)  # 자본총계(원)
    dps: Mapped[float | None] = mapped_column(F)  # 보통주 주당 현금배당금(원). 배당 없음 = 0, 미수집 = NULL
    fy_end: Mapped[date | None] = mapped_column(Date)  # 결산기준일(배당수익률의 기준 종가 날짜)


class StockMetric(Base):
    """KRX 월말 지표. 기준일 이전 마지막 월말 값만 보여 준다."""
    __tablename__ = "stock_metric"
    code: Mapped[str] = mapped_column(String(6), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    marcap: Mapped[float] = mapped_column(F)  # 원
    shares: Mapped[int] = mapped_column(BigInteger)
    per: Mapped[float | None] = mapped_column(F)
    pbr: Mapped[float | None] = mapped_column(F)
    bps: Mapped[float | None] = mapped_column(F)


class MarketSummary(Base):
    """오늘 시장 요약. 앱 '지금 시장'과 LLM 일일 브리핑 입력에 같이 쓴다."""
    __tablename__ = "market_summary"
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    payload: Mapped[dict] = mapped_column(J)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow, index=True)


# ======================= AI 결과 (학과 서버 → PC → S3 → 적재) =======================
class AiContent(Base):
    """kind: briefing(매일) / opinion_card / debate / faq / quant_dennis / quant_asness / quant_summary (주 1회)
    status: pending(검수 대기) → published(게시) | rejected(반려). 게시 후 내리면 hidden.
    check_status: pass(자동 검사 통과) / flag(걸린 문장 있음 → 상세 검수)"""
    __tablename__ = "ai_content"
    id: Mapped[int] = pk()
    kind: Mapped[str] = mapped_column(String(20))
    persona_id: Mapped[str | None] = mapped_column(ForeignKey("persona.id"))
    code: Mapped[str | None] = mapped_column(String(6))
    item_key: Mapped[str] = mapped_column(String(100), default="")  # 같은 날 여러 건 구분 (예: FAQ 질문 번호)
    as_of: Mapped[date] = mapped_column(Date)
    batch_key: Mapped[str] = mapped_column(String(200), index=True)  # handoff 경로
    payload: Mapped[dict] = mapped_column(J)                 # 사용자용
    admin_payload: Mapped[dict | None] = mapped_column(J)    # 관리자 전용
    check_status: Mapped[str] = mapped_column(String(10), default="pass")
    check_result: Mapped[dict | None] = mapped_column(J)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("admin_user.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DT)
    review_note: Mapped[str | None] = mapped_column(String(500))
    published_at: Mapped[datetime | None] = mapped_column(DT)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow, index=True)
    __table_args__ = (
        UniqueConstraint("kind", "persona_id", "code", "item_key", "as_of", name="uq_ai_content_item"),
        Index("ix_ai_content_lookup", "kind", "status", "as_of"),
        Index("ix_ai_content_code", "code", "kind", "status"),
    )


class HandoffFile(Base):
    """S3 handoff/ 적재 이력. 같은 배치를 두 번 적재하지 않는다."""
    __tablename__ = "handoff_file"
    batch_key: Mapped[str] = mapped_column(String(200), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # weekly / daily
    as_of: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10))  # loaded / failed
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    flagged: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text)
    loaded_at: Mapped[datetime] = mapped_column(DT, default=utcnow)


class BatchRun(Base):
    __tablename__ = "batch_run"
    id: Mapped[int] = pk()
    job: Mapped[str] = mapped_column(String(50), index=True)
    started_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DT)
    status: Mapped[str] = mapped_column(String(10))  # running / success / failed
    row_count: Mapped[int | None] = mapped_column(Integer)
    message: Mapped[str | None] = mapped_column(Text)


# ======================= 사용자 활동 =======================
class LessonProgress(Base):
    __tablename__ = "lesson_progress"
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lesson.id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(String(10))  # started / done
    pages: Mapped[list | None] = mapped_column(J)  # 완료한 세부 학습 id(예: 1-1). 화면 코스에만 쓴다
    last_position: Mapped[str | None] = mapped_column(String(20))
    completed_at: Mapped[datetime | None] = mapped_column(DT)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow)


class QuizAttempt(Base):
    __tablename__ = "quiz_attempt"
    id: Mapped[int] = pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    quiz_id: Mapped[int] = mapped_column(ForeignKey("quiz.id", ondelete="CASCADE"))
    choice_idx: Mapped[int] = mapped_column(Integer)
    is_correct: Mapped[bool] = mapped_column(Boolean)
    at: Mapped[datetime] = mapped_column(DT, default=utcnow)


class UserDiagnosis(Base):
    __tablename__ = "user_diagnosis"
    id: Mapped[int] = pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    client_ref: Mapped[str] = mapped_column(String(36))
    answers: Mapped[list] = mapped_column(J)        # 문항별 선택 index
    similarity: Mapped[dict] = mapped_column(J)     # {persona_id: 0~1}
    top_persona: Mapped[str] = mapped_column(ForeignKey("persona.id"))
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "client_ref"),)


class BasketItem(Base):
    __tablename__ = "basket_item"
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True)
    code: Mapped[str] = mapped_column(ForeignKey("stock.code"), primary_key=True)
    weight: Mapped[float] = mapped_column(F)


class Note(Base):
    """내 노트. 4주 뒤 회고(review_due), 그 사이 공시는 조회 때 붙인다."""
    __tablename__ = "note"
    id: Mapped[int] = pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    client_ref: Mapped[str] = mapped_column(String(36))
    code: Mapped[str | None] = mapped_column(ForeignKey("stock.code"))
    persona_id: Mapped[str | None] = mapped_column(ForeignKey("persona.id"))
    body: Mapped[str] = mapped_column(Text)
    order_id: Mapped[int | None] = mapped_column(BigInteger, index=True)  # 가상 매매 거래(vt_order.id)별 노트(11-30). 계좌 초기화 때 함께 지움
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    review_due: Mapped[date] = mapped_column(Date)
    review_body: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DT)
    __table_args__ = (UniqueConstraint("user_id", "client_ref"),)


class JournalEntry(Base):
    """투자 노트(실제 거래를 직접 입력한 기록, 12-04 프론트 기준). 가상 매매 회고(note.order_id)와 별개."""
    __tablename__ = "journal_entry"
    id: Mapped[int] = pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    client_ref: Mapped[str] = mapped_column(String(36))
    trade_date: Mapped[date] = mapped_column(Date)
    code: Mapped[str] = mapped_column(ForeignKey("stock.code"))
    side: Mapped[str] = mapped_column(String(2))  # 매수 / 매도
    price: Mapped[float] = mapped_column(F)
    qty: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(Text, default="")
    basis: Mapped[str] = mapped_column(Text, default="")
    plan: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "client_ref"),)


class UserEvent(Base):
    __tablename__ = "user_event"
    id: Mapped[int] = pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    client_ref: Mapped[str] = mapped_column(String(36))
    type: Mapped[str] = mapped_column(String(30))  # view / select / note / quiz ...
    target: Mapped[str | None] = mapped_column(String(100))
    props: Mapped[dict | None] = mapped_column(J)
    occurred_at: Mapped[datetime] = mapped_column(DT)  # 앱 기준 시각(UTC)
    received_at: Mapped[datetime] = mapped_column(DT, default=utcnow, index=True)
    __table_args__ = (UniqueConstraint("user_id", "client_ref"),)


# ======================= 가상 매매 (종가 연습 체결) =======================
class VtAccount(Base):
    __tablename__ = "vt_account"
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True)
    initial_cash: Mapped[int] = mapped_column(BigInteger)
    cash: Mapped[float] = mapped_column(F)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)


class VtOrder(Base):
    """status: pending(대기) / filled(체결) / rejected(거절) / cancelled(취소)"""
    __tablename__ = "vt_order"
    id: Mapped[int] = pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    client_ref: Mapped[str] = mapped_column(String(36))
    code: Mapped[str] = mapped_column(ForeignKey("stock.code"))
    side: Mapped[str] = mapped_column(String(4))  # buy / sell
    qty: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    reject_reason: Mapped[str | None] = mapped_column(String(200))
    memo: Mapped[str | None] = mapped_column(Text)  # 주문할 때 쓴 투자 메모(11-30)
    fill_date: Mapped[date] = mapped_column(Date, index=True)  # 이 날 종가로 체결 예정 (KST)
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow)  # 서버 접수 시각
    updated_at: Mapped[datetime] = mapped_column(DT, default=utcnow, onupdate=utcnow)
    __table_args__ = (UniqueConstraint("user_id", "client_ref"),)


class VtFill(Base):
    __tablename__ = "vt_fill"
    order_id: Mapped[int] = mapped_column(ForeignKey("vt_order.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(6))
    side: Mapped[str] = mapped_column(String(4))
    qty: Mapped[int] = mapped_column(Integer)
    price: Mapped[float] = mapped_column(F)  # 체결일 종가
    fee: Mapped[float] = mapped_column(F)
    trade_date: Mapped[date] = mapped_column(Date)
    filled_at: Mapped[datetime] = mapped_column(DT, default=utcnow)


class VtHolding(Base):
    __tablename__ = "vt_holding"
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True)
    code: Mapped[str] = mapped_column(ForeignKey("stock.code"), primary_key=True)
    qty: Mapped[int] = mapped_column(Integer)
    avg_price: Mapped[float] = mapped_column(F)


# ======================= 과거 시뮬레이션 기록 (관리자 통계) =======================
class SimLog(Base):
    """과거 시뮬레이션 조회 기록. 결과는 요청 때 일봉으로 다시 계산하므로 숫자는 저장하지 않는다.
    stage: before(결과 보기 전, 그 시점 정보만) / result(4주 뒤 결과까지). 비로그인 조회는 user_id 없음."""
    __tablename__ = "sim_log"
    id: Mapped[int] = pk()
    user_id: Mapped[int | None] = mapped_column(ForeignKey("app_user.id", ondelete="SET NULL"), index=True)
    code: Mapped[str] = mapped_column(String(6))
    base_date: Mapped[date] = mapped_column(Date)      # 사용자가 고른 날짜
    trade_date: Mapped[date | None] = mapped_column(Date)  # 실제 기준 거래일(휴장이면 다음 거래일)
    weeks: Mapped[int] = mapped_column(Integer, default=4)
    stage: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(10))    # ok / error
    created_at: Mapped[datetime] = mapped_column(DT, default=utcnow, index=True)
    __table_args__ = (Index("ix_sim_log_code", "code", "created_at"),)
