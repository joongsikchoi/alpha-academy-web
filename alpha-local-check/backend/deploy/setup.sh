#!/usr/bin/env bash
# EC2에서 1회 실행.  bash deploy/setup.sh api   또는   bash deploy/setup.sh batch
# (EC2 Python 가상환경은 학과 서버 규정과 무관. 학과 서버에는 이 코드를 올리지 않는다)
set -euo pipefail
ROLE=${1:?api 또는 batch}
cd ~/backend
mkdir -p logs
sudo timedatectl set-timezone Asia/Seoul
source ~/.local/bin/env 2>/dev/null || true
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
grep -q "^ROLE=" .env || echo "ROLE=$ROLE" >> .env
sudo cp deploy/alpha-boot.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable alpha-boot
if [ "$ROLE" = api ]; then
  sudo cp deploy/alpha-api.service /etc/systemd/system/
  sudo mkdir -p /var/www/alpha-admin
  sudo cp deploy/nginx-alpha.conf /etc/nginx/sites-available/alpha
  sudo ln -sf /etc/nginx/sites-available/alpha /etc/nginx/sites-enabled/alpha
  sudo rm -f /etc/nginx/sites-enabled/default
  sudo nginx -t && sudo systemctl reload nginx
  sudo systemctl daemon-reload && sudo systemctl enable --now alpha-api
  echo "다음: HTTPS → sudo apt install -y certbot python3-certbot-nginx && sudo certbot --nginx -d <이름>.duckdns.org"
else
  sudo apt-get install -y mysql-client >/dev/null   # RDS가 MySQL(alpha-db)
  .venv/bin/python init_db.py
  crontab batch/crontab.txt
  echo "crontab 등록 완료. 처음 1회: data_init/README.md 순서대로 load_stocks → load_history → collect_market --days 5"
fi
