from datetime import date, timedelta

import pytest

from src.db import user_repository as users
from src.services import auth_service as auth
from src.services import availability_service as availability
from src.services import course_service as courses
from src.services import dependency_service as deps
from src.services import scheduler_service as scheduler
from src.services import task_service as tasks
from src.utils.exceptions import AuthenticationError

TODAY = date(2026, 12, 6)


def due_in(days):
    return (TODAY + timedelta(days=days)).isoformat()


def task(task_id, days, effort, spent=0, status="pending", importance=3, title=None):
    return {"id": task_id, "title": title or f"T{task_id}", "due_date": due_in(days),
            "importance": importance, "estimated_effort": effort, "hours_spent": spent,
            "status": status, "course_code": "CS101"}


def make(task_list, edges=(), capacity=4, **kwargs):
    capacity_for = capacity if callable(capacity) else (lambda d: capacity)
    return scheduler.generate_schedule(task_list, list(edges), capacity_for, TODAY, **kwargs)


def hours_by_task(result):
    totals = {}
    for day in result["days"]:
        for a in day["allocations"]:
            totals[a["task_id"]] = round(totals.get(a["task_id"], 0) + a["hours"], 2)
    return totals


def unscheduled_by_id(result):
    return {u["task_id"]: u for u in result["unscheduled"]}


def sequence(result):
    """[(task_id, day_iso), ...] us tarteeb mein jis mein kaam diya gaya."""
    return [(a["task_id"], day["day"]) for day in result["days"] for a in day["allocations"]]


def check_invariants(result, task_list, capacity_for, edges=()):
    by_id = {t["id"]: t for t in task_list}
    totals = hours_by_task(result)
    unscheduled = unscheduled_by_id(result)

    for day in result["days"]:
        d = date.fromisoformat(day["day"])
        assert day["allocated_hours"] <= capacity_for(d) + 1e-9          # capacity cross nahi
        assert day["allocated_hours"] == pytest.approx(sum(a["hours"] for a in day["allocations"]))
        assert all(a["hours"] > 0 for a in day["allocations"])

    for t in task_list:
        if t["status"] == "completed":
            assert t["id"] not in totals and t["id"] not in unscheduled
            continue
        need = round(max(t["estimated_effort"] - t["hours_spent"], 0), 2)
        got = totals.get(t["id"], 0)
        left = unscheduled[t["id"]]["unscheduled_hours"] if t["id"] in unscheduled else 0
        assert got + left == pytest.approx(need)                         # kuch ghayab nahi, zyada nahi
        assert got <= need + 1e-9

    for day in result["days"]:                                            # deadline ke baad kaam nahi
        for a in day["allocations"]:
            due = date.fromisoformat(by_id[a["task_id"]]["due_date"])
            if due >= TODAY:
                assert date.fromisoformat(day["day"]) <= due

    seq = sequence(result)                                                # prerequisite pehle
    for task_id, prerequisite_id in edges:
        task_positions = [i for i, (t, _) in enumerate(seq) if t == task_id]
        prereq_positions = [i for i, (t, _) in enumerate(seq) if t == prerequisite_id]
        if task_positions and prereq_positions:
            assert min(task_positions) > max(prereq_positions)


# ---------- Basic ----------

def test_empty_task_list():
    result = make([])
    assert result["days"] == []
    assert result["unscheduled"] == []
    assert result["total_allocated_hours"] == 0.0


def test_only_completed_tasks_gives_empty_schedule():
    result = make([task(1, 3, 5, status="completed")])
    assert result["days"] == [] and result["unscheduled"] == []


def test_single_task_is_spread_over_days_within_capacity():
    result = make([task(1, 3, 6)])
    assert [(d["day"], d["allocated_hours"]) for d in result["days"]] == [
        (due_in(0), 4.0), (due_in(1), 2.0)]
    assert result["unscheduled"] == []
    assert result["scheduled_task_ids"] == [1]
    assert result["total_allocated_hours"] == 6.0


def test_hours_already_spent_reduce_allocation():
    result = make([task(1, 5, 10, spent=6)])
    assert hours_by_task(result) == {1: 4.0}


def test_task_with_no_remaining_effort_is_not_scheduled_or_reported():
    result = make([task(1, 5, 4, spent=4, status="in_progress")])
    assert result["days"] == [] and result["unscheduled"] == []


def test_fractional_hours_are_handled():
    result = make([task(1, 3, 2.5), task(2, 3, 3.25)], capacity=3)
    check_invariants(result, [task(1, 3, 2.5), task(2, 3, 3.25)], lambda d: 3)
    assert result["unscheduled"] == []


# ---------- Capacity ----------

def test_never_exceeds_capacity_with_many_tasks_and_uneven_days():
    items = [task(i, 2 + i, 1.5 + i % 3, importance=1 + i % 5) for i in range(1, 11)]

    def capacity(d):
        return 0 if d.weekday() in (4, 5) else 3.5     # Jumma aur Hafta chhutti

    result = make(items, capacity=capacity)
    check_invariants(result, items, capacity)
    assert all(date.fromisoformat(d["day"]).weekday() not in (4, 5) for d in result["days"])


def test_zero_capacity_everywhere_reports_everything_unscheduled():
    result = make([task(1, 2, 2)], capacity=0)
    assert result["days"] == []
    assert unscheduled_by_id(result)[1]["unscheduled_hours"] == 2.0
    assert unscheduled_by_id(result)[1]["reason"] == scheduler.REASON_CAPACITY


def test_capacity_with_extra_decimals_is_never_exceeded():
    result = make([task(1, 3, 10)], capacity=2.555)
    assert all(d["allocated_hours"] <= 2.555 for d in result["days"])


# ---------- Ordering rules ----------

def test_earlier_deadline_goes_first():
    result = make([task(1, 5, 4), task(2, 2, 4)])
    assert sequence(result)[0][0] == 2


def test_higher_priority_breaks_deadline_ties():
    low = task(1, 4, 4, importance=1)
    high = task(2, 4, 4, importance=5)
    assert sequence(make([low, high]))[0][0] == 2


def test_overdue_task_is_scheduled_first_and_asap():
    result = make([task(1, -3, 2), task(2, 1, 3)])
    assert sequence(result)[0] == (1, due_in(0))
    assert result["unscheduled"] == []


def test_large_overdue_task_is_still_scheduled_not_dropped():
    result = make([task(1, -3, 10)])
    assert hours_by_task(result) == {1: 10.0}
    assert result["unscheduled"] == []


# ---------- Unschedulable tasks are reported ----------

def test_task_that_cannot_fit_is_reported_with_partial_hours():
    result = make([task(1, 1, 20)])
    report = unscheduled_by_id(result)[1]
    assert report["allocated_hours"] == 8.0           # aaj aur kal: 4 + 4
    assert report["unscheduled_hours"] == 12.0
    assert report["reason"] == scheduler.REASON_CAPACITY
    assert "T1" in report["message"]
    assert result["scheduled_task_ids"] == []


def test_task_due_today_only_gets_todays_capacity():
    result = make([task(1, 0, 5)])
    assert hours_by_task(result) == {1: 4.0}
    assert unscheduled_by_id(result)[1]["unscheduled_hours"] == 1.0


def test_earlier_tasks_are_served_first_when_overloaded():
    items = [task(1, 1, 8), task(2, 1, 8)]          # 16h chahiye, 8h milenge, dono kal due
    result = make(items)
    assert hours_by_task(result) == {1: 8.0}
    assert unscheduled_by_id(result)[2]["unscheduled_hours"] == 8.0
    check_invariants(result, items, lambda d: 4)


def test_task_beyond_planning_window_is_reported():
    items = [task(1, 100, 500)]
    result = make(items, horizon_days=10)
    assert hours_by_task(result) == {1: 40.0}
    assert unscheduled_by_id(result)[1]["reason"] == scheduler.REASON_WINDOW
    assert result["end"] == due_in(9)


# ---------- Dependencies ----------

def test_prerequisite_is_scheduled_before_its_dependent():
    items = [task(1, 5, 2, title="Final"), task(2, 5, 2, title="Research")]
    result = make(items, edges=[(1, 2)])
    assert sequence(result) == [(2, due_in(0)), (1, due_in(0))]
    check_invariants(result, items, lambda d: 4, edges=[(1, 2)])


def test_dependent_with_higher_priority_still_waits():
    items = [task(1, 5, 2, importance=5), task(2, 5, 2, importance=1)]
    assert [t for t, _ in sequence(make(items, edges=[(1, 2)]))] == [2, 1]


def test_prerequisite_due_later_is_pulled_forward_to_meet_dependent_deadline():
    items = [task(1, 3, 2), task(2, 9, 2)]      # task 1 ko task 2 chahiye, par task 2 ki deadline baad ki
    result = make(items, edges=[(1, 2)])
    assert [t for t, _ in sequence(result)] == [2, 1]
    assert result["unscheduled"] == []


def test_dependent_is_blocked_when_prerequisite_cannot_finish():
    items = [task(1, 2, 2, title="Report"), task(2, 2, 20, title="Research")]
    result = make(items, edges=[(1, 2)])
    report = unscheduled_by_id(result)
    assert report[1]["reason"] == scheduler.REASON_BLOCKED
    assert report[1]["allocated_hours"] == 0.0
    assert report[2]["reason"] == scheduler.REASON_CAPACITY
    check_invariants(result, items, lambda d: 4, edges=[(1, 2)])


def test_dependent_is_blocked_when_prerequisite_finishes_after_its_deadline():
    items = [task(1, 2, 2), task(2, 10, 30)]    # prerequisite din 8 mein khatam hota hai
    result = make(items, edges=[(1, 2)])
    report = unscheduled_by_id(result)
    assert report[1]["reason"] == scheduler.REASON_BLOCKED
    assert 2 not in report                       # prerequisite apni deadline tak mukammal ho gaya
    assert 2 in result["scheduled_task_ids"]


def test_completed_prerequisite_does_not_block():
    items = [task(1, 5, 2), task(2, 5, 2, status="completed")]
    result = make(items, edges=[(1, 2)])
    assert hours_by_task(result) == {1: 2.0}
    assert result["unscheduled"] == []


def test_dependency_chain_is_scheduled_in_order():
    items = [task(1, 6, 1), task(2, 6, 1), task(3, 6, 1)]
    edges = [(1, 2), (2, 3)]                     # 1 depends on 2, 2 depends on 3
    assert [t for t, _ in sequence(make(items, edges=edges))] == [3, 2, 1]


def test_circular_input_does_not_hang_and_reports_both():
    items = [task(1, 5, 2), task(2, 5, 2)]
    result = make(items, edges=[(1, 2), (2, 1)])
    assert result["days"] == []
    assert set(unscheduled_by_id(result)) == {1, 2}


# ---------- Service level ----------

def _make_user(db_path, name):
    uid = users.create_user(name, f"{name}@example.com", "not-a-real-hash", db_path=db_path)
    return auth.create_token(uid, "student")


def test_get_schedule_through_service_respects_availability_and_dependencies(db_path):
    alice = _make_user(db_path, "alice")
    bob = _make_user(db_path, "bob")
    course = courses.create_course(alice, "Databases", "CS101", db_path)
    final = tasks.create_task(alice, course["id"], "Final report", due_in(5), 4, 3, db_path=db_path)
    research = tasks.create_task(alice, course["id"], "Research", due_in(5), 3, 3, db_path=db_path)
    deps.add_dependency(alice, final["id"], research["id"], db_path)
    availability.set_default_hours(alice, 2, db_path)
    availability.set_availability(alice, due_in(0), 1, db_path)

    result = scheduler.get_schedule(alice, TODAY, db_path)
    assert result["unscheduled"] == []
    assert result["days"][0]["day"] == due_in(0)
    assert result["days"][0]["capacity_hours"] == 1.0
    assert all(d["allocated_hours"] <= d["capacity_hours"] for d in result["days"])
    assert all(d["allocated_hours"] <= 2.0 for d in result["days"][1:])
    seq = [t for t, _ in sequence(result)]
    assert seq.index(research["id"]) < seq.index(final["id"])
    assert result["days"][0]["allocations"][0]["course_code"] == "CS101"
    assert hours_by_task(result) == {research["id"]: 3.0, final["id"]: 3.0}

    empty = scheduler.get_schedule(bob, TODAY, db_path)
    assert empty["days"] == [] and empty["unscheduled"] == []


def test_completing_a_task_changes_the_schedule(db_path):
    alice = _make_user(db_path, "alice")
    course = courses.create_course(alice, "Databases", "CS101", db_path)
    t1 = tasks.create_task(alice, course["id"], "A", due_in(3), 3, 2, db_path=db_path)
    tasks.create_task(alice, course["id"], "B", due_in(3), 3, 2, db_path=db_path)
    assert scheduler.get_schedule(alice, TODAY, db_path)["total_allocated_hours"] == 4.0
    tasks.update_task(alice, t1["id"], db_path=db_path, status="completed")
    assert scheduler.get_schedule(alice, TODAY, db_path)["total_allocated_hours"] == 2.0


@pytest.mark.parametrize("bad_token", [None, "", "garbage"])
def test_get_schedule_requires_valid_token(db_path, bad_token):
    with pytest.raises(AuthenticationError):
        scheduler.get_schedule(bad_token, TODAY, db_path)