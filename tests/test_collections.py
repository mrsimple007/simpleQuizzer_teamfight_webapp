"""📚 Collections in the app: the parts screen, "next part" and others' collections in the library."""
import library_api as lib

CID = "0f8fad5b-d9cb-469f-a165-70867728950e"


def row(parts=("a", "b", "c"), sizes=(50, 50, 20), owner=1, **kw):
    return {"id": CID, "user_id": owner, "title": "Biologiya", "part_ids": list(parts),
            "part_sizes": list(sizes) if sizes is not None else None, "quiz_time": 30,
            "total_questions": 120, **kw}


def test_collection_id_must_be_a_uuid():
    assert lib.is_collection_id(CID)
    assert not lib.is_collection_id("")
    assert not lib.is_collection_id("abc")
    assert not lib.is_collection_id(CID + "' or 1=1")


def test_sizes_from_row_else_from_quizzes():
    assert lib.part_sizes_of(row(), {}) == [50, 50, 20]
    assert lib.part_sizes_of(row(sizes=None), {"a": 10, "c": 5}) == [10, 0, 5]
    assert lib.part_sizes_of(row(sizes=(1, 2)), {"a": 3, "b": 3, "c": 3}) == [3, 3, 3]   # length mismatch


def test_best_percents_takes_the_best_try():
    best = lib.best_percents([
        {"quiz_id": "a", "score": 20, "total_questions": 50},
        {"quiz_id": "a", "score": 45, "total_questions": 50},
        {"quiz_id": "b", "score": 3, "total_questions": 0},      # broken row: skipped
    ])
    assert best == {"a": 90}


def test_view_ranges_states_and_next():
    v = lib.collection_view(row(), 2, [50, 50, 20],
                            progress={"b": {"answers": {"0": [1], "1": [0]}, "finished_at": None}},
                            best={"a": 84})
    a, b, c = v["parts"]
    assert (a["from"], a["to"], b["from"], b["to"], c["from"], c["to"]) == (1, 50, 51, 100, 101, 120)
    assert a["done"] and a["best"] == 84
    assert not b["done"] and b["answered"] == 2
    assert v["next"] == "b"                      # the started part before the untouched one
    assert v["done"] == 1 and v["avg"] == 84 and v["is_owner"] is False


def test_view_next_is_first_untouched_then_none():
    v = lib.collection_view(row(), 1, [50, 50, 20], progress={}, best={"a": 70})
    assert v["next"] == "b" and v["is_owner"] is True
    v = lib.collection_view(row(), 1, [50, 50, 20], progress={"c": {"answers": {}, "finished_at": "2026-12-22"}},
                            best={"a": 70, "b": 90})
    assert v["next"] is None and v["done"] == 3 and v["avg"] == 80


def test_view_unknown_size_has_no_range():
    v = lib.collection_view(row(sizes=None), 1, [0, 10, 10], progress={"a": {"answers": {"0": [1]}}}, best={})
    assert v["parts"][0]["from"] is None and v["parts"][0]["answered"] == 1
    assert v["parts"][1]["from"] == 1 and v["total"] == 120


def test_part_position():
    assert lib.part_position(row(), "a") == {"id": CID, "title": "Biologiya", "n": 1, "parts": 3, "next": "b"}
    assert lib.part_position(row(), "c")["next"] is None
    assert lib.part_position(row(), "zzz") is None


def test_opened_ids_newest_first_no_repeats_no_mine():
    ev = [{"collection_id": "x"}, {"collection_id": "mine"}, {"collection_id": "y"},
          {"collection_id": "x"}, {"collection_id": None}, {"collection_id": "z"}]
    assert lib.opened_ids(ev, {"mine"}, 10) == ["x", "y", "z"]
    assert lib.opened_ids(ev, {"mine"}, 2) == ["x", "y"]


def test_collection_item_marks_mine():
    c = {"id": CID, "title": "T", "total_questions": 5, "part_ids": ["a"], "created_at": "2026-12-22"}
    assert lib.collection_item(c, False) == {"id": CID, "title": "T", "total": 5, "parts": ["a"],
                                             "created_at": "2026-12-22", "mine": False}
