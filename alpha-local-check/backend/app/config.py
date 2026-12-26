"""설정: backend/.env 를 읽는다. 암호·키는 이 파일에만 두고 저장소에 올리지 않는다."""
import os
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / ".env"
if ENV.exists():
    for line in ENV.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

DB_URL = os.environ.get("DB_URL", "sqlite:///./local.db")
APP_ENV = os.environ.get("APP_ENV", "dev")
CORS_ORIGINS = [o for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o]
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-only-secret-change-me")
ACCESS_MIN = int(os.environ.get("ACCESS_MIN", "30"))
REFRESH_DAYS = int(os.environ.get("REFRESH_DAYS", "14"))
S3_BUCKET = os.environ.get("S3_BUCKET", "")
AWS_REGION = os.environ.get("AWS_REGION", "ap-northeast-2")
# 이메일·비밀번호 가입. 주소 소유를 확인하지 않으므로 운영(prod)에서는 기본으로 끈다(구글 로그인만). 켜려면 EMAIL_SIGNUP=1
EMAIL_SIGNUP = os.environ.get("EMAIL_SIGNUP", "0" if APP_ENV == "prod" else "1") == "1"
# 앱 동기화용 GET /sync. 게시분을 한 번에 다 내려 주므로 기본은 꺼 둔다(웹은 쓰지 않음). 켜려면 SYNC_ENABLED=1
SYNC_ENABLED = os.environ.get("SYNC_ENABLED", "") == "1"
UPLOAD_TOKEN = os.environ.get("UPLOAD_TOKEN", "")
DART_API_KEY = os.environ.get("DART_API_KEY", "")
VT_INITIAL_CASH = int(os.environ.get("VT_INITIAL_CASH", "10000000"))
VT_FEE_RATE = float(os.environ.get("VT_FEE_RATE", "0.0025"))
# 한국 장 마감 시각(KST). 이 시각 전에 접수된 주문은 그날 종가, 이후는 다음 거래일 종가로 체결
CLOSE_CUTOFF = os.environ.get("CLOSE_CUTOFF", "15:30")
# 일일 브리핑 검수 마감(KST). 표시만 하고 자동 게시는 하지 않는다
BRIEFING_DEADLINE = os.environ.get("BRIEFING_DEADLINE", "17:30")
# Google 로그인: Google Cloud 콘솔의 OAuth 클라이언트 ID(웹). 비우면 Google 로그인 버튼이 안 나온다
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
