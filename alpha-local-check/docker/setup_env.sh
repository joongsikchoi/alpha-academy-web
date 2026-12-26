#!/usr/bin/env bash
# 서버의 ~/backend/.env 를 처음 한 번 만든다. 값은 표준 입력(KEY=값)으로 받고 화면에는 항목 이름만 보여 준다.
#   bash setup_env.sh api | batch       (PC의 setup-server-env.ps1 이 부른다)
#   bash setup_env.sh show-db-url       (api 서버의 DB_URL 을 batch 로 넘길 때만 사용)
set -euo pipefail
umask 077
ENVF=$HOME/backend/.env
val() { sed -n "s/^$2=//p" "$1" | head -1 | tr -d '\r' | sed -E "s/^'(.*)'\$/\1/; s/^\"(.*)\"\$/\1/"; }
if [ "${1:-}" = show-db-url ]; then val "$ENVF" DB_URL; exit 0; fi
ROLE=${1:?api 또는 batch}
[ ! -e "$ENVF" ] || { echo "이미 $ENVF 가 있어 바꾸지 않았습니다."; exit 4; }
IN=$(mktemp); NEW=$(mktemp); trap 'rm -f "$IN" "$NEW"' EXIT
tr -d '\r' > "$IN"
need() { local v; v=$(val "$IN" "$1"); [ -n "$v" ] || { echo "$1 값이 비어 있습니다."; exit 5; }; case $v in *"'"*) echo "$1 에 작은따옴표가 있어 넣을 수 없습니다."; exit 6;; esac; echo "$1='$v'" >> "$NEW"; }
echo "APP_ENV=prod" >> "$NEW"; echo "ROLE=$ROLE" >> "$NEW"
echo "S3_BUCKET=alpha-alpha" >> "$NEW"; echo "AWS_REGION=ap-northeast-2" >> "$NEW"
if [ "$ROLE" = api ]; then
  OLD=$(val "$HOME/api/.env" DB_URL); [ -n "$OLD" ] || { echo "예전 ~/api/.env 에 DB_URL 이 없습니다."; exit 5; }
  # 옛 표가 있는 alpha 는 그대로 두고 새 DB alpha_web 을 쓴다
  echo "DB_URL=$(printf %s "$OLD" | sed -E 's#/alpha\?#/alpha_web?#')" >> "$IN"
  need DB_URL; grep -q '/alpha_web?' "$NEW" || { echo "DB 이름을 바꾸지 못했습니다."; exit 7; }
  echo "JWT_SECRET=$(openssl rand -hex 32)" >> "$NEW"; echo "UPLOAD_TOKEN=$(openssl rand -hex 24)" >> "$NEW"
  echo "CORS_ORIGINS=*" >> "$NEW"; need GOOGLE_CLIENT_ID
else
  need DB_URL; need DART_API_KEY; need GEMINI_API_KEY
  echo "BRIEFING_AI=1" >> "$NEW"; echo "BRIEFING_AUTO_PUBLISH=1" >> "$NEW"
fi
cp "$NEW" "$ENVF"; chmod 600 "$ENVF"
echo "[$ROLE] 완료. 들어간 항목:"; cut -d= -f1 "$ENVF" | tr '\n' ' '; echo
