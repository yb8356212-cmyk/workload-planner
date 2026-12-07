from datetime import date

import pytest

from src.db import user_repository as users
from src.services import auth_service as auth
from src.services import availability_service as availability
from src.services import course_service as courses
from src.services import task_service as tasks
from src.services import workload_service as workload
from src.utils.exceptions import AuthenticationError, ValidationError
from src.utils.helpers import parse_date, remaining_effort, week_start


def t(effort, status="pending", spent=0, due="2026-12-10"):
    return {"status": status, "estimated_effort": effort, "hours_spent": spent, "due_date": due}


# ---------- calculate_workload ----------

def test_workload_totals_and_free_hours():
    result = workload.calculate_workload([t(3), t(2.5)], 6)
    assert result["total_hours"] == 5.5
    assert result["capacity_hours"] == 6.0
    assert result["free_hours"] == 0.5
    assert result["overload_hours"] == 0.0
    assert result["utilization_percent"] == 91.7
    assert result["overloaded"] is False
    assert result["task_count"] == 2


def test_workload_capacity_exceeded():
    result = workload.calculate_workload([t(3), t(2.5)], 5)
    assert result["overloaded"] is True
    assert result["overload_hours"] == 0.5
    assert result["free_hours"] == 0.0
    assert result["utilization_percent"] == 110.0


def test_workload_exactly_at_capacity_is_not_overloaded():
    assert workload.calculate_workload([t(2), t(2)], 4)["overloaded"] is False


def test_workload_empty_task_list():
    result = workload.calculate_workload([], 4)
    assert result["total_hours"] == 0
    assert result["task_count"] == 0
    assert result["overloaded"] is False
    assert result["free_hours"] == 4.0


def test_workload_zero_available_hours_with_tasks():
    result = workload.calculate_workload([t(1)], 0)
    assert result["overloaded"] is True
    assert result["overload_hours"] == 1.0
    assert result["utilization_percent"] is None


def test_workload_zero_hours_and_no_tasks_is_fine():
    result = workload.calculate_workload([], 0)
    assert result["overloaded"] is False
    assert result["utilization_percent"] is None


def test_workload_ignores_completed_tasks():
    result = workload.calculate_workload([t(5, status="completed"), t(2)], 4)
    assert result["total_hours"] == 2.0
    assert result["task_count"] == 1


def test_workload_uses_remaining_effort():
    assert workload.calculate_workload([t(10, spent=7)], 4)["total_hours"] == 3.0
    assert workload.calculate_workload([t(4, spent=9)], 4)["total_hours"] == 0.0


@pytest.mark.parametrize("capacity", [-1, float("nan"), "4", None, True])
def test_workload_invalid_capacity_rejected(capacity):
    with pytest.raises(ValidationError):
        workload.calculate_workload([t(1)], capacity)


# ---------- Day / week ----------

def test_tasks_due_on_filters_by_day_and_status():
    items = [t(1, due="2026-12-10"), t(2, due="2026-12-11"),
             t(3, due="2026-12-10", status="completed")]
    assert len(workload.tasks_due_on(items, "2026-12-10")) == 1
    assert len(workload.tasks_due_on(items, date(2026, 12, 11))) == 1
    assert workload.tasks_due_on(items, "2026-12-12") == []


def test_day_workload():
    result = workload.day_workload([t(5, due="2026-12-10")], "2026-12-10", 4)
    assert result["day"] == "2026-12-10"
    assert result["overloaded"] is True
    assert result["overload_hours"] == 1.0


def test_week_start_is_monday():
    assert week_start(date(2026, 12, 6)) == date(2026, 11, 30)   # Sunday
    assert week_start("2026-11-30") == date(2026, 11, 30)        # Monday
    assert week_start("2026-12-03") == date(2026, 11, 30)        # Thursday


def test_week_workload_finds_overloaded_days():
    items = [
        t(5, due="2026-12-01"),   # Tuesday, capacity 4 -> overloaded
        t(2, due="2026-12-03"),
        t(9, due="2026-12-07"),   # agle hafte ka hai, shamil nahi hona chahiye
    ]
    result = workload.week_workload(items, date(2026, 12, 6), lambda d: 4)
    assert result["week_start"] == "2026-11-30"
    assert result["week_end"] == "2026-12-06"
    assert len(result["days"]) == 7
    assert result["total_hours"] == 7.0
    assert result["capacity_hours"] == 28.0
    assert result["overloaded"] is False
    assert result["overloaded_days"] == ["2026-12-01"]


def test_week_workload_overloaded_overall():
    items = [t(10, due="2026-12-01"), t(10, due="2026-12-02"), t(10, due="2026-12-03")]
    result = workload.week_workload(items, "2026-12-02", lambda d: 2)
    assert result["total_hours"] == 30.0
    assert result["capacity_hours"] == 14.0
    assert result["overloaded"] is True
    assert result["overload_hours"] == 16.0
    assert len(result["overloaded_days"]) == 3


def test_week_workload_with_no_tasks():
    result = workload.week_workload([], "2026-12-02", lambda d: 3)
    assert result["total_hours"] == 0
    assert result["overloaded"] is False
    assert result["overloaded_days"] == []


# ---------- available_hours ----------

def test_available_hours_sums_inclusive_range():
    assert workload.available_hours(lambda d: 4, "2026-12-06", "2026-12-08") == 12.0
    assert workload.available_hours(lambda d: 4, "2026-12-06", "2026-12-06") == 4.0


def test_available_hours_uses_per_day_capacity():
    def capacity(d):
        return 0 if d.weekday() == 6 else 3   # Sunday ko chhutti
    assert workload.available_hours(capacity, "2026-12-06", "2026-12-08") == 6.0


def test_available_hours_end_before_start_is_zero():
    assert workload.available_hours(lambda d: 4, "2026-12-08", "2026-12-06") == 0.0


def test_available_hours_far_future_is_unlimited():
    assert workload.available_hours(lambda d: 4, "2026-12-06", "2099-01-01") == float("inf")


# ---------- helpers ----------

def test_remaining_effort_helper():
    assert remaining_effort(t(5, spent=2)) == 3.0
    assert remaining_effort(t(5, spent=8)) == 0.0
    assert remaining_effort({"estimated_effort": 2}) == 2.0


@pytest.mark.parametrize("bad", ["", "2026/12/10", "tomorrow", None, 20261210])
def test_parse_date_rejects_bad_values(bad):
    with pytest.raises(ValidationError):
        parse_date(bad)


# ---------- Service level: user ka apna data ----------

def _make_user(db_path, name):
    uid = users.create_user(name, f"{name}@example.com", "not-a-real-hash", db_path=db_path)
    return auth.create_token(uid, "student")


def test_day_and_week_workload_through_service(db_path):
    alice = _make_user(db_path, "alice")
    bob = _make_user(db_path, "bob")
    course = courses.create_course(alice, "Databases", "CS101", db_path)
    tasks.create_task(alice, course["id"], "Lab report", "2026-12-10", 3, 3, db_path=db_path)
    tasks.create_task(alice, course["id"], "Quiz prep", "2026-12-10", 4, 2.5, db_path=db_path)
    availability.set_availability(alice, "2026-12-10", 4, db_path)

    day = workload.get_day_workload(alice, "2026-12-10", db_path)
    assert day["total_hours"] == 5.5
    assert day["capacity_hours"] == 4.0
    assert day["overloaded"] is True

    week = workload.get_week_workload(alice, "2026-12-08", db_path)
    assert week["week_start"] == "2026-12-07"
    assert week["overloaded_days"] == ["2026-12-10"]

    # Bob ko Alice ka kaam nazar nahi aata
    bob_day = workload.get_day_workload(bob, "2026-12-10", db_path)
    assert bob_day["total_hours"] == 0
    assert bob_day["overloaded"] is False
    assert bob_day["capacity_hours"] == 4.0


def test_completed_task_removes_load(db_path):
    alice = _make_user(db_path, "alice")
    course = courses.create_course(alice, "Databases", "CS101", db_path)
    task = tasks.create_task(alice, course["id"], "Lab", "2026-12-10", 3, 6, db_path=db_path)
    assert workload.get_day_workload(alice, "2026-12-10", db_path)["overloaded"] is True
    tasks.update_task(alice, task["id"], db_path=db_path, status="completed")
    assert workload.get_day_workload(alice, "2026-12-10", db_path)["total_hours"] == 0


@pytest.mark.parametrize("bad_token", [None, "", "garbage"])
def test_workload_requires_valid_token(db_path, bad_token):
    with pytest.raises(AuthenticationError):
        workload.get_day_workload(bad_token, "2026-12-10", db_path)
    with pytest.raises(AuthenticationError):
        workload.get_week_workload(bad_token, "2026-12-10", db_path)