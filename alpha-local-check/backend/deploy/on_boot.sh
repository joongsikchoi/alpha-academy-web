#!/usr/bin/env bash
# 아침에 EC2를 시작하면 1회 실행 (alpha-boot.service).
#  - api 서버: 바뀐 퍼블릭 IP를 DuckDNS 고정 주소에 등록 → 앱·관리자 웹은 항상 같은 주소로 접속
#  - batch 서버: DB 백업, 밀린 handoff 적재
# .env 에 ROLE=api|batch, DUCKDNS_DOMAIN, DUCKDNS_TOKEN 이 있어야 한다.
set -uo pipefail
cd /home/ubuntu/backend
set -a; source .env; set +a
TOKEN=$(curl -s -X PUT http://169.254.169.254/latest/api/token -H "X-aws-ec2-metadata-token-ttl-seconds: 60")
IP=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/public-ipv4)
if [ "${ROLE:-}" = "api" ] && [ -n "${DUCKDNS_DOMAIN:-}" ]; then
  for i in 1 2 3 4 5; do
    R=$(curl -s "https://www.duckdns.org/update?domains=${DUCKDNS_DOMAIN}&token=${DUCKDNS_TOKEN}&ip=${IP}")
    [ "$R" = "OK" ] && break; sleep $((i * 5))
  done
  echo "$(date) DuckDNS ${DUCKDNS_DOMAIN} -> ${IP}: ${R}" >> logs/boot.log
fi
# Docker 배포(~/docker 폴더, .venv 없음)면 batch 컨테이너로, 아니면 .venv로 실행
if [ -x .venv/bin/python ]; then PY=".venv/bin/python"
else PY="docker compose -f /home/ubuntu/docker/compose.prod.yml run --rm -T batch python"; fi
if [ "${ROLE:-}" = "batch" ]; then
  bash batch/backup_db.sh >> logs/backup.log 2>&1
  # 따라잡기: 전날 15:50에 EC2가 꺼져 있었거나(늦게 켠 날·휴일 뒤) 수집이 실패했으면 여기서 메운다.
  # collect_market은 최근 5거래일을 덮어쓰고, 장중이면 오늘 봉은 저장하지 않는다. 체결은 이미 처리된 주문을 건너뛴다.
  $PY batch/collect_market.py >> logs/collect.log 2>&1
  $PY batch/fill_orders.py --catchup >> logs/fill.log 2>&1
  $PY batch/make_briefing.py >> logs/briefing.log 2>&1   # 전날 해설이 빠졌으면 여기서 채운다
  $PY batch/ingest_handoff.py >> logs/ingest.log 2>&1
  [ -x .venv/bin/python ] || bash deploy/weekly.sh >> logs/weekly.log 2>&1   # 지난주 의견 카드·논쟁이 없으면 만든다
fi
