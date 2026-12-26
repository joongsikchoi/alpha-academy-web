#!/usr/bin/env bash
# 주 1회 작업: 종목별 의견 카드 → 투자자 논쟁. 끝난 주의 것이 이미 있으면 아무것도 하지 않으므로 여러 번 불러도 된다.
# cron(금요일 장 마감 뒤)과 on_boot.sh(서버를 켰을 때 빠진 주 채우기)가 부른다. 동시에 두 번 돌지 않게 잠근다.
set -uo pipefail
cd /home/ubuntu/backend
exec 9>logs/weekly.lock
flock -n 9 || { echo "$(date) 이미 실행 중"; exit 0; }
DC="docker compose -f /home/ubuntu/docker/compose.prod.yml run --rm -T"
echo "== $(date)"
$DC batch python batch/make_cards.py
$DC debate python batch/make_debate.py
