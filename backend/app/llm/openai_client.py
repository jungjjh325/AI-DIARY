from app.llm.base import LLMClient, LLMError


class OpenAIClient(LLMClient):
    def __init__(self, api_key: str, model: str, max_tokens: int):
        from openai import OpenAI  # 실제로 쓸 때만 불러온다

        self._client = OpenAI(api_key=api_key)
        self._model = model
        self._max_tokens = max_tokens

    def complete(self, messages: list[dict], json_mode: bool = False) -> str:
        kwargs = {"model": self._model, "messages": messages, "max_completion_tokens": self._max_tokens}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}  # JSON 모드
        try:
            response = self._client.chat.completions.create(**kwargs)
        except Exception as e:  # SDK 예외 종류와 무관하게 한 가지로 감싼다 (내용은 남기지 않음)
            raise LLMError(type(e).__name__) from e
        return response.choices[0].message.content or ""
