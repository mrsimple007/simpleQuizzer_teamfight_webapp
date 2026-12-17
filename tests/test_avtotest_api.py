"""Avtotest in the mini app: pass rule, events, picture cache and type."""
import avtotest_api as a


def test_image_cache_keeps_under_budget(monkeypatch):
    monkeypatch.setattr(a, "IMAGE_CACHE_BYTES", 100)
    a._images.clear()
    a._images_size = 0
    for i in range(10):
        a._remember(f"f{i}", b"x" * 30)
    assert a._images_size <= 100 and list(a._images) == ["f7", "f8", "f9"]


def test_open_logged_once_a_day(monkeypatch):
    calls = []
    monkeypatch.setattr(a.asyncio, "ensure_future", lambda coro: (calls.append(1), coro.close()) and _Done())
    a._open_day = ""
    a.log_event(1, "open", "uz")
    a.log_event(1, "open", "uz")
    a.log_event(1, "exam", "uz")
    assert len(calls) == 2


class _Done:
    def add_done_callback(self, fn):
        pass


def test_exam_passed():
    assert a.exam_passed(18, 20) and not a.exam_passed(17, 20) and not a.exam_passed(0, 0)


def test_events_only_for_avtotest_quizzes(monkeypatch):
    logged = []
    monkeypatch.setattr(a, "log_event", lambda *args, **kw: logged.append((args, kw)))
    a.log_quiz_event({"id": "q1", "quiz_data": {"title": "x"}}, 5, "ticket")
    assert logged == []
    a.log_quiz_event({"id": "q2", "quiz_data": {"avtotest": {"lang": "ru", "ticket": 7}}}, 5, "finish", score=9, total=10)
    assert logged == [((5, "finish", "ru"), {"quiz_id": "q2", "exam": False, "ticket": 7, "score": 9, "total": 10})]


def test_image_type():
    assert a._image_response(b"\x89PNG\r\n\x1a\nxx").media_type == "image/png"
    assert a._image_response(b"\xff\xd8\xff").media_type == "image/jpeg"


def test_lang_falls_back_to_uz():
    assert a._lang("ru") == "ru" and a._lang("en") == "uz" and a._lang(None) == "uz"
