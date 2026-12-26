#!/usr/bin/env bash
# 아침 기동 때 1회: DB 덤프 → S3 backup/db/ (EC2 인스턴스 역할 사용). 7개만 남긴다.
# DB_URL이 mysql+pymysql://(RDS alpha-db) 이면 mysqldump, postgresql+psycopg:// 이면 pg_dump.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a
F="/tmp/alpha_$(date +%Y%m%d).sql.gz"
if [[ "$DB_URL" == mysql* ]]; then
  CNF=$(mktemp); chmod 600 "$CNF"
  # 암호를 명령줄에 노출하지 않도록 임시 설정 파일 사용
  # 표준 라이브러리만 사용 → Docker 배포(호스트에 .venv 없음)에서도 python3로 동작
  python3 - "$CNF" <<'PY'
import os, sys
from urllib.parse import unquote, urlsplit
u = urlsplit(os.environ["DB_URL"])
open(sys.argv[1], "w").write(f"[client]\nhost={u.hostname}\nport={u.port or 3306}\nuser={unquote(u.username or '')}\npassword={unquote(u.password or '')}\n")
print(u.path.lstrip("/"), file=open(sys.argv[1] + ".db", "w"))
PY
  mysqldump --defaults-extra-file="$CNF" --single-transaction --no-tablespaces --set-gtid-purged=OFF \
    "$(cat "$CNF.db")" | gzip > "$F"
  rm -f "$CNF" "$CNF.db"
else
  pg_dump "${DB_URL/postgresql+psycopg/postgresql}" --no-owner | gzip > "$F"
fi
aws s3 cp "$F" "s3://$S3_BUCKET/backup/db/$(basename "$F")"
rm -f "$F"
aws s3 ls "s3://$S3_BUCKET/backup/db/" | sort | head -n -7 | awk '{print $4}' | while read -r k; do
  aws s3 rm "s3://$S3_BUCKET/backup/db/$k"; done
