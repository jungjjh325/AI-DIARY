"""DB 엔진·세션 stub."""


def make_engine(url):
    raise NotImplementedError


def make_session_factory(engine):
    raise NotImplementedError


def get_db():
    raise NotImplementedError
