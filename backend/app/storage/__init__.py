"""파일 저장소 추상화. 지금은 로컬 디스크, 나중에 S3 호환 구현을 추가할 수 있다."""
from abc import ABC, abstractmethod
from functools import lru_cache
from pathlib import Path

from app.config import get_settings


class Storage(ABC):
    @abstractmethod
    def save(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def read(self, key: str) -> bytes: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...


class LocalStorage(Storage):
    def __init__(self, base_dir: str | Path):
        self.base = Path(base_dir).resolve()
        self.base.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # 경로 조작 방지: 키는 서버가 만들지만, 그래도 base 밖으로 못 나가게 막는다
        path = (self.base / key).resolve()
        if not path.is_relative_to(self.base) or path == self.base:
            raise ValueError("잘못된 저장소 키입니다.")
        return path

    def save(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


@lru_cache
def _default_storage() -> Storage:
    return LocalStorage(get_settings().storage_dir)


def get_storage() -> Storage:
    return _default_storage()
