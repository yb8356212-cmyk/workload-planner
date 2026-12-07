from datetime import date, timedelta

import pytest

from src.db import user_repository as users
from src.services import auth_service as auth
from src.services import availability_service as availability
from src.services import conflict_service as conflicts
from src.services import course_service as courses
from src.services import dependency_service as deps
from src.services import task_service as tasks
from src.utils.exceptions import AuthenticationError

TODAY = date(2026, 12, 6)


def due_in(days):
    return (TODAY + timedelta(days=days)).isoformat()


def task(task_id, days, effort=1, spent=0, status="pending", title=None):
    return {"id": task_id, "title": title or f"T{task_id}", "due_date": due_in(days),
            "importance": 3, "estimated_effort": effort, "hours_spent": spent,
            "status": status}


def detect(task_list, edges=(), capacity=4):
    return conflicts.detect_conflicts(task_list, list(edges), lambda d: capacity, TODAY)


def types(found):
    return [c["type"] for c in found]


def only(found, kind):
    return [c for c in found if c["type"] == kind]


# ---------- Koi masla nahi ----------

def test_no_tasks_no_conflicts():
    assert detect([]) == []


def test_healthy_plan_has_no_conflicts():
    assert detect([task(1, 5, effort=2), task(2, 12, effort=3)]) == []


def test_completed_tasks_are_ignored_everywhere():
    done = [task(1, -5, effort=50, status="completed"), task(2, 0, effort=50, status="completed")]
    assert detect(done) == []


# ---------- Overdue ----------

def test_overdue_task_detected():
    found = detect([task(1, -2, title="Lab report"), task(2, 5)])
    overdue = only(found, "overdue")
    assert len(overdue) == 1
    assert overdue[0]["task_ids"] == [1]
    assert overdue[0]["severity"] == "high"
    assert overdue[0]["days_overdue"] == 2
    assert "Lab report" in overdue[0]["message"]


def test_task_due_today_is_not_overdue():
    assert only(detect([task(1, 0, effort=1)]), "overdue") == []


# ---------- Overloaded day ----------

def test_overloaded_day_detected():
    found = detect([task(1, 3, effort=3), task(2, 3, effort=3)])
    assert types(found) == ["overloaded_day"]
    assert found[0]["task_ids"] == [1, 2]
    assert found[0]["total_hours"] == 6.0
    assert found[0]["capacity_hours"] == 4.0
    assert found[0]["severity"] == "medium"


def test_day_exactly_at_capacity_is_fine():
    assert detect([task(1, 3, effort=2), task(2, 3, effort=2)]) == []


def test_zero_capacity_day_with_work_is_overloaded():
    found = detect([task(1, 2, effort=2)], capacity=0)
    assert "overloaded_day" in types(found)
    assert "insufficient_time" in types(found)


def test_overdue_tasks_do_not_count_as_overloaded_day():
    assert only(detect([task(1, -3, effort=20)]), "overloaded_day") == []


# ---------- Insufficient preparation time ----------

def test_insufficient_time_detected():
    # Kal due, 10 ghante ka kaam, aaj + kal = 8 ghante
    found = only(detect([task(1, 1, effort=10)]), "insufficient_time")
    assert len(found) == 1
    assert found[0]["required_hours"] == 10.0
    assert found[0]["available_hours"] == 8.0
    assert found[0]["severity"] == "high"


def test_exactly_enough_time_is_not_a_conflict():
    assert only(detect([task(1, 1, effort=8)]), "insufficient_time") == []


def test_due_today_with_more_work_than_todays_capacity():
    assert len(only(detect([task(1, 0, effort=5)]), "insufficient_time")) == 1


def test_hours_already_spent_reduce_required_time():
    assert only(detect([task(1, 1, effort=10, spent=6)]), "insufficient_time") == []


def test_fully_spent_task_needs_no_time():
    assert only(detect([task(1, 0, effort=4, spent=4, status="in_progress")]),
                "insufficient_time") == []


def test_far_future_deadline_never_insufficient():
    assert only(detect([task(1, 36000, effort=200)]), "insufficient_time") == []


# ---------- Clustered deadlines ----------

def test_three_tasks_within_three_days_is_a_cluster():
    found = only(detect([task(1, 10), task(2, 11), task(3, 12)]), "clustered_deadlines")
    assert len(found) == 1
    assert found[0]["task_ids"] == [1, 2, 3]
    assert found[0]["task_count"] == 3
    assert found[0]["severity"] == "low"


def test_two_tasks_close_together_is_not_a_cluster():
    assert only(detect([task(1, 10), task(2, 11)]), "clustered_deadlines") == []


def test_tasks_spread_out_are_not_a_cluster():
    assert only(detect([task(1, 10), task(2, 12), task(3, 14)]), "clustered_deadlines") == []


def test_long_run_of_deadlines_gives_one_cluster_per_window():
    found = only(detect([task(1, 10), task(2, 11), task(3, 12), task(4, 13)]),
                 "clustered_deadlines")
    assert len(found) == 1
    assert found[0]["task_ids"] == [1, 2, 3]


def test_completed_and_overdue_tasks_do_not_form_clusters():
    items = [task(1, 10), task(2, 11), task(3, 12, status="completed"),
             task(4, -1), task(5, -1), task(6, -1)]
    assert only(detect(items), "clustered_deadlines") == []


# ---------- Dependency conflicts ----------

def test_prerequisite_due_after_dependent_is_a_conflict():
    items = [task(1, 5, title="Final report"), task(2, 8, title="Research")]
    found = only(detect(items, edges=[(1, 2)]), "dependency_deadline")
    assert len(found) == 1
    assert found[0]["task_ids"] == [1, 2]
    assert "Research" in found[0]["message"]
    assert found[0]["severity"] == "high"


def test_dependency_needing_more_time_than_available_is_a_conflict():
    items = [task(1, 1, effort=5), task(2, 1, effort=5)]   # 10h, sirf 8h milenge
    assert len(only(detect(items, edges=[(1, 2)]), "dependency_deadline")) == 1


def test_feasible_dependency_has_no_conflict():
    items = [task(1, 10, effort=2), task(2, 5, effort=2)]
    assert only(detect(items, edges=[(1, 2)]), "dependency_deadline") == []


def test_completed_prerequisite_causes_no_conflict():
    items = [task(1, 5), task(2, 8, status="completed")]
    assert only(detect(items, edges=[(1, 2)]), "dependency_deadline") == []


# ---------- Ordering ----------

def test_conflicts_are_sorted_by_severity_then_date():
    items = [task(1, -1), task(2, 3, effort=3), task(3, 3, effort=3),
             task(4, 10), task(5, 11), task(6, 12)]
    found = detect(items)
    order = [conflicts.SEVERITY_ORDER[c["severity"]] for c in found]
    assert order == sorted(order)
    assert found[0]["type"] == "overdue"
    assert {"overdue", "overloaded_day", "clustered_deadlines"} <= set(types(found))


# ---------- Service level ----------

def _make_user(db_path, name):
    uid = users.create_user(name, f"{name}@example.com", "not-a-real-hash", db_path=db_path)
    return auth.create_token(uid, "student")


def test_get_conflicts_through_service_and_isolation(db_path):
    alice = _make_user(db_path, "alice")
    bob = _make_user(db_path, "bob")
    course = courses.create_course(alice, "Databases", "CS101", db_path)

    def add(title, days, effort):
        return tasks.create_task(alice, course["id"], title, due_in(days), 3, effort,
                                 db_path=db_path)

    late = add("Late lab", -1, 2)
    big = add("Big project", 1, 10)
    final = add("Final report", 3, 2)
    research = add("Research", 6, 2)
    deps.add_dependency(alice, final["id"], research["id"], db_path)

    found = conflicts.get_conflicts(alice, TODAY, db_path)
    kinds = set(types(found))
    assert {"overdue", "insufficient_time", "overloaded_day", "dependency_deadline"} <= kinds
    assert only(found, "overdue")[0]["task_ids"] == [late["id"]]
    assert big["id"] in only(found, "insufficient_time")[0]["task_ids"]

    assert conflicts.get_conflicts(bob, TODAY, db_path) == []


def test_availability_changes_conflicts(db_path):
    alice = _make_user(db_path, "alice")
    course = courses.create_course(alice, "Databases", "CS101", db_path)
    tasks.create_task(alice, course["id"], "Project", due_in(2), 3, 14, db_path=db_path)
    assert "insufficient_time" in types(conflicts.get_conflicts(alice, TODAY, db_path))
    availability.set_default_hours(alice, 8, db_path)       # 3 din x 8 = 24h (pehle 3 x 4 = 12h)
    assert "insufficient_time" not in types(conflicts.get_conflicts(alice, TODAY, db_path))


@pytest.mark.parametrize("bad_token", [None, "", "garbage"])
def test_get_conflicts_requires_valid_token(db_path, bad_token):
    with pytest.raises(AuthenticationError):
        conflicts.get_conflicts(bad_token, TODAY, db_path)