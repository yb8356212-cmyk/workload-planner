import pytest

from src.db import user_repository as users
from src.services import auth_service as auth
from src.services import course_service as courses
from src.services import dependency_service as deps
from src.services import task_service as tasks
from src.utils.exceptions import AuthenticationError
from ui import formatting


def task(task_id, title="Task", course_id=1, code="CS101", status="pending", due="2026-12-20"):
    return {"id": task_id, "title": title, "course_id": course_id, "course_code": code,
            "due_date": due, "importance": 3, "estimated_effort": 2.0,
            "hours_spent": 0.5, "status": status}


# ---------- Labels ----------

def test_course_label():
    assert formatting.course_label({"code": "CS-301", "name": "Software Engineering"}) == \
        "CS-301 - Software Engineering"


def test_task_label():
    assert formatting.task_label(task(1, "Lab 1", code="CS-301", due="2026-12-10")) == \
        "Lab 1 (CS-301, due 2026-12-10)"


# ---------- Filtering ----------

ITEMS = [
    task(1, course_id=1, status="pending"),
    task(2, course_id=1, status="completed"),
    task(3, course_id=2, code="CS202", status="pending"),
]


def test_no_filter_returns_everything():
    assert [t["id"] for t in formatting.filter_tasks(ITEMS)] == [1, 2, 3]
    assert [t["id"] for t in formatting.filter_tasks(ITEMS, 0, "all")] == [1, 2, 3]
    assert [t["id"] for t in formatting.filter_tasks(ITEMS, None, None)] == [1, 2, 3]


def test_filter_by_course():
    assert [t["id"] for t in formatting.filter_tasks(ITEMS, course_id=2)] == [3]


def test_filter_by_status():
    assert [t["id"] for t in formatting.filter_tasks(ITEMS, status="pending")] == [1, 3]


def test_filter_by_course_and_status():
    assert [t["id"] for t in formatting.filter_tasks(ITEMS, 1, "completed")] == [2]
    assert formatting.filter_tasks(ITEMS, 2, "completed") == []


def test_filter_does_not_change_the_original_list():
    before = list(ITEMS)
    formatting.filter_tasks(ITEMS, 1, "pending")
    assert ITEMS == before


# ---------- Table rows ----------

def test_task_rows_show_readable_values_and_prerequisites():
    items = [task(1, "Final report"), task(2, "Research", status="in_progress")]
    rows = formatting.task_rows(items, items, {1: [2]})
    assert rows[0] == {
        "Title": "Final report", "Course": "CS101", "Due": "2026-12-20", "Importance": 3,
        "Effort (h)": 2.0, "Spent (h)": 0.5, "Status": "Pending", "Needs first": "Research",
    }
    assert rows[1]["Status"] == "In progress"
    assert rows[1]["Needs first"] == ""


def test_task_rows_names_prerequisites_even_when_filtered_out():
    items = [task(1, "Final report"), task(2, "Research", status="completed")]
    visible = formatting.filter_tasks(items, status="pending")
    rows = formatting.task_rows(visible, items, {1: [2]})
    assert len(rows) == 1 and rows[0]["Needs first"] == "Research"


def test_task_rows_lists_several_prerequisites():
    items = [task(1, "Final"), task(2, "A"), task(3, "B")]
    assert formatting.task_rows([items[0]], items, {1: [2, 3]})[0]["Needs first"] == "A, B"


def test_task_rows_empty():
    assert formatting.task_rows([], [], {}) == []


# ---------- Which tasks can become a prerequisite ----------

def test_available_prerequisites_excludes_itself_and_existing_ones():
    items = [task(1), task(2), task(3), task(4)]
    result = formatting.available_prerequisites(items[0], items, [2])
    assert [t["id"] for t in result] == [3, 4]


def test_available_prerequisites_when_alone():
    items = [task(1)]
    assert formatting.available_prerequisites(items[0], items, []) == []


# ---------- prerequisite_map (service) ----------

def _make_user(db_path, name):
    uid = users.create_user(name, f"{name}@example.com", "not-a-real-hash", db_path=db_path)
    return auth.create_token(uid, "student")


def test_prerequisite_map_lists_only_own_dependencies(db_path):
    alice = _make_user(db_path, "alice")
    bob = _make_user(db_path, "bob")
    course = courses.create_course(alice, "Databases", "CS101", db_path)
    a = tasks.create_task(alice, course["id"], "A", "2026-12-20", 3, 2, db_path=db_path)
    b = tasks.create_task(alice, course["id"], "B", "2026-12-20", 3, 2, db_path=db_path)
    c = tasks.create_task(alice, course["id"], "C", "2026-12-20", 3, 2, db_path=db_path)
    deps.add_dependency(alice, a["id"], b["id"], db_path)
    deps.add_dependency(alice, a["id"], c["id"], db_path)
    deps.add_dependency(alice, b["id"], c["id"], db_path)

    mapping = deps.prerequisite_map(alice, db_path)
    assert sorted(mapping[a["id"]]) == sorted([b["id"], c["id"]])
    assert mapping[b["id"]] == [c["id"]]
    assert c["id"] not in mapping
    assert deps.prerequisite_map(bob, db_path) == {}


def test_prerequisite_map_empty_for_new_user(db_path):
    assert deps.prerequisite_map(_make_user(db_path, "alice"), db_path) == {}


@pytest.mark.parametrize("bad_token", [None, "", "garbage"])
def test_prerequisite_map_requires_valid_token(db_path, bad_token):
    with pytest.raises(AuthenticationError):
        deps.prerequisite_map(bad_token, db_path)