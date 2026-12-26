from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import APP_ENV, CORS_ORIGINS
from .routers import admin, auth, chat, content, health, me, sim

app = FastAPI(
    title="알파 아카데미 API",
    version="1.0.0",
    description="유명 투자자 페르소나로 배우는 투자 교육 서비스 API. 투자 권유가 아닌 교육용 정보 제공입니다. "
                "AI 계산은 하지 않고, 학과 서버에서 만든 결과 중 관리자가 승인한 것만 내보냅니다.",
    docs_url="/docs", redoc_url=None,
    root_path="/api" if APP_ENV == "prod" else "",
)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
for r in (health.router, auth.router, content.router, sim.router, me.router, chat.router, admin.router, admin.upload_router):
    app.include_router(r)
