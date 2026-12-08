import sqlite3

from src.db import dependency_repository as dep_repo
from src.db import task_repository as task_repo
from src.services import auth_service as auth
from src.utils.exceptions import ConflictError, DependencyError, NotFoundError, ValidationError


def _owned_task(user_id, task_id, db_path):
    if isinstance(task_id, bool) or not isinstance(task_id, int):
        raise ValidationError("Task id must be an integer.")
    task = task_repo.get_task(task_id, user_id, db_path)
    if not task:
        raise NotFoundError("Task not found.")
    return task


def would_create_cycle(edges, task_id, prerequisite_id):
    """edges = [(task_id, prerequisite_id), ...] (task, prerequisite par depend karta hai).

    Naya jora (task_id -> prerequisite_id) tab cycle banata hai jab prerequisite_id
    (seedha ya ghoom kar) pehle se task_id par depend karta ho. Depth-first search.
    """
    graph = {}
    for task, prerequisite in edges:
        graph.setdefault(task, []).append(prerequisite)

    stack = [prerequisite_id]
    seen = set()
    while stack:
        node = stack.pop()
        if node == task_id:
            return True
        if node in seen:
            continue
        seen.add(node)
        stack.extend(graph.get(node, []))
    return False


def add_dependency(token, task_id, prerequisite_id, db_path=None):
    user = auth.get_current_user(token, db_path)
    if task_id == prerequisite_id:
        raise DependencyError("A task cannot depend on itself.")
    task = _owned_task(user["id"], task_id, db_path)
    prerequisite = _owned_task(user["id"], prerequisite_id, db_path)

    if dep_repo.dependency_exists(task_id, prerequisite_id, db_path):
        raise ConflictError("This dependency already exists.")
    if would_create_cycle(dep_repo.list_edges(user["id"], db_path), task_id, prerequisite_id):
        raise DependencyError("This dependency would create a circular chain.")
    if task["status"] == "completed" and prerequisite["status"] != "completed":
        raise DependencyError(
            "A completed task cannot depend on a prerequisite that is not completed."
        )

    try:
        dep_repo.add_dependency(task_id, prerequisite_id, db_path)
    except sqlite3.IntegrityError:
        raise ConflictError("This dependency already exists.")
    return dep_repo.list_prerequisites(task_id, user["id"], db_path)


def remove_dependency(token, task_id, prerequisite_id, db_path=None):
    user = auth.get_current_user(token, db_path)
    _owned_task(user["id"], task_id, db_path)
    _owned_task(user["id"], prerequisite_id, db_path)
    if not dep_repo.remove_dependency(task_id, prerequisite_id, db_path):
        raise NotFoundError("Dependency not found.")


def list_prerequisites(token, task_id, db_path=None):
    user = auth.get_current_user(token, db_path)
    _owned_task(user["id"], task_id, db_path)
    return dep_repo.list_prerequisites(task_id, user["id"], db_path)


def list_dependents(token, task_id, db_path=None):
    user = auth.get_current_user(token, db_path)
    _owned_task(user["id"], task_id, db_path)
    return dep_repo.list_dependents(task_id, user["id"], db_path)


# ---------- Rules jo task_service status badalte waqt istemal karta hai ----------

def ensure_can_complete(user_id, task_id, db_path=None):
    blocking = dep_repo.incomplete_prerequisites(task_id, user_id, db_path)
    if blocking:
        names = ", ".join(t["title"] for t in blocking)
        raise DependencyError(
            f"Cannot complete this task until its prerequisites are completed: {names}."
        )


def ensure_can_reopen(user_id, task_id, db_path=None):
    blocking = dep_repo.completed_dependents(task_id, user_id, db_path)
    if blocking:
        names = ", ".join(t["title"] for t in blocking)
        raise DependencyError(
            f"Cannot reopen this task because completed tasks depend on it: {names}."
        )


def prerequisite_map(token, db_path=None):
    """{task_id: [prerequisite_id, ...]} user ke saare tasks ke liye (ek hi query se)."""
    user = auth.get_current_user(token, db_path)
    mapping = {}
    for task_id, prerequisite_id in dep_repo.list_edges(user["id"], db_path):
        mapping.setdefault(task_id, []).append(prerequisite_id)
    return mapping