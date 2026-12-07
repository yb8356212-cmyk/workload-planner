import math

from src.services import task_service as tasks
from src.utils.exceptions import ValidationError
from src.utils.helpers import parse_date, remaining_effort, resolve_today

# Weights: U (urgency) sab se zyada, phir I (importance), phir E (effort)
W_URGENCY = 0.5
W_IMPORTANCE = 0.3
W_EFFORT = 0.2
MIN_EFFORT_HOURS = 0.25


def urgency_score(due_date, today=None):
    """U: 1 (bohot time hai) se 5 (aaj ya guzar chuka)."""
    days_left = (parse_date(due_date, "Due date") - resolve_today(today)).days
    if days_left <= 0:
        return 5
    if days_left <= 2:
        return 4
    if days_left <= 5:
        return 3
    if days_left <= 10:
        return 2
    return 1


def importance_score(importance):
    """I: user ki di hui 1-5 importance."""
    if isinstance(importance, bool) or not isinstance(importance, int) or not 1 <= importance <= 5:
        raise ValidationError("Importance must be a whole number from 1 to 5.")
    return importance


def effort_score(effort_hours):
    """E: 1 (chhota kaam) se 5 (bohot bada kaam). Bade kaam ko jaldi shuru karna hota hai."""
    if (isinstance(effort_hours, bool) or not isinstance(effort_hours, (int, float))
            or not math.isfinite(effort_hours) or effort_hours <= 0):
        raise ValidationError("Estimated effort must be a positive number of hours.")
    if effort_hours <= 1:
        return 1
    if effort_hours <= 3:
        return 2
    if effort_hours <= 6:
        return 3
    if effort_hours <= 12:
        return 4
    return 5


def calculate_priority(due_date, importance, effort_hours, today=None):
    """Priority = (0.5*U + 0.3*I + 0.2*E) / 5 * 100  ->  20.0 se 100.0 tak."""
    u = urgency_score(due_date, today)
    i = importance_score(importance)
    e = effort_score(effort_hours)
    raw = W_URGENCY * u + W_IMPORTANCE * i + W_EFFORT * e
    return round(raw / 5 * 100, 1)


def rank_tasks(task_list, today=None):
    """Pending tasks ko priority ke hisaab se sajata hai (zyada priority pehle)."""
    today = resolve_today(today)
    ranked = []
    for task in task_list:
        if task["status"] == "completed":
            continue
        remaining = remaining_effort(task)
        effort_for_score = max(remaining, MIN_EFFORT_HOURS)
        item = dict(task)
        item["remaining_effort"] = round(remaining, 2)
        item["urgency"] = urgency_score(task["due_date"], today)
        item["effort_score"] = effort_score(effort_for_score)
        item["priority_score"] = calculate_priority(
            task["due_date"], task["importance"], effort_for_score, today
        )
        item["is_overdue"] = parse_date(task["due_date"]) < today
        ranked.append(item)
    ranked.sort(key=lambda t: (-t["priority_score"], t["due_date"], t["id"]))
    return ranked


def get_prioritized_tasks(token, today=None, db_path=None):
    """Logged-in user ke pending tasks, priority ke hisaab se."""
    return rank_tasks(tasks.list_tasks(token, db_path=db_path), today)