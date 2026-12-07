from datetime import date, timedelta

import pytest

from src.db import user_repository as users
from src.services import auth_service as auth
from src.services import course_service as courses
from src.services import priority_service as priority
from src.services import task_service as tasks
from src.utils.exceptions import AuthenticationError, ValidationError

TODAY = date(2026, 12, 6)


def due_in(days):
    return (TODAY + timedelta(days=days)).isoformat()


# ---------- Urgency (U) ----------

@pytest.mark.parametrize("days,expected", [
    (-5, 5), (0, 5), (1, 4), (2, 4), (3, 3), (5, 3), (6, 2), (10, 2), (11, 1), (365, 1),
])
def test_urgency_score(days, expected):
    assert priority.urgency_score(due_in(days), TODAY) == expected


def test_urgency_invalid_date_rejected():
    with pytest.raises(ValidationError):
        priority.urgency_score("not-a-date", TODAY)


# ---------- Importance (I) ----------

@pytest.mark.parametrize("value", [1, 2, 3, 4, 5])
def test_importance_valid(value):
    assert priority.importance_score(value) == value


@pytest.mark.parametrize("value", [0, 6, -1, "3", 3.5, True, None])
def test_importance_invalid_rejected(value):
    with pytest.raises(ValidationError):
        priority.importance_score(value)


# ---------- Effort (E) ----------

@pytest.mark.parametrize("hours,expected", [
    (0.5, 1), (1, 1), (1.01, 2), (3, 2), (3.5, 3), (6, 3), (6.5, 4), (12, 4), (13, 5), (200, 5),
])
def test_effort_score(hours, expected):
    assert priority.effort_score(hours) == expected


@pytest.mark.parametrize("hours", [0, -1, -0.5, "2", None, True, float("nan"), float("inf")])
def test_effort_invalid_or_negative_rejected(hours):
    with pytest.raises(ValidationError):
        priority.effort_score(hours)


# ---------- Priority score ----------

def test_priority_normal_values():
    # U=3 (3 din), I=4, E=3 (5 ghante): 0.5*3 + 0.3*4 + 0.2*3 = 3.3 -> 66.0
    assert priority.calculate_priority(due_in(3), 4, 5, TODAY) == pytest.approx(66.0)


def test_priority_minimum_value():
    assert priority.calculate_priority(due_in(100), 1, 0.5, TODAY) == pytest.approx(20.0)


def test_priority_maximum_value():
    assert priority.calculate_priority(due_in(-1), 5, 20, TODAY) == pytest.approx(100.0)


def test_priority_rises_with_urgency():
    near = priority.calculate_priority(due_in(1), 3, 2, TODAY)
    far = priority.calculate_priority(due_in(30), 3, 2, TODAY)
    assert near > far


def test_priority_rises_with_importance():
    high = priority.calculate_priority(due_in(7), 5, 2, TODAY)
    low = priority.calculate_priority(due_in(7), 1, 2, TODAY)
    assert high > low


def test_priority_rises_with_effort():
    big = priority.calculate_priority(due_in(7), 3, 15, TODAY)
    small = priority.calculate_priority(due_in(7), 3, 0.5, TODAY)
    assert big > small


@pytest.mark.parametrize("importance,effort", [(0, 2), (6, 2), (3, 0), (3, -4), (3, "x")])
def test_priority_invalid_input_rejected(importance, effort):
    with pytest.raises(ValidationError):
        priority.calculate_priority(due_in(3), importance, effort, TODAY)


def test_priority_negative_effort_rejected():
    with pytest.raises(ValidationError):
        priority.calculate_priority(due_in(3), 3, -2, TODAY)


# ---------- Ranking ----------

def task(task_id, days, importance, effort, status="pending", spent=0):
    return {"id": task_id, "title": f"T{task_id}", "due_date": due_in(days),
            "importance": importance, "estimated_effort": effort,
            "hours_spent": spent, "status": status}


def test_rank_orders_by_priority_descending():
    ranked = priority.rank_tasks([
        task(1, 30, 2, 1),    # kam priority
        task(2, 1, 5, 8),     # sab se zyada
        task(3, 4, 3, 2),     # beech ki
    ], TODAY)
    assert [t["id"] for t in ranked] == [2, 3, 1]
    scores = [t["priority_score"] for t in ranked]
    assert scores == sorted(scores, reverse=True)


def test_rank_excludes_completed_tasks():
    ranked = priority.rank_tasks([task(1, 1, 5, 2, status="completed"), task(2, 5, 3, 2)], TODAY)
    assert [t["id"] for t in ranked] == [2]


def test_rank_empty_list():
    assert priority.rank_tasks([], TODAY) == []


def test_rank_ties_broken_by_due_date_then_id():
    # Teeno ka score same hai (U=1, I=3, E=2), is liye due date phir id se tartib banta hai
    ranked = priority.rank_tasks([task(7, 20, 3, 2), task(5, 20, 3, 2), task(6, 15, 3, 2)], TODAY)
    assert len({t["priority_score"] for t in ranked}) == 1
    assert [t["id"] for t in ranked] == [6, 5, 7]


def test_rank_adds_score_details_and_overdue_flag():
    ranked = priority.rank_tasks([task(1, -2, 4, 3), task(2, 5, 4, 3)], TODAY)
    by_id = {t["id"]: t for t in ranked}
    assert by_id[1]["is_overdue"] is True
    assert by_id[2]["is_overdue"] is False
    assert by_id[1]["urgency"] == 5
    assert by_id[2]["urgency"] == 3
    assert "priority_score" in by_id[1] and "effort_score" in by_id[1]


def test_rank_uses_remaining_effort():
    ranked = priority.rank_tasks([task(1, 7, 3, 10, spent=9.5)], TODAY)
    assert ranked[0]["remaining_effort"] == pytest.approx(0.5)
    assert ranked[0]["effort_score"] == 1


def test_rank_handles_task_with_all_effort_already_spent():
    ranked = priority.rank_tasks([task(1, 7, 3, 4, status="in_progress", spent=4)], TODAY)
    assert ranked[0]["remaining_effort"] == 0
    assert ranked[0]["effort_score"] == 1


# ---------- Service level (token ke saath) ----------

def _make_user(db_path, name):
    uid = users.create_user(name, f"{name}@example.com", "not-a-real-hash", db_path=db_path)
    return auth.create_token(uid, "student")


def test_get_prioritized_tasks_through_service(db_path):
    alice = _make_user(db_path, "alice")
    bob = _make_user(db_path, "bob")
    course = courses.create_course(alice, "Databases", "CS101", db_path)

    def add(title, days, importance, effort):
        return tasks.create_task(alice, course["id"], title, due_in(days), importance,
                                 effort, db_path=db_path)

    far_small = add("Far small", 30, 2, 1)       # 26.0
    urgent_big = add("Urgent big", 1, 5, 8)      # 86.0
    medium = add("Medium", 4, 3, 2)              # 56.0
    done = add("Already done", 1, 5, 2)
    tasks.update_task(alice, done["id"], db_path=db_path, status="completed")

    ranked = priority.get_prioritized_tasks(alice, TODAY, db_path)
    assert [t["id"] for t in ranked] == [urgent_big["id"], medium["id"], far_small["id"]]
    assert ranked[0]["priority_score"] == pytest.approx(86.0)
    assert ranked[1]["priority_score"] == pytest.approx(56.0)
    assert ranked[2]["priority_score"] == pytest.approx(26.0)

    assert priority.get_prioritized_tasks(bob, TODAY, db_path) == []


@pytest.mark.parametrize("bad_token", [None, "", "garbage"])
def test_get_prioritized_tasks_requires_valid_token(db_path, bad_token):
    with pytest.raises(AuthenticationError):
        priority.get_prioritized_tasks(bad_token, TODAY, db_path)