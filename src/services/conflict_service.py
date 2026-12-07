from datetime import timedelta

from src.db import dependency_repository as dep_repo
from src.services import auth_service as auth
from src.services import availability_service as availability
from src.services import task_service as tasks
from src.services import workload_service as workload
from src.utils.helpers import parse_date, remaining_effort, resolve_today

CLUSTER_WINDOW_DAYS = 3   # itne din ke andar...
CLUSTER_MIN_TASKS = 3     # ...itne ya zyada tasks due hon to "kareeb deadlines" warning
EPSILON = 1e-9

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def _hours(value):
    return f"{value:g}"


def _conflict(kind, severity, message, task_ids, day=None, **details):
    result = {
        "type": kind,
        "severity": severity,
        "message": message,
        "task_ids": list(task_ids),
        "date": day.isoformat() if day else None,
    }
    result.update(details)
    return result


def _overdue(pending, today):
    found = []
    for task in pending:
        due = parse_date(task["due_date"])
        if due < today:
            days = (today - due).days
            found.append(_conflict(
                "overdue", "high",
                f"'{task['title']}' was due on {due.isoformat()} ({days} day(s) ago) "
                f"and is not completed.",
                [task["id"]], due, days_overdue=days,
            ))
    return found


def _overloaded_days(pending, capacity_for, today):
    by_day = {}
    for task in pending:
        due = parse_date(task["due_date"])
        if due >= today:
            by_day.setdefault(due, []).append(task)

    found = []
    for day in sorted(by_day):
        day_tasks = by_day[day]
        result = workload.calculate_workload(day_tasks, capacity_for(day))
        if result["overloaded"]:
            found.append(_conflict(
                "overloaded_day", "medium",
                f"{day.isoformat()}: {_hours(result['total_hours'])}h of work is due "
                f"but only {_hours(result['capacity_hours'])}h are available.",
                [t["id"] for t in day_tasks], day,
                total_hours=result["total_hours"], capacity_hours=result["capacity_hours"],
            ))
    return found


def _insufficient_time(pending, capacity_for, today):
    found = []
    for task in pending:
        due = parse_date(task["due_date"])
        remaining = remaining_effort(task)
        if due < today or remaining <= 0:
            continue
        available = workload.available_hours(capacity_for, today, due)
        if remaining - available > EPSILON:
            found.append(_conflict(
                "insufficient_time", "high",
                f"'{task['title']}' needs {_hours(remaining)}h but only "
                f"{_hours(available)}h are available before its deadline "
                f"({due.isoformat()}).",
                [task["id"]], due,
                required_hours=round(remaining, 2), available_hours=available,
            ))
    return found


def _clustered_deadlines(pending, today):
    upcoming = sorted(
        (t for t in pending if parse_date(t["due_date"]) >= today),
        key=lambda t: (t["due_date"], t["id"]),
    )
    found = []
    i = 0
    while i < len(upcoming):
        start = parse_date(upcoming[i]["due_date"])
        limit = start + timedelta(days=CLUSTER_WINDOW_DAYS - 1)
        j = i
        while j < len(upcoming) and parse_date(upcoming[j]["due_date"]) <= limit:
            j += 1
        group = upcoming[i:j]
        if len(group) >= CLUSTER_MIN_TASKS:
            end = parse_date(group[-1]["due_date"])
            titles = ", ".join(f"'{t['title']}'" for t in group)
            found.append(_conflict(
                "clustered_deadlines", "low",
                f"{len(group)} tasks are due between {start.isoformat()} and "
                f"{end.isoformat()}: {titles}.",
                [t["id"] for t in group], start, task_count=len(group),
            ))
            i = j
        else:
            i += 1
    return found


def _dependency_conflicts(by_id, edges, capacity_for, today):
    found = []
    for task_id, prerequisite_id in edges:
        task = by_id.get(task_id)
        prerequisite = by_id.get(prerequisite_id)
        if task is None or prerequisite is None:
            continue  # koi ek pehle hi complete hai, to koi masla nahi
        task_due = parse_date(task["due_date"])
        prereq_due = parse_date(prerequisite["due_date"])

        if prereq_due > task_due:
            found.append(_conflict(
                "dependency_deadline", "high",
                f"'{prerequisite['title']}' must be finished before '{task['title']}', "
                f"but it is due later ({prereq_due.isoformat()} vs {task_due.isoformat()}).",
                [task_id, prerequisite_id], task_due,
            ))
        elif task_due >= today:
            combined = remaining_effort(prerequisite) + remaining_effort(task)
            available = workload.available_hours(capacity_for, today, task_due)
            if combined - available > EPSILON:
                found.append(_conflict(
                    "dependency_deadline", "high",
                    f"'{prerequisite['title']}' and '{task['title']}' need "
                    f"{_hours(round(combined, 2))}h together but only {_hours(available)}h "
                    f"are available before '{task['title']}' is due ({task_due.isoformat()}).",
                    [task_id, prerequisite_id], task_due,
                ))
    return found


def detect_conflicts(task_list, edges, capacity_for, today=None):
    """Planning ke masle dhoondta hai (FR-04). Pending tasks par kaam karta hai.

    edges = [(task_id, prerequisite_id), ...]
    capacity_for = function: din -> available hours
    """
    today = resolve_today(today)
    pending = [t for t in task_list if t["status"] != "completed"]
    by_id = {t["id"]: t for t in pending}

    conflicts = (
        _overdue(pending, today)
        + _overloaded_days(pending, capacity_for, today)
        + _insufficient_time(pending, capacity_for, today)
        + _clustered_deadlines(pending, today)
        + _dependency_conflicts(by_id, edges, capacity_for, today)
    )
    conflicts.sort(key=lambda c: (
        SEVERITY_ORDER[c["severity"]], c["date"] or "9999-12-31", c["type"], c["task_ids"]
    ))
    return conflicts


def get_conflicts(token, today=None, db_path=None):
    """Logged-in user ke apne tasks ke conflicts."""
    user = auth.get_current_user(token, db_path)
    task_list = tasks.list_tasks(token, db_path=db_path)
    edges = dep_repo.list_edges(user["id"], db_path)
    capacity_for = availability.capacity_function(user["id"], db_path)
    return detect_conflicts(task_list, edges, capacity_for, today)