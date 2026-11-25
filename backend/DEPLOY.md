# 백엔드 배포 안내

## 1. MySQL 준비

```sql
CREATE DATABASE timeroom CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'timeroom'@'%' IDENTIFIED BY '강한-비밀번호';
GRANT ALL ON timeroom.* TO 'timeroom'@'%';
```

`DATABASE_URL=mysql+pymysql://timeroom:비밀번호@DB호스트:3306/timeroom?charset=utf8mb4`

## 2. 환경변수

`.env.example`을 참고해 서버의 환경변수(또는 배포 플랫폼의 Secret)에 넣는다. **코드·저장소에 넣지 않는다.**
꼭 필요한 것: `DATABASE_URL`, `JWT_SECRET`(32자 이상), `LLM_PROVIDER` + 해당 키·모델명.

## 3. Docker로 실행 (레포 루트에서 빌드)

```bash
docker build -f backend/Dockerfile -t timeroom-backend .
docker run -d --name timeroom -p 8000:8000 --env-file backend/.env \
  -v timeroom-files:/srv/backend/storage_data timeroom-backend
```

- 컨테이너가 시작할 때 `alembic upgrade head`로 마이그레이션을 적용한다.
- 업로드 파일은 `storage_data` 볼륨에 저장된다 (볼륨을 꼭 붙일 것).
- 24시간 공유 정리 잡이 서버 프로세스 안에서 돌기 때문에 **uvicorn 워커는 1개**로 둔다.
  여러 대로 늘릴 때는 `SCHEDULER_ENABLED=false`로 두고 정리 잡을 별도 프로세스(크론)로 돌린다:
  `python -c "from app.services.cleanup import run_cleanup_job; run_cleanup_job()"`
  (잡이 늦어도 조회 API가 만료본을 거르므로 상대에게 보이지 않는다.)

## 4. HTTPS

앱 ↔ 서버는 HTTPS 전제. 앞단에 리버스 프록시(Nginx, Caddy, 클라우드 로드밸런서)를 두고 TLS를 처리한다.
업로드 크기 제한(`client_max_body_size` 등)은 `MAX_REQUEST_BYTES`(기본 30MB)보다 크게 설정한다.

## 5. 확인

- `GET /health` → `{"status":"ok"}`
- `GET /docs` → OpenAPI 문서 (운영에서 숨기려면 리버스 프록시에서 막기)
- 샘플 계정: `docker exec timeroom python -m scripts.seed_samples --password 데모비번`
