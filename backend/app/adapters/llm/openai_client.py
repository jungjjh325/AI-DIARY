"""OpenAI 구현체. 키·모델명은 환경변수(Settings)에서만 읽고 코드에 기본값을 두지 않는다."""
from app.adapters.llm.base import LLMError

KEY_HELP = "환경변수 OPENAI_API_KEY가 설정되지 않았습니다. backend/.env에 추가해 주세요. (.env.example 참고)"
MODEL_HELP = "환경변수 OPENAI_MODEL이 설정되지 않았습니다. backend/.env에 사용할 모델명을 추가해 주세요."


class OpenAILLM:
    def __init__(self, settings):
        self._api_key = (settings.OPENAI_API_KEY or "").strip()
        self._model = (settings.OPENAI_MODEL or "").strip()
        self._client = None

    def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False) -> str:
        # 설정이 없어도 앱은 뜨고, 실제 호출할 때 안내한다
        if not self._api_key:
            raise LLMError(KEY_HELP)
        if not self._model:
            raise LLMError(MODEL_HELP)
        try:
            if self._client is None:
                from openai import OpenAI  # 실제로 쓸 때만 불러온다

                self._client = OpenAI(api_key=self._api_key)
            kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
            response = self._client.chat.completions.create(model=self._model, messages=messages, **kwargs)
            return response.choices[0].message.content or ""
        except LLMError:
            raise
        except Exception as e:  # 네트워크·API 오류. 원문(프롬프트)은 메시지에 넣지 않는다
            raise LLMError(f"AI 응답을 받지 못했습니다 ({type(e).__name__}).") from e
