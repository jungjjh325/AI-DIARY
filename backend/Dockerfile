FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
# 샘플 시드 스크립트가 쓰는 레포 루트의 samples/
COPY samples/ /srv/samples/

RUN useradd --create-home app && mkdir -p /srv/backend/storage_data && chown -R app /srv/backend/storage_data
USER app

EXPOSE 8000
# 마이그레이션 적용 후 서버 시작. 정리 잡(APScheduler)이 프로세스 안에서 돌므로 워커는 1개로 둔다.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
