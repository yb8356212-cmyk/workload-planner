from datetime import timedelta

from src.services import auth_service as auth
from src.services import availability_service as availability
from src.services import task_service as tasks
from src.utils.exceptions import ValidationError
from src.utils.helpers import parse_date, remaining_effort, week_start

EPSILON = 1e-9
HORIZON_DAYS = 400  # isse door ki deadline ke liye hum maan lete hain ke time bohot hai


def _pending(task_list):
    return [t for t in task_list if t["status"] != "completed"]


def tasks_due_on(task_list, day):
    """Us din due hone wale pending tasks."""
    day = parse_date(day, "Day")
    return [t for t in _pending(task_list) if parse_date(t["due_date"]) == day]


def calculate_workload(task_list, capacity_hours):
    """Tasks ka total baqi kaam aur available hours ka muqabla (FR-03)."""
    if isinstance(capacity_hours, bool) or not isinstance(capacity_hours, (int, float)):
        raise ValidationError("Capacity must be a number of hours.")
    capacity = float(capacity_hours)
    if not capacity >= 0:  # negative aur NaN dono reject
        raise ValidationError("Capacity cannot be negative.")

    pending = _pending(task_list)
    total = round(sum(remaining_effort(t) for t in pending), 2)
    return {
        "task_count": len(pending),
        "total_hours": total,
        "capacity_hours": capacity,
        "free_hours": round(max(capacity - total, 0.0), 2),
        "overload_hours": round(max(total - capacity, 0.0), 2),
        "utilization_percent": round(total / capacity * 100, 1) if capacity > 0 else None,
        "overloaded": total - capacity > EPSILON,
    }


def day_workload(task_list, day, capacity_hours):
    day = parse_date(day, "Day")
    result = calculate_workload(tasks_due_on(task_list, day), capacity_hours)
    result["day"] = day.isoformat()
    return result


def week_workload(task_list, any_day, capacity_for):
    """Monday se Sunday tak, har din ka workload aur poore hafte ka total."""
    start = week_start(any_day)
    days = [
        day_workload(task_list, start + timedelta(days=i), capacity_for(start + timedelta(days=i)))
        for i in range(7)
    ]
    total = round(sum(d["total_hours"] for d in days), 2)
    capacity = round(sum(d["capacity_hours"] for d in days), 2)
    return {
        "week_start": start.isoformat(),
        "week_end": (start + timedelta(days=6)).isoformat(),
        "days": days,
        "total_hours": total,
        "capacity_hours": capacity,
        "overload_hours": round(max(total - capacity, 0.0), 2),
        "overloaded": total - capacity > EPSILON,
        "overloaded_days": [d["day"] for d in days if d["overloaded"]],
    }


def available_hours(capacity_for, start, end, horizon=HORIZON_DAYS):
    """start se end tak (dono shamil) kitne study hours milenge."""
    start = parse_date(start, "Start date")
    end = parse_date(end, "End date")
    if end < start:
        return 0.0
    if (end - start).days > horizon:
        return float("inf")
    return sum(capacity_for(start + timedelta(days=i)) for i in range((end - start).days + 1))


# ---------- Token wale (logged-in user ke) versions ----------

def get_day_workload(token, day, db_path=None):
    user = auth.get_current_user(token, db_path)
    day = parse_date(day, "Day")
    capacity = availability.capacity_function(user["id"], db_path)(day)
    return day_workload(tasks.list_tasks(token, db_path=db_path), day, capacity)


def get_week_workload(token, any_day, db_path=None):
    user = auth.get_current_user(token, db_path)
    any_day = parse_date(any_day, "Day")
    capacity_for = availability.capacity_function(user["id"], db_path)
    return week_workload(tasks.list_tasks(token, db_path=db_path), any_day, capacity_for)