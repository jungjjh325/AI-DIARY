"""프로필 모델 (2단계 stub — 원본 schemas.Profile을 구현 단계에서 이식한다)."""


class Profile:
    @classmethod
    def model_validate(cls, obj):
        raise NotImplementedError

    @classmethod
    def model_validate_json(cls, data):
        raise NotImplementedError
