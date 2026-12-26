"""기본 데이터: 페르소나 6인, 성향 진단 6문항(초안), 개념 레슨 틀.
성향 진단 축(6): [장기 보유, 집중 투자, 거시·분산, 성장·혁신, 역발상, 규칙·기계적]
문항·벡터는 초안이다. 관리자 웹에서 고친다."""

PERSONAS = [
    dict(id="buffett", name="워런 버핏", track="fundamental", org="Berkshire Hathaway", sort_order=1,
         tagline="좋은 기업을 적정한 가격에 사서 오래 보유", profile_vector=[1.0, 0.8, 0.1, 0.2, 0.4, 0.0],
         data_note="버크셔 포트폴리오 전체 기준이며 버핏 개인의 판단만 담긴 것은 아닙니다."),
    dict(id="dalio", name="레이 달리오", track="fundamental", org="Bridgewater Associates", sort_order=2,
         tagline="경제 국면을 읽고 넓게 분산", profile_vector=[0.4, 0.0, 1.0, 0.2, 0.3, 0.6],
         data_note="핵심 전략인 채권·통화·원자재 거래는 13F에 나타나지 않습니다."),
    dict(id="wood", name="캐시 우드", track="fundamental", org="ARK Investment Management", sort_order=3,
         tagline="파괴적 혁신 기업의 장기 성장에 투자", profile_vector=[0.6, 0.5, 0.1, 1.0, 0.3, 0.1],
         data_note="일간 ETF 보유 내역은 2026-10-07부터 수집했습니다."),
    dict(id="burry", name="마이클 버리", track="fundamental", org="Scion Asset Management", sort_order=4,
         tagline="시장이 외면한 곳에서 가치를 찾는 역발상", profile_vector=[0.3, 0.9, 0.4, 0.0, 1.0, 0.1],
         data_note="2025년 3분기 공시를 끝으로 13F 제출이 종료되어 과거 자료 기준입니다."),
    dict(id="dennis", name="리처드 데니스", track="quant", org="터틀 트레이딩", sort_order=5,
         tagline="가격 추세를 정해진 규칙대로 따라감", profile_vector=[0.0, 0.2, 0.2, 0.1, 0.0, 1.0],
         data_note="공개된 터틀 규칙을 한국 주식에 재현한 결과이며 본인의 실제 매매가 아닙니다."),
    dict(id="asness", name="클리프 애스니스", track="quant", org="AQR Capital Management", sort_order=6,
         tagline="가치·모멘텀 팩터로 많은 종목을 체계적으로 비교", profile_vector=[0.3, 0.0, 0.6, 0.1, 0.4, 0.9],
         data_note="공개 논문의 팩터 정의를 한국 주식에 재현한 결과이며 AQR의 실제 포트폴리오가 아닙니다."),
]


def _opt(label, v):
    return {"label": label, "vector": v}


DIAGNOSIS = [
    dict(sort_order=1, question="주식을 한 번 사면 보통 얼마나 들고 있고 싶나요?", options=[
        _opt("몇 년 이상 오래", [1, 0, 0, 0, 0, 0]), _opt("상황 보며 몇 달", [0, 0, 0.5, 0, 0, 0.5]),
        _opt("규칙이 신호를 줄 때까지", [0, 0, 0, 0, 0, 1])]),
    dict(sort_order=2, question="종목 수는 어느 쪽이 편한가요?", options=[
        _opt("잘 아는 몇 종목에 집중", [0.3, 1, 0, 0, 0.3, 0]), _opt("여러 자산에 넓게", [0, 0, 1, 0, 0, 0.3]),
        _opt("규칙으로 고른 많은 종목", [0, 0, 0.3, 0, 0, 1])]),
    dict(sort_order=3, question="투자 판단에서 가장 먼저 보는 것은?", options=[
        _opt("기업의 사업과 가격", [1, 0.3, 0, 0, 0.3, 0]), _opt("금리·경기 같은 큰 흐름", [0, 0, 1, 0, 0, 0]),
        _opt("미래를 바꿀 기술", [0, 0, 0, 1, 0, 0]), _opt("가격 추세와 숫자", [0, 0, 0, 0, 0, 1])]),
    dict(sort_order=4, question="모두가 피하는 종목을 보면?", options=[
        _opt("싸게 살 기회인지 따져 본다", [0.3, 0.3, 0, 0, 1, 0]), _opt("이유가 있을 테니 피한다", [0, 0, 0.3, 0.3, 0, 0.5]),
        _opt("숫자가 말해 줄 때까지 기다린다", [0, 0, 0, 0, 0.3, 1])]),
    dict(sort_order=5, question="가격이 크게 흔들릴 때 나는?", options=[
        _opt("기업이 그대로면 그대로 둔다", [1, 0.5, 0, 0.3, 0, 0]), _opt("비중을 다시 맞춘다", [0, 0, 1, 0, 0, 0.5]),
        _opt("정해 둔 규칙대로 움직인다", [0, 0, 0, 0, 0, 1]), _opt("오히려 더 관심이 간다", [0, 0.3, 0, 0, 1, 0])]),
    dict(sort_order=6, question="가장 끌리는 기업은?", options=[
        _opt("오래 돈을 잘 벌어 온 기업", [1, 0.3, 0, 0, 0, 0]), _opt("빠르게 크는 신기술 기업", [0, 0.3, 0, 1, 0, 0]),
        _opt("저평가돼 아무도 안 보는 기업", [0, 0.3, 0, 0, 1, 0.3]), _opt("특정 기업보다 시장 전체", [0, 0, 1, 0, 0, 0.5])]),
]

# 11-30 화면 기준으로 개념 강의를 11강으로 바꿈. 예전 9강 제목은 공개 해제에만 쓴다
OLD_CONCEPT_LESSONS = ["주식이란 무엇인가", "가치와 가격", "분산 투자", "경기 국면", "성장 투자", "역발상 투자",
                   "추세 추종", "팩터 투자", "과거 성과 읽는 법"]

# (화면 코스 id, 제목). frontend/src/learning/syllabus.ts 의 순서·제목과 같아야 한다
COURSES = [(f"course-{i}", t) for i, t in enumerate(
    ["투자의 기본 마음가짐", "주식과 시장의 이해", "기업 정보 찾기", "재무제표 읽기", "기업의 가치 지표",
     "기업의 성장과 경쟁력", "주식 차트의 이해", "가격의 추세 읽기", "투자 규칙과 검증", "경기와 금리의 이해",
     "포트폴리오 구성"], 1)]
