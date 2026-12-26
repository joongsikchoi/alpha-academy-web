# 알파 아카데미 백엔드

FastAPI + PostgreSQL. EC2 #1 api(조회·쓰기 API), EC2 #2 batch(수집·체결·적재). AI 연산 없음. 설계는 [DESIGN.md](DESIGN.md).

```
app/            API 서버 (main.py, models.py, policy.py=표현 기준 검사, routers/, services/)
batch/          EC2 batch 작업 (collect_market, fill_orders, ingest_handoff, load_stocks, backup_db.sh, crontab.txt)
deploy/         systemd·Nginx·아침 기동 스크립트, setup.sh
pc/             팀장 PC용 S3 업로드 도구 (weekly_pc.py·daily_pc.py가 호출)
tests/          pytest 21개
data_init/      DB 초기 적재 파일(종목 마스터·5년 일봉·지수)과 만드는 스크립트 → data_init/README.md
docs/           DB 테이블 정의서(ERD 포함), 과거 시뮬레이션 API 형식. DDL은 schema.sql
```

## 로컬 실행

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python init_db.py                      # SQLite local.db + 기본 데이터
.venv/bin/uvicorn app.main:app --reload          # http://127.0.0.1:8000/docs
.venv/bin/python -m pytest -q tests
TEST_DB_URL=postgresql+psycopg://user@host/db .venv/bin/python -m pytest -q tests   # PostgreSQL로 시험
```

## 1. RDS: 기존 `alpha-db`(MySQL 8.4) 사용

새 RDS·보안 그룹 생성과 태그 추가는 학과 정책(`ControlOnlyOwnresource`)으로 막혀 있다(2026-11-26 확인). 그래서 학과가 만들어 준 `alpha-db`를 그대로 쓴다. 코드는 MySQL·PostgreSQL·SQLite 모두 지원(테스트 16개 세 DB 통과).

- 엔드포인트 `<RDS-ENDPOINT>:3306`, 사용자 `admin`, 보안 그룹 `alpha-rds-sg`(3306 ← `alpha-web-sg`), 퍼블릭 액세스 꺼짐 → **EC2에서만 접속**.
- 처음 1회 EC2 batch에서 DB 만들기:
  `mysql -h <엔드포인트> -u admin -p -e "CREATE DATABASE IF NOT EXISTS alpha CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"`
- 두 EC2의 `.env`에 `DB_URL=mysql+pymysql://admin:<암호>@<엔드포인트>:3306/alpha?charset=utf8mb4` (암호에 특수문자가 있으면 URL 인코딩).

## 2. EC2 배포

```bash
# 팀장 PC → 각 EC2
scp -r backend ubuntu@<IP>:~/        # .env 는 서버에서 직접 작성 (.env.example 참고)
# api 서버
bash deploy/setup.sh api
.venv/bin/python init_db.py --admin <이메일> <이름> operator      # 관리자 계정 (비밀번호는 입력 창에서)
sudo apt install -y certbot python3-certbot-nginx && sudo certbot --nginx -d <이름>.duckdns.org
# batch 서버
bash deploy/setup.sh batch                                        # init_db + crontab 등록
.venv/bin/python batch/load_stocks.py data_init/stocks.csv        # 종목 마스터 2,633개 (업종 채운 뒤엔 stocks_full.csv)
.venv/bin/python batch/load_history.py data_init/daily_price_*.csv.gz data_init/index_daily.csv.gz   # 5년 일봉 299만 행 (수 분)
.venv/bin/python batch/collect_market.py --days 5                 # 최근 며칠 + 공시 + 시장 요약
```

batch 서버는 `S3_BUCKET`·`DART_API_KEY`, api 서버는 `S3_BUCKET`·`UPLOAD_TOKEN`·`JWT_SECRET`이 필요하다. S3 접근은 인스턴스 프로파일(`<INSTANCE-PROFILE>`) 역할로 하고 액세스 키는 넣지 않는다.

## 3. 매일 할 일

- 08:30 콘솔에서 EC2 2대 시작 (부팅 스크립트가 DDNS 등록·백업·밀린 적재를 한다)
- 16:30~17:30 관리자 웹에서 오늘 브리핑 검수
- 월요일 오전 주간 결과 검수

## 4. PC에서 결과 올리기

```powershell
$env:ALPHA_API="https://<이름>.duckdns.org/api"; $env:ALPHA_UPLOAD_TOKEN="<토큰>"
python pc\upload_handoff.py weekly 2026-11-27 alpha_quant_weekly\out\2026-11-27
```

`.env`·토큰·암호는 저장소와 채팅에 올리지 않는다.
