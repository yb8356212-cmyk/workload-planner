from datetime import date

import pytest

from seed.seed_data import DEMO_PASSWORD, seed_database
from src.services import analytics_service as analytics
from src.services import auth_service as auth
from src.services import conflict_service as conflicts
from src.services import priority_service as priority
from src.services import scheduler_service as scheduler
from src.services import workload_service as workload
from ui import formatting

TODAY = date(2026, 12, 6)   # ek Sunday


# ---------- Dates ----------

def test_weekday_name():
    assert formatting.weekday_name("2026-12-06") == "Sunday"
    assert formatting.weekday_name("2026-12-07") == "Monday"


# ---------- Priority table ----------

def test_priority_rows_are_numbered_from_one_and_show_the_formula_parts():
    ranked = [
        {"title": "A", "course_code": "CS1", "due_date": "2026-12-07", "priority_score": 90.0,
         "urgency": 4, "importance": 5, "effort_score": 3, "remaining_effort": 5.0,
         "is_overdue": False},
        {"title": "B", "course_code": "CS2", "due_date": "2026-12-01", "priority_score": 60.0,
         "urgency": 5, "importance": 2, "effort_score": 1, "remaining_effort": 0.5,
         "is_overdue": True},
    ]
    rows = formatting.priority_rows(ranked)
    assert [r["Rank"] for r in rows] == [1, 2]
    assert rows[0]["Urgency (U)"] == 4 and rows[0]["Importance (I)"] == 5
    assert rows[0]["Effort (E)"] == 3 and rows[0]["Overdue"] == ""
    assert rows[1]["Overdue"] == "yes"
    assert formatting.priority_rows([]) == []


# ---------- Workload table ----------

def week_with(days):
    return {"days": days}


def day(day_iso, total, capacity, count, overloaded, util):
    return {"day": day_iso, "total_hours": total, "capacity_hours": capacity,
            "task_count": count, "overloaded": overloaded, "utilization_percent": util}


def test_workload_week_rows_status():
    rows = formatting.workload_week_rows(week_with([
        day("2026-12-07", 6, 4, 2, True, 150.0),
        day("2026-12-08", 2, 4, 1, False, 50.0),
        day("2026-12-09", 0, 4, 0, False, 0.0),
        day("2026-12-10", 0, 0, 0, False, None),
    ]))
    assert [r["Status"] for r in rows] == ["Overloaded", "OK", "No work due", "No work due"]
    assert rows[0]["Weekday"] == "Monday"
    assert rows[0]["Used (%)"] == 150.0
    assert rows[3]["Used (%)"] == ""


# ---------- Conflicts ----------

def test_conflict_counts():
    items = [{"type": "overdue"}, {"type": "overloaded_day"}, {"type": "overdue"}]
    assert formatting.conflict_counts(items) == {"overdue": 2, "overloaded_day": 1}
    assert formatting.conflict_counts([]) == {}


def test_every_conflict_type_has_a_label():
    for kind in ("overdue", "insufficient_time", "dependency_deadline",
                 "overloaded_day", "clustered_deadlines"):
        assert kind in formatting.CONFLICT_TYPE_LABELS


# ---------- Schedule tables ----------

SCHEDULE = {
    "days": [
        {"day": "2026-12-07", "capacity_hours": 4.0, "allocated_hours": 4.0,
         "allocations": [{"task_id": 1, "title": "Lab", "course_code": "CS1", "hours": 3.0},
                         {"task_id": 2, "title": "Quiz", "course_code": "CS2", "hours": 1.0}]},
        {"day": "2026-12-08", "capacity_hours": 4.0, "allocated_hours": 2.0,
         "allocations": [{"task_id": 2, "title": "Quiz", "course_code": "CS2", "hours": 2.0}]},
    ],
    "unscheduled": [
        {"task_id": 3, "title": "Big", "due_date": "2026-12-09", "allocated_hours": 1.0,
         "unscheduled_hours": 7.0, "reason": "insufficient_capacity"},
        {"task_id": 4, "title": "Report", "due_date": "2026-12-09", "allocated_hours": 0.0,
         "unscheduled_hours": 2.0, "reason": "blocked_by_prerequisite"},
        {"task_id": 5, "title": "Far", "due_date": "2027-06-01", "allocated_hours": 9.0,
         "unscheduled_hours": 4.0, "reason": "beyond_planning_window"},
    ],
}


def test_schedule_day_rows():
    rows = formatting.schedule_day_rows(SCHEDULE)
    assert [(r["Day"], r["Planned (h)"], r["Available (h)"]) for r in rows] == [
        ("2026-12-07", 4.0, 4.0), ("2026-12-08", 2.0, 4.0)]
    assert rows[0]["Weekday"] == "Monday"


def test_schedule_rows_flatten_every_allocation():
    rows = formatting.schedule_rows(SCHEDULE)
    assert len(rows) == 3
    assert sum(r["Hours"] for r in rows) == 6.0
    assert rows[0] == {"Day": "2026-12-07", "Task": "Lab", "Course": "CS1", "Hours": 3.0}


def test_unscheduled_rows_use_readable_reasons():
    rows = formatting.unscheduled_rows(SCHEDULE)
    assert [r["Reason"] for r in rows] == [
        "Not enough available hours",
        "A prerequisite is not finished in time",
        "Beyond the planning window",
    ]
    assert rows[0]["Not scheduled (h)"] == 7.0 and rows[0]["Scheduled (h)"] == 1.0


def test_unknown_reason_is_shown_as_is():
    rows = formatting.unscheduled_rows({"unscheduled": [
        {"title": "X", "due_date": "2026-12-09", "allocated_hours": 0, "unscheduled_hours": 1,
         "reason": "something_new"}]})
    assert rows[0]["Reason"] == "something_new"


def test_empty_schedule_gives_empty_tables():
    empty = {"days": [], "unscheduled": []}
    assert formatting.schedule_rows(empty) == []
    assert formatting.schedule_day_rows(empty) == []
    assert formatting.unscheduled_rows(empty) == []


# ---------- Course progress ----------

def test_course_progress_rows():
    rows = formatting.course_progress_rows([
        {"course_code": "CS1", "course_name": "Databases", "completed_tasks": 2,
         "total_tasks": 5, "pending_tasks": 3, "overdue_tasks": 1, "remaining_hours": 7.5,
         "completion_percentage": 40.0}])
    assert rows == [{"Course": "CS1 - Databases", "Completed": "2 / 5", "Pending": 3,
                     "Overdue": 1, "Hours left": 7.5, "Completion (%)": 40.0}]


# ---------- Availability tables ----------

def test_availability_rows_are_sorted_by_day():
    rows = formatting.availability_rows({"2026-12-10": 2.0, "2026-12-08": 5.0})
    assert [r["Day"] for r in rows] == ["2026-12-08", "2026-12-10"]
    assert rows[0] == {"Day": "2026-12-08", "Weekday": "Tuesday", "Hours": 5.0}
    assert formatting.availability_rows({}) == []


def test_capacity_preview_uses_default_and_custom_days():
    rows = formatting.capacity_preview(TODAY, 3, {"2026-12-07": 1.5}, 4.0)
    assert [(r["Day"], r["Available (h)"], r["Source"]) for r in rows] == [
        ("2026-12-06", 4.0, "Default"),
        ("2026-12-07", 1.5, "Custom"),
        ("2026-12-08", 4.0, "Default"),
    ]
    assert len(formatting.capacity_preview(TODAY, 14, {}, 3.0)) == 14


# ---------- Tables built from real service results ----------

def test_tables_match_real_service_results(tmp_path):
    path = str(tmp_path / "demo.db")
    seed_database(path, today=TODAY)
    token = auth.login_user("demo_ayesha", DEMO_PASSWORD, path)

    ranked = priority.get_prioritized_tasks(token, TODAY, path)
    assert len(formatting.priority_rows(ranked)) == len(ranked)

    schedule = scheduler.get_schedule(token, TODAY, path)
    assert sum(r["Hours"] for r in formatting.schedule_rows(schedule)) == \
        pytest.approx(schedule["total_allocated_hours"])
    assert len(formatting.unscheduled_rows(schedule)) == len(schedule["unscheduled"])

    week = workload.get_week_workload(token, TODAY, path)
    assert len(formatting.workload_week_rows(week)) == 7

    found = conflicts.get_conflicts(token, TODAY, path)
    assert sum(formatting.conflict_counts(found).values()) == len(found)

    progress = analytics.get_progress(token, TODAY, path)
    assert len(formatting.course_progress_rows(progress["by_course"])) == 7
