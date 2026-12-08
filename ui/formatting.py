"""Screen par dikhane ke liye data tayyar karne wale chhote functions (Streamlit ke bina)."""
from datetime import date, timedelta

STATUS_LABELS = {
    "pending": "Pending",
    "in_progress": "In progress",
    "completed": "Completed",
}

CONFLICT_TYPE_LABELS = {
    "overdue": "Overdue tasks",
    "insufficient_time": "Not enough time",
    "dependency_deadline": "Dependency problems",
    "overloaded_day": "Overloaded days",
    "clustered_deadlines": "Clustered deadlines",
}

UNSCHEDULED_REASONS = {
    "insufficient_capacity": "Not enough available hours",
    "blocked_by_prerequisite": "A prerequisite is not finished in time",
    "beyond_planning_window": "Beyond the planning window",
}


def course_label(course):
    return f"{course['code']} - {course['name']}"


def task_label(task):
    return f"{task['title']} ({task['course_code']}, due {task['due_date']})"


def filter_tasks(task_list, course_id=None, status=None):
    """course_id 0/None aur status None/'all' ka matlab hai koi filter nahi."""
    result = list(task_list)
    if course_id:
        result = [t for t in result if t["course_id"] == course_id]
    if status and status != "all":
        result = [t for t in result if t["status"] == status]
    return result


def task_rows(visible_tasks, all_tasks, prerequisite_map):
    titles = {t["id"]: t["title"] for t in all_tasks}
    rows = []
    for task in visible_tasks:
        needed = [titles.get(p, f"#{p}") for p in prerequisite_map.get(task["id"], [])]
        rows.append({
            "Title": task["title"],
            "Course": task["course_code"],
            "Due": task["due_date"],
            "Importance": task["importance"],
            "Effort (h)": task["estimated_effort"],
            "Spent (h)": task["hours_spent"],
            "Status": STATUS_LABELS.get(task["status"], task["status"]),
            "Needs first": ", ".join(needed),
        })
    return rows


def available_prerequisites(task, all_tasks, current_prerequisite_ids):
    """Wo tasks jinhein prerequisite banaya ja sakta hai (apne aap ko aur pehle se lage hue ko chhor kar)."""
    taken = set(current_prerequisite_ids)
    return [t for t in all_tasks if t["id"] != task["id"] and t["id"] not in taken]


# ---------- Planner ----------

def weekday_name(day_iso):
    return date.fromisoformat(day_iso).strftime("%A")


def priority_rows(ranked):
    return [
        {
            "Rank": position,
            "Task": t["title"],
            "Course": t["course_code"],
            "Due": t["due_date"],
            "Priority": t["priority_score"],
            "Urgency (U)": t["urgency"],
            "Importance (I)": t["importance"],
            "Effort (E)": t["effort_score"],
            "Hours left": t["remaining_effort"],
            "Overdue": "yes" if t["is_overdue"] else "",
        }
        for position, t in enumerate(ranked, start=1)
    ]


def workload_week_rows(week):
    rows = []
    for day in week["days"]:
        if day["overloaded"]:
            status = "Overloaded"
        elif day["task_count"] == 0:
            status = "No work due"
        else:
            status = "OK"
        rows.append({
            "Day": day["day"],
            "Weekday": weekday_name(day["day"]),
            "Work due (h)": day["total_hours"],
            "Available (h)": day["capacity_hours"],
            "Used (%)": "" if day["utilization_percent"] is None else day["utilization_percent"],
            "Status": status,
        })
    return rows


def conflict_counts(conflicts):
    counts = {}
    for item in conflicts:
        counts[item["type"]] = counts.get(item["type"], 0) + 1
    return counts


def schedule_day_rows(schedule):
    return [
        {
            "Day": day["day"],
            "Weekday": weekday_name(day["day"]),
            "Planned (h)": day["allocated_hours"],
            "Available (h)": day["capacity_hours"],
        }
        for day in schedule["days"]
    ]


def schedule_rows(schedule):
    return [
        {"Day": day["day"], "Task": a["title"], "Course": a["course_code"], "Hours": a["hours"]}
        for day in schedule["days"]
        for a in day["allocations"]
    ]


def unscheduled_rows(schedule):
    return [
        {
            "Task": u["title"],
            "Due": u["due_date"],
            "Scheduled (h)": u["allocated_hours"],
            "Not scheduled (h)": u["unscheduled_hours"],
            "Reason": UNSCHEDULED_REASONS.get(u["reason"], u["reason"]),
        }
        for u in schedule["unscheduled"]
    ]


# ---------- Analytics ----------

def course_progress_rows(by_course):
    return [
        {
            "Course": f"{c['course_code']} - {c['course_name']}",
            "Completed": f"{c['completed_tasks']} / {c['total_tasks']}",
            "Pending": c["pending_tasks"],
            "Overdue": c["overdue_tasks"],
            "Hours left": c["remaining_hours"],
            "Completion (%)": c["completion_percentage"],
        }
        for c in by_course
    ]


# ---------- Availability ----------

def availability_rows(overrides):
    return [
        {"Day": day, "Weekday": weekday_name(day), "Hours": hours}
        for day, hours in sorted(overrides.items())
    ]


def capacity_preview(start, days, overrides, default):
    rows = []
    for offset in range(days):
        day = (start + timedelta(days=offset)).isoformat()
        custom = day in overrides
        rows.append({
            "Day": day,
            "Weekday": weekday_name(day),
            "Available (h)": overrides[day] if custom else default,
            "Source": "Custom" if custom else "Default",
        })
    return rows
