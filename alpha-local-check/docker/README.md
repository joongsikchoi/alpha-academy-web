# Docker로 웹 + API 실행

폴더 구조: 이 `docker/` 옆에 `backend/`, `frontend/` 가 있어야 한다.

| 컨테이너 | 내용 | 비고 |
|---|---|---|
| `web` | Nginx + 프론트 빌드 결과 | `/`, `/login`, `/app/` 화면, `/api/` 는 api로 |
| `api` | FastAPI (uvicorn) | 시작할 때 `init_db.py`(테이블·칸 추가, 여러 번 실행해도 안전) |
| `batch` | api와 같은 이미지 | 상시 실행 안 함. cron이 수집·체결·적재를 한 번씩 실행 |

DB는 컨테이너에 넣지 않는다. 로컬은 SQLite(`data/local.db`), 배포는 RDS MySQL `alpha-db`. AI는 학과 서버에 그대로 있고 여기에는 없다.

## 1. 로컬 (팀원 PC)

Docker Desktop을 켠 뒤:

```bash
cd docker
docker compose up -d --build     # 처음 몇 분 (이미지 빌드)
# http://localhost:8080  → 가입 후 /app
docker compose logs -f api       # 로그
docker compose down              # 끄기 (data/local.db 는 남는다)
```

- 확인용 DB를 쓰려면 `data/local.db` 에 넣는다(없으면 빈 DB가 새로 생긴다).
- 빈 DB에 종목·일봉 넣기(`backend/data_init` 이 있을 때): `docker compose run --rm batch python batch/load_stocks.py data_init/stocks.csv` 후 `docker compose run --rm batch python batch/load_history.py data_init/daily_price_2021-2023.csv.gz data_init/daily_price_2024-2026.csv.gz data_init/index_daily.csv.gz`
- Google 로그인: `docker/.env` 에 `GOOGLE_CLIENT_ID=...` 한 줄을 두면 compose가 읽는다.
- 실제 RDS와 같은 MySQL로 보려면: `docker compose -f compose.yml -f compose.mysql.yml up -d --build`
- 프론트 코드를 고치며 볼 때는 Docker 대신 `frontend` 에서 `npm run dev` 가 빠르다(화면 즉시 반영).

## 2. 배포 (EC2, t3.micro)

배포는 `compose.prod.yml` 하나만 쓴다(설정은 `backend/.env`, 로그는 `backend/logs`).

t3.micro(1GB)에서는 이미지를 빌드하지 않는다. **PC에서 빌드 → 파일로 옮겨 → EC2에서 실행.** (학생 계정은 ECR 같은 새 AWS 리소스를 못 만든다)

PC:
```bash
cd docker
docker compose build
docker save alpha-api:latest alpha-web:latest | gzip > alpha-images.tar.gz
scp alpha-images.tar.gz ubuntu@<api-IP>:~/      # batch EC2에도 같은 파일 (batch는 alpha-api만 씀)
scp -r ../backend ../docker ubuntu@<IP>:~/      # 설정·스크립트. frontend 폴더는 필요 없음
```

EC2 처음 1회 (두 대 공통):
```bash
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-v2 mysql-client awscli
sudo usermod -aG docker ubuntu && newgrp docker
sudo timedatectl set-timezone Asia/Seoul
gunzip -c ~/alpha-images.tar.gz | docker load
# ~/backend/.env 작성 (backend/.env.example 참고): DB_URL=RDS, JWT_SECRET, GOOGLE_CLIENT_ID, S3_BUCKET, ROLE=api|batch …
sudo cp ~/backend/deploy/alpha-boot.service /etc/systemd/system/ && sudo systemctl enable alpha-boot
```

api EC2:
```bash
cd ~/docker && docker compose -f compose.prod.yml up -d web api
sudo cp ~/docker/nginx-host.conf /etc/nginx/sites-available/alpha   # 호스트 Nginx는 HTTPS만 담당
sudo ln -sf /etc/nginx/sites-available/alpha /etc/nginx/sites-enabled/alpha && sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d <이름>.duckdns.org
```
`restart: unless-stopped` 라서 아침에 EC2를 켜면 컨테이너도 같이 뜬다(18시 자동 중지 후에도).

batch EC2:
```bash
crontab ~/docker/crontab.docker.txt   # 주의: 운영 batch 서버에는 ARK 수집 줄이 있어 덮어쓰지 말고 합친다 (crontab -l 확인)
```
아침 기동 때 `deploy/on_boot.sh` 가 `.venv`가 없으면 batch 컨테이너로 따라잡기 수집·체결·적재를 한다.

새 버전 배포: PC에서 다시 `build` → `save` → `scp` → EC2에서 `docker load` 후 `docker compose -f compose.prod.yml up -d web api`.

## 3. 메모리 (t3.micro 1GB)

web(Nginx) 약 10MB, api(워커 2개) 약 150~200MB, Docker 데몬 약 80MB. 여유가 빠듯하면 `.env`에 `WORKERS=1`. 스왑 1GB를 켜 두면 안전하다(`sudo fallocate -l 1G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile`).

## 4. 아직 없는 것

- 관리자 웹(`/admin`)은 아직 빌드가 없다. 생기면 web 이미지에 `/usr/share/nginx/html/admin` 으로 넣는다.
