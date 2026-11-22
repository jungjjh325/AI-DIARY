import json

from eval import first_sentence, run_eval
from tests.conftest import SAMPLE_PROFILE
from tests.test_validate import SAMPLES


def test_first_sentence():
    assert first_sentence("첫눈 왔다!!! 아침에 창문 열었는데") == "첫눈 왔다!!!"
    assert first_sentence("가" * 100).endswith("…")


def test_run_eval_with_mock(tmp_path, fake_client_factory):
    client = fake_client_factory([json.dumps(SAMPLE_PROFILE, ensure_ascii=False)]
                                 + [f"답변{i}\n둘째줄 | 파이프" for i in range(5)])
    out = tmp_path / "eval.md"
    md = run_eval(SAMPLES, out, client=client, model="m", profile_path=tmp_path / "p.json")

    # 프로필 프롬프트에는 앞 15편만 들어감
    prompt = client.calls[0]["messages"][0]["content"]
    assert "일기 15편" in prompt and "[2026-11-15]" in prompt and "[2026-11-16]" not in prompt
    # 남은 5편이 질문으로 쓰이고, 표 행이 5개
    assert len(client.calls) == 6
    rows = [l for l in md.splitlines() if l.startswith("| 2026-11-")]
    assert [r.split(" | ")[0] for r in rows] == [f"| 2026-11-{d}" for d in range(16, 21)]
    assert "답변0<br>둘째줄 \\| 파이프" in md  # 표가 깨지지 않게 변환
    assert out.read_text(encoding="utf-8") == md
