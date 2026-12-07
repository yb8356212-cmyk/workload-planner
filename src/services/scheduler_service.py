import math
from datetime import timedelta

from src.db import dependency_repository as dep_repo
from src.services import auth_service as auth
from src.services import availability_service as availability
from src.services import priority_service as priority
from src.services import task_service as tasks
from src.utils.helpers import parse_date, remaining_effort, resolve_today

SCHEDULE_HORIZON_DAYS = 60   # schedule aaj se zyada se zyada itne din aage tak banta hai

REASON_CAPACITY = "insufficient_capacity"
REASON_BLOCKED = "blocked_by_prerequisite"
REASON_WINDOW = "beyond_planning_window"


def _floor2(value):
    """2 decimal tak neeche round (taake capacity kabhi cross na ho)."""
    return math.floor(value * 100 + 1e-9) / 100


def _effective_deadlines(by_id, edges):
    """Har task ki 'asli' deadline = apni deadline aur us par depend karne walon ki deadline mein se choti.

    Agar B, A par depend karta hai aur B ki deadline pehle hai, to A ko bhi B ki deadline
    tak khatam hona hai, warna B kabhi shuru nahi ho sakta.
    """
    dependents = {}
    for task_id, prerequisite_id in edges:
        if task_id in by_id and prerequisite_id in by_id:
            dependents.setdefault(prerequisite_id, []).append(task_id)

    cache = {}

    def resolve(task_id, visiting):
        if task_id in cache:
            return cache[task_id]
        due = parse_date(by_id[task_id]["due_date"])
        visiting = visiting | {task_id}
        for dependent_id in dependents.get(task_id, []):
            if dependent_id not in visiting:  # cycle se bachao
                due = min(due, resolve(dependent_id, visiting))
        cache[task_id] = due
        return due

    return {task_id: resolve(task_id, frozenset()) for task_id in by_id}


def generate_schedule(task_list, edges, capacity_for, today=None,
                      horizon_days=SCHEDULE_HORIZON_DAYS):
    """Study schedule banata hai (FR-05).

    Tareeqa (roz ek din aage barhte hue):
      1. Us din ke available hours (capacity) se shuru karo. Capacity kabhi cross nahi hoti.
      2. Wo tasks chuno jo abhi kiye ja sakte hain: kaam baqi hai, deadline nahi guzri
         (guzri hui deadline wale tasks sab se pehle kiye jate hain) aur unke saare
         prerequisites mukammal ho chuke hain.
      3. Un mein se sab se pehle: sab se qareeb (effective) deadline wala; barabar ho to
         zyada priority score wala; phir chhoti id.
      4. Us task ko min(baqi kaam, bachi capacity) ghante do aur dobara chuno, jab tak din
         ki capacity khatam na ho.
      5. Jo kaam deadline tak fit na ho wo 'unscheduled' mein reason ke saath report hota hai.

    edges = [(task_id, prerequisite_id), ...]; capacity_for = function: din -> hours
    """
    today = resolve_today(today)
    pending = [t for t in task_list if t["status"] != "completed"]
    by_id = {t["id"]: t for t in pending}
    remaining = {t["id"]: round(remaining_effort(t), 2) for t in pending}
    work_ids = sorted(tid for tid, hours in remaining.items() if hours > 0)

    if not work_ids:
        return {
            "start": today.isoformat(), "end": today.isoformat(), "days": [],
            "unscheduled": [], "scheduled_task_ids": [], "total_allocated_hours": 0.0,
        }

    prereqs = {}
    for task_id, prerequisite_id in edges:
        if task_id in by_id and prerequisite_id in by_id:
            prereqs.setdefault(task_id, []).append(prerequisite_id)

    effective = _effective_deadlines(by_id, edges)
    scores = {t["id"]: t["priority_score"] for t in priority.rank_tasks(pending, today)}
    dues = {tid: parse_date(by_id[tid]["due_date"]) for tid in work_ids}

    latest_due = max(dues.values())
    horizon_end = today + timedelta(days=horizon_days - 1)
    has_overdue = any(due < today for due in dues.values())
    # Guzri hui deadline wale tasks ki koi deadline nahi bachi, unhe poori window milti hai
    end = horizon_end if has_overdue else min(max(latest_due, today), horizon_end)

    finished_on = {tid: today - timedelta(days=1) for tid in by_id if remaining[tid] <= 0}
    allocated = {tid: 0.0 for tid in work_ids}
    days_out = []

    def can_work(task_id, day):
        if remaining[task_id] <= 0:
            return False
        if dues[task_id] >= today and day > dues[task_id]:
            return False  # deadline guzar gayi
        return all(remaining[p] <= 0 for p in prereqs.get(task_id, []))

    day = today
    while day <= end and any(remaining[tid] > 0 for tid in work_ids):
        capacity = _floor2(max(float(capacity_for(day)), 0.0))
        cap_left = capacity
        day_allocations = {}
        while cap_left > 0:
            eligible = [tid for tid in work_ids if can_work(tid, day)]
            if not eligible:
                break
            chosen = min(eligible, key=lambda tid: (effective[tid], -scores[tid], tid))
            hours = min(remaining[chosen], cap_left)
            if hours <= 0:
                break
            remaining[chosen] = round(remaining[chosen] - hours, 2)
            cap_left = round(cap_left - hours, 2)
            allocated[chosen] = round(allocated[chosen] + hours, 2)
            day_allocations[chosen] = round(day_allocations.get(chosen, 0.0) + hours, 2)
            if remaining[chosen] <= 0:
                finished_on[chosen] = day
        if day_allocations:
            days_out.append({
                "day": day.isoformat(),
                "capacity_hours": capacity,
                "allocated_hours": round(sum(day_allocations.values()), 2),
                "allocations": [
                    {"task_id": tid, "title": by_id[tid]["title"],
                     "course_code": by_id[tid].get("course_code"), "hours": hours}
                    for tid, hours in day_allocations.items()
                ],
            })
        day += timedelta(days=1)

    unscheduled = []
    for tid in work_ids:
        if remaining[tid] <= 0:
            continue
        task = by_id[tid]
        due = dues[tid]
        limit = due if due >= today else None
        blocked = any(
            finished_on.get(p) is None or (limit is not None and finished_on[p] > limit)
            for p in prereqs.get(tid, [])
        )
        if blocked:
            reason = REASON_BLOCKED
            why = "a prerequisite could not be completed in time"
        elif due > end:
            reason = REASON_WINDOW
            why = f"it does not fit in the next {horizon_days} days"
        else:
            reason = REASON_CAPACITY
            if due < today:
                why = f"there are not enough available hours in the next {horizon_days} days"
            else:
                why = "there are not enough available hours before its deadline"
        unscheduled.append({
            "task_id": tid,
            "title": task["title"],
            "due_date": due.isoformat(),
            "allocated_hours": allocated[tid],
            "unscheduled_hours": remaining[tid],
            "reason": reason,
            "message": f"'{task['title']}': {remaining[tid]:g}h could not be scheduled "
                       f"because {why}.",
        })

    return {
        "start": today.isoformat(),
        "end": end.isoformat(),
        "days": days_out,
        "unscheduled": unscheduled,
        "scheduled_task_ids": [tid for tid in work_ids if remaining[tid] <= 0],
        "total_allocated_hours": round(sum(allocated.values()), 2),
    }


def get_schedule(token, today=None, db_path=None):
    """Logged-in user ke apne tasks ka schedule."""
    user = auth.get_current_user(token, db_path)
    task_list = tasks.list_tasks(token, db_path=db_path)
    edges = dep_repo.list_edges(user["id"], db_path)
    capacity_for = availability.capacity_function(user["id"], db_path)
    return generate_schedule(task_list, edges, capacity_for, today)