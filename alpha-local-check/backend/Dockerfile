# 알파 아카데미 API (FastAPI). 같은 이미지로 배치 작업도 실행한다 (docker compose run --rm batch ...)
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TZ=Asia/Seoul
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m -u 1000 alpha && mkdir -p /app/logs /data && chown -R alpha /app/logs /data
USER alpha
EXPOSE 8000
# t3.micro(1GB): 워커 2개. 시작할 때 테이블·기본 데이터·칸 추가(init_db)를 먼저 한다 (여러 번 실행해도 안전)
CMD ["sh", "-c", "python init_db.py && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WORKERS:-2} --proxy-headers --forwarded-allow-ips='*'"]
