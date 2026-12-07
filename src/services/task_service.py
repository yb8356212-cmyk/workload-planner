from datetime import datetime, timezone

from src.db import course_repository as course_repo
from src.db import task_repository as task_repo
from src.services import auth_service as auth
from src.services import dependency_service as deps
from src.utils import validators as v
from src.utils.exceptions import NotFoundError, ValidationError


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _require_course(user_id, course_id, db_path):
    if isinstance(course_id, bool) or not isinstance(course_id, int):
        raise ValidationError("Course id must be an integer.")
    if not course_repo.get_course(course_id, user_id, db_path):
        raise NotFoundError("Course not found.")


def _get_owned_task(user_id, task_id, db_path):
    task = task_repo.get_task(task_id, user_id, db_path)
    if not task:
        raise NotFoundError("Task not found.")
    return task


def create_task(token, course_id, title, due_date, importance, estimated_effort,
                status="pending", db_path=None):
    user = auth.get_current_user(token, db_path)
    _require_course(user["id"], course_id, db_path)
    title = v.validate_text(title, "Title", 200)
    due_date = v.validate_due_date(due_date)
    importance = v.validate_importance(importance)
    effort = v.validate_effort(estimated_effort)
    status = v.validate_status(status)

    task_id = task_repo.create_task(
        user["id"], course_id, title, due_date, importance, effort, status, db_path
    )
    if status == "completed":
        task_repo.update_task(task_id, user["id"], {"completed_at": _now()}, db_path)
    return task_repo.get_task(task_id, user["id"], db_path)


def get_task(token, task_id, db_path=None):
    user = auth.get_current_user(token, db_path)
    return _get_owned_task(user["id"], task_id, db_path)


def list_tasks(token, course_id=None, db_path=None):
    user = auth.get_current_user(token, db_path)
    return task_repo.list_tasks(user["id"], course_id, db_path)


def update_task(token, task_id, db_path=None, **changes):
    user = auth.get_current_user(token, db_path)
    existing = _get_owned_task(user["id"], task_id, db_path)

    cleaned = {}
    for key, value in changes.items():
        if key == "title":
            cleaned[key] = v.validate_text(value, "Title", 200)
        elif key == "due_date":
            cleaned[key] = v.validate_due_date(value)
        elif key == "importance":
            cleaned[key] = v.validate_importance(value)
        elif key == "estimated_effort":
            cleaned[key] = v.validate_effort(value)
        elif key == "hours_spent":
            cleaned[key] = v.validate_hours_spent(value)
        elif key == "status":
            cleaned[key] = v.validate_status(value)
        elif key == "course_id":
            _require_course(user["id"], value, db_path)
            cleaned[key] = value
        else:
            raise ValidationError(f"Field '{key}' cannot be updated.")

    if "status" in cleaned:
        was_completed = existing["status"] == "completed"
        if cleaned["status"] == "completed" and not was_completed:
            deps.ensure_can_complete(user["id"], task_id, db_path)
            cleaned["completed_at"] = _now()
        elif cleaned["status"] != "completed":
            if was_completed:
                deps.ensure_can_reopen(user["id"], task_id, db_path)
            cleaned["completed_at"] = None

    task_repo.update_task(task_id, user["id"], cleaned, db_path)
    return task_repo.get_task(task_id, user["id"], db_path)


def delete_task(token, task_id, db_path=None):
    user = auth.get_current_user(token, db_path)
    _get_owned_task(user["id"], task_id, db_path)
    task_repo.delete_task(task_id, user["id"], db_path)