"""DB 엔진·세션."""
from collections.abc import Iterator

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(url: str) -> Engine:
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        # TestClient 등 다른 스레드에서도 같은 연결을 쓸 수 있게 한다
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db(request: Request) -> Iterator[Session]:
    """요청마다 세션을 열고 끝나면 닫는다."""
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()
