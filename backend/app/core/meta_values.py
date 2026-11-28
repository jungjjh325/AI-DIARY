"""GET /meta에 내려 주는 고정 값.

감정 목록과 고지 문구는 지시서 확정값이다.
감정 이유 선택지와 설문 문항은 지시서에 없어서 임시값이다 (PROVISIONAL=True).
팀에서 확정하면 이 파일만 고치고 PROVISIONAL을 False로 바꾼다.
"""

EMOTIONS = ["기쁨", "슬픔", "화남", "불안", "평온"]

PROVISIONAL = True

# 임시값
EMOTION_REASONS = ["일·공부", "사람·관계", "건강", "돈", "날씨", "취미·여가", "기타"]

# 임시값. kind: text(자유 입력) | choice(선택)
SURVEY_QUESTIONS = [
    {"id": "q1", "text": "요즘 하루를 한 문장으로 표현하면?", "kind": "text", "choices": []},
    {"id": "q2", "text": "친구에게 말할 때 말투는 어떤 편인가요?", "kind": "choice",
     "choices": ["반말·편하게", "존댓말", "이모티콘·ㅋㅋ 많이", "짧고 담백하게"]},
    {"id": "q3", "text": "기분이 안 좋을 때 주로 어떻게 하나요?", "kind": "text", "choices": []},
    {"id": "q4", "text": "요즘 가장 관심 있는 것은?", "kind": "text", "choices": []},
    {"id": "q5", "text": "요즘 가장 자주 느끼는 감정은?", "kind": "choice", "choices": EMOTIONS},
]

NOTICES = [
    "대화 상대는 일기를 바탕으로 AI가 만든 모방이며, 실제 과거의 내가 아닙니다.",
    "인격 생성과 대화를 위해 일기 내용이 외부 AI API로 전송됩니다.",
]
