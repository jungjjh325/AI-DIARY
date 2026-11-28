"""앱 팩토리 stub. 구현 단계에서 create_app()과 모듈 수준 app을 만든다."""


def create_app(settings=None):
    raise NotImplementedError


def __getattr__(name):
    # stub: 모듈 수준 app은 구현 단계에서 `app = create_app()`으로 만든다.
    if name == "app":
        raise NotImplementedError
    raise AttributeError(name)
