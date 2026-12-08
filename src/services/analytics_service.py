from src.services import task_service as tasks
from src.utils.helpers import parse_date, remaining_effort, resolve_today


def _percent(part, whole):
    return round(part / whole * 100, 1) if whole > 0 else 0.0


def _summarize(task_list, today):
    completed = [t for t in task_list if t["status"] == "completed"]
    open_tasks = [t for t in task_list if t["status"] != "completed"]
    overdue = [t for t in open_tasks if parse_date(t["due_date"]) < today]

    total_hours = sum(float(t["estimated_effort"]) for t in task_list)
    done_hours = sum(float(t["estimated_effort"]) for t in completed) + sum(
        min(float(t.get("hours_spent") or 0), float(t["estimated_effort"])) for t in open_tasks
    )
    return {
        "total_tasks": len(task_list),
        "completed_tasks": len(completed),
        "pending_tasks": len(open_tasks),          # jo abhi complete nahi (pending + in_progress)
        "in_progress_tasks": sum(1 for t in open_tasks if t["status"] == "in_progress"),
        "overdue_tasks": len(overdue),             # complete nahi aur deadline guzar gayi
        "remaining_hours": round(sum(remaining_effort(t) for t in open_tasks), 2),
        "total_estimated_hours": round(total_hours, 2),
        "completion_percentage": _percent(len(completed), len(task_list)),
        "effort_completion_percentage": _percent(done_hours, total_hours),
    }


def calculate_progress(task_list, today=None):
    """Tasks se progress ke andaze nikalta hai (FR-07). Sab kuch data se hisaab hota hai."""
    today = resolve_today(today)
    result = _summarize(task_list, today)

    grouped = {}
    for task in task_list:
        grouped.setdefault(task["course_id"], []).append(task)

    by_course = []
    for course_id, items in grouped.items():
        summary = _summarize(items, today)
        summary["course_id"] = course_id
        summary["course_code"] = items[0].get("course_code")
        summary["course_name"] = items[0].get("course_name")
        by_course.append(summary)
    by_course.sort(key=lambda c: (c["course_code"] or "", c["course_id"]))

    result["by_course"] = by_course
    return result


def get_progress(token, today=None, db_path=None):
    """Logged-in user ke apne tasks ka progress."""
    return calculate_progress(tasks.list_tasks(token, db_path=db_path), today)