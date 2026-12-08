from datetime import date, timedelta

import pytest

from src.db import user_repository as users
from src.services import analytics_service as analytics
from src.services import auth_service as auth
from src.services import course_service as courses
from src.services import task_service as tasks
from src.utils.exceptions import AuthenticationError

TODAY = date(2026, 12, 6)


def due_in(days):
    return (TODAY + timedelta(days=days)).isoformat()


def task(task_id, days, effort, status="pending", spent=0, course_id=1, code="CS101"):
    return {"id": task_id, "course_id": course_id, "course_code": code,
            "course_name": f"Course {code}", "title": f"T{task_id}",
            "due_date": due_in(days), "estimated_effort": effort,
            "hours_spent": spent, "status": status}


# ---------- Pure calculation ----------

def test_empty_task_list_gives_zeros():
    result = analytics.calculate_progress([], TODAY)
    assert result["total_tasks"] == 0
    assert result["completed_tasks"] == 0
    assert result["pending_tasks"] == 0
    assert result["overdue_tasks"] == 0
    assert result["remaining_hours"] == 0
    assert result["completion_percentage"] == 0.0
    assert result["effort_completion_percentage"] == 0.0
    assert result["by_course"] == []


def test_counts_and_percentages():
    items = [
        task(1, 5, 2, status="completed"),
        task(2, 5, 2, status="completed"),
        task(3, 5, 4, status="in_progress", spent=1),
        task(4, 5, 2),
    ]
    result = analytics.calculate_progress(items, TODAY)
    assert result["total_tasks"] == 4
    assert result["completed_tasks"] == 2
    assert result["pending_tasks"] == 2
    assert result["in_progress_tasks"] == 1
    assert result["completion_percentage"] == 50.0


def test_remaining_hours_uses_spent_time_and_ignores_completed():
    items = [
        task(1, 5, 10, status="completed"),
        task(2, 5, 6, status="in_progress", spent=2.5),
        task(3, 5, 3),
        task(4, 5, 4, status="in_progress", spent=9),     # zyada kaam kiya, baqi 0
    ]
    assert analytics.calculate_progress(items, TODAY)["remaining_hours"] == 6.5


def test_effort_based_completion_percentage():
    items = [
        task(1, 5, 6, status="completed"),                # 6h poore
        task(2, 5, 4, status="in_progress", spent=2),     # 2h hue
        task(3, 5, 10),                                   # 0h hue
    ]
    result = analytics.calculate_progress(items, TODAY)
    assert result["total_estimated_hours"] == 20.0
    assert result["effort_completion_percentage"] == 40.0     # 8 / 20


def test_overdue_counts_only_open_tasks_past_deadline():
    items = [
        task(1, -2, 1),                                   # overdue
        task(2, -1, 1, status="in_progress"),             # overdue
        task(3, -5, 1, status="completed"),               # complete, overdue nahi
        task(4, 0, 1),                                    # aaj due, overdue nahi
        task(5, 3, 1),
    ]
    assert analytics.calculate_progress(items, TODAY)["overdue_tasks"] == 2


def test_everything_completed_is_100_percent():
    items = [task(1, 5, 2, status="completed"), task(2, 5, 3, status="completed")]
    result = analytics.calculate_progress(items, TODAY)
    assert result["completion_percentage"] == 100.0
    assert result["effort_completion_percentage"] == 100.0
    assert result["remaining_hours"] == 0


def test_percentages_are_rounded_to_one_decimal():
    items = [task(1, 5, 1, status="completed"), task(2, 5, 1), task(3, 5, 1)]
    assert analytics.calculate_progress(items, TODAY)["completion_percentage"] == 33.3


def test_progress_is_grouped_by_course_and_sorted_by_code():
    items = [
        task(1, 5, 2, status="completed", course_id=2, code="CS202"),
        task(2, -1, 3, course_id=2, code="CS202"),
        task(3, 5, 4, course_id=1, code="CS101"),
    ]
    result = analytics.calculate_progress(items, TODAY)
    assert [c["course_code"] for c in result["by_course"]] == ["CS101", "CS202"]
    cs101, cs202 = result["by_course"]
    assert cs101["total_tasks"] == 1 and cs101["completion_percentage"] == 0.0
    assert cs101["remaining_hours"] == 4.0
    assert cs202["total_tasks"] == 2 and cs202["completed_tasks"] == 1
    assert cs202["overdue_tasks"] == 1
    assert cs202["completion_percentage"] == 50.0
    assert cs202["course_name"] == "Course CS202"
    assert result["total_tasks"] == 3


# ---------- Service level: data se nikalta hai, hard-coded nahi ----------

def _make_user(db_path, name):
    uid = users.create_user(name, f"{name}@example.com", "not-a-real-hash", db_path=db_path)
    return auth.create_token(uid, "student")


def test_progress_changes_when_data_changes_and_is_private(db_path):
    alice = _make_user(db_path, "alice")
    bob = _make_user(db_path, "bob")
    course = courses.create_course(alice, "Databases", "CS101", db_path)
    first = tasks.create_task(alice, course["id"], "Lab", due_in(-1), 3, 2, db_path=db_path)
    tasks.create_task(alice, course["id"], "Quiz", due_in(4), 3, 3, db_path=db_path)

    before = analytics.get_progress(alice, TODAY, db_path)
    assert before["total_tasks"] == 2
    assert before["completed_tasks"] == 0
    assert before["overdue_tasks"] == 1
    assert before["remaining_hours"] == 5.0

    tasks.update_task(alice, first["id"], db_path=db_path, status="completed")
    after = analytics.get_progress(alice, TODAY, db_path)
    assert after["completed_tasks"] == 1
    assert after["overdue_tasks"] == 0
    assert after["remaining_hours"] == 3.0
    assert after["completion_percentage"] == 50.0
    assert after["by_course"][0]["course_code"] == "CS101"

    tasks.update_task(alice, first["id"], db_path=db_path, status="pending", hours_spent=1)
    assert analytics.get_progress(alice, TODAY, db_path)["remaining_hours"] == 4.0

    bob_view = analytics.get_progress(bob, TODAY, db_path)
    assert bob_view["total_tasks"] == 0
    assert bob_view["by_course"] == []


@pytest.mark.parametrize("bad_token", [None, "", "garbage"])
def test_progress_requires_valid_token(db_path, bad_token):
    with pytest.raises(AuthenticationError):
        analytics.get_progress(bad_token, TODAY, db_path)