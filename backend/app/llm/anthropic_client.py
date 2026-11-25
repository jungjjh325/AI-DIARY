from app.llm.base import LLMClient, LLMError

JSON_ONLY = "\n\n반드시 JSON 객체 하나만 출력해. 코드블록(```)이나 다른 설명은 쓰지 마."


class AnthropicClient(LLMClient):
    def __init__(self, api_key: str, model: str, max_tokens: int):
        import anthropic  # 실제로 쓸 때만 불러온다

        self._client = anthropic.Anthropic(api_key=api_key)
        self._model = model
        self._max_tokens = max_tokens

    def complete(self, messages: list[dict], json_mode: bool = False) -> str:
        # Anthropic은 system을 messages가 아니라 별도 인자로 받는다
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        convo = [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]
        if json_mode:
            if system:
                system += JSON_ONLY
            elif convo:
                convo[-1] = {**convo[-1], "content": convo[-1]["content"] + JSON_ONLY}
        kwargs = {"model": self._model, "max_tokens": self._max_tokens, "messages": convo}
        if system:
            kwargs["system"] = system
        try:
            response = self._client.messages.create(**kwargs)
        except Exception as e:
            raise LLMError(type(e).__name__) from e
        return "".join(getattr(b, "text", "") for b in response.content)
