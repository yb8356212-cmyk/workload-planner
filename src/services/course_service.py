import sqlite3

from src.db import course_repository as course_repo
from src.services import auth_service as auth
from src.utils import validators as v
from src.utils.exceptions import ConflictError, NotFoundError


def _clean_code(code):
    return v.validate_text(code, "Course code", 20).upper()


def create_course(token, name, code, db_path=None):
    user = auth.get_current_user(token, db_path)
    name = v.validate_text(name, "Course name", 100)
    code = _clean_code(code)
    try:
        course_id = course_repo.create_course(user["id"], name, code, db_path)
    except sqlite3.IntegrityError:
        raise ConflictError("You already have a course with this code.")
    return course_repo.get_course(course_id, user["id"], db_path)


def list_courses(token, db_path=None):
    user = auth.get_current_user(token, db_path)
    return course_repo.list_courses(user["id"], db_path)


def get_course(token, course_id, db_path=None):
    user = auth.get_current_user(token, db_path)
    course = course_repo.get_course(course_id, user["id"], db_path)
    if not course:
        raise NotFoundError("Course not found.")
    return course


def update_course(token, course_id, name=None, code=None, db_path=None):
    existing = get_course(token, course_id, db_path)  # token + ownership check
    new_name = v.validate_text(name, "Course name", 100) if name is not None else existing["name"]
    new_code = _clean_code(code) if code is not None else existing["code"]
    try:
        course_repo.update_course(course_id, existing["user_id"], new_name, new_code, db_path)
    except sqlite3.IntegrityError:
        raise ConflictError("You already have a course with this code.")
    return course_repo.get_course(course_id, existing["user_id"], db_path)


def delete_course(token, course_id, db_path=None):
    existing = get_course(token, course_id, db_path)
    course_repo.delete_course(course_id, existing["user_id"], db_path)