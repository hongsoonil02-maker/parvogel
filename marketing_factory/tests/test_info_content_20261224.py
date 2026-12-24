"""2026-12-24 정보성 콘텐츠 전환 가드 테스트 (문자열 기반, 외부 의존 없음)."""
import os

CORE = os.path.join(os.path.dirname(__file__), "..", "core")


def _read(name):
    with open(os.path.join(CORE, name), encoding="utf-8") as f:
        return f.read()


def test_info_topics_and_keyword_line():
    s = _read("content_formatter.py")
    assert "INFO_TOPICS" in s
    assert "오늘의 케어 정보" in s
    assert "댓글에 '급여량'" in s
    # 브랜드 분리: 타 브랜드 언급 금지
    assert "몬스멕타" not in s
    assert "100배거" not in s


def test_naver_symptom_keywords():
    s = _read("content_formatter.py")
    for kw in ["강아지 설사", "강아지 구토", "고양이 설사", "고양이 구토"]:
        assert kw in s


def test_threads_empathy_question_type():
    s = _read("threads_generator.py")
    assert '"Type D"' in s
    assert "Type D" in s.split("random.choices")[1][:120]


def test_comment_funnel_dosage_trigger():
    s = _read("comment_funnel.py")
    assert '"급여량"' in s
    assert "https://parvogel.kr/app/" in s
