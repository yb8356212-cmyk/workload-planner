"""Demo data banata hai: 2 users, har ek ke 6-7 courses, har course ke 8-12 tasks.

Sirf local demo ke liye hai. Chalane ka tareeqa (project folder se):
    python -m seed.seed_data            # naya demo database banao
    python -m seed.seed_data --reset    # purana demo database mita kar dobara banao
"""
import argparse
import random
from datetime import timedelta
from pathlib import Path

from src.db import user_repository as users
from src.db.connection import get_db_path, init_db
from src.services import auth_service as auth
from src.services import availability_service as availability
from src.services import course_service as courses
from src.services import dependency_service as deps
from src.services import task_service as tasks
from src.utils.exceptions import ConflictError
from src.utils.helpers import resolve_today

DEMO_PASSWORD = "DemoPass123"   # sirf local demo accounts ke liye

DEMO_USERS = [
    {
        "username": "demo_ayesha", "email": "ayesha.demo@example.com", "default_hours": 4,
        "courses": [
            ("CS-301", "Software Engineering"), ("CS-302", "Compiler Construction"),
            ("CS-303", "Advanced Databases"), ("CS-304", "Operating Systems"),
            ("MG-301", "Entrepreneurship"), ("CS-305", "Computer Networks"),
            ("CS-306", "Web Technologies"),
        ],
    },
    {
        "username": "demo_bilal", "email": "bilal.demo@example.com", "default_hours": 3.5,
        "courses": [
            ("CS-311", "Data Structures"), ("MT-311", "Linear Algebra"),
            ("CS-312", "Discrete Mathematics"), ("CS-313", "Computer Architecture"),
            ("CS-314", "Linux Administration"), ("HU-311", "Technical Writing"),
        ],
    },
]

# Waqt ke hisaab se tarteeb mein (pehle wale pehle due hote hain)
TASK_TEMPLATES = [
    "Assignment 1", "Quiz 1", "Lab Report 1", "Project Proposal", "Assignment 2",
    "Quiz 2", "Project Milestone", "Lab Report 2", "Midterm Exam Preparation",
    "Assignment 3", "Quiz 3", "Presentation", "Final Report", "Final Exam Preparation",
]

# (task, prerequisite): task tabhi complete ho sakta hai jab prerequisite complete ho
TEMPLATE_DEPENDENCIES = [
    ("Project Milestone", "Project Proposal"),
    ("Presentation", "Project Milestone"),
    ("Final Report", "Project Milestone"),
]

EFFORT_CHOICES = {
    "Quiz": [0.5, 1],
    "Lab": [1, 1.5, 2],
    "Assignment": [1.5, 2, 3],
    "Project": [2, 3, 4],
    "Presentation": [1.5, 2, 3],
    "Final Report": [3, 4],
    "Exam": [3, 4, 5],
}


def _effort_for(rng, title):
    for key, choices in EFFORT_CHOICES.items():
        if key in title:
            return rng.choice(choices)
    return rng.choice([1, 2, 3])


def _importance_for(rng, title):
    if "Exam" in title:
        return 5
    if "Quiz" in title:
        return rng.choice([2, 3])
    return rng.choice([2, 3, 3, 4, 4, 5])


def _pick_status(rng, offset):
    roll = rng.random()
    if offset < 0:
        if roll < 0.8:
            return "completed"
        return "in_progress" if roll < 0.9 else "pending"   # pending + guzri deadline = overdue
    if offset <= 3:
        return "in_progress" if roll < 0.3 else "pending"
    return "pending"


def _seed_course(rng, token, course, today, db_path):
    count = rng.randint(8, 12)
    chosen = sorted(rng.sample(range(len(TASK_TEMPLATES)), count))
    offsets = sorted(rng.sample(range(-12, 42), count))       # din (aaj se), tarteeb mein
    titles = [TASK_TEMPLATES[i] for i in chosen]

    created = {}
    for title, offset in zip(titles, offsets):
        due = (today + timedelta(days=offset)).isoformat()
        effort = _effort_for(rng, title)
        importance = _importance_for(rng, title)
        task = tasks.create_task(token, course["id"], title, due, importance, effort,
                                 db_path=db_path)
        created[title] = {"task": task, "offset": offset, "effort": effort}

    for title, prerequisite in TEMPLATE_DEPENDENCIES:
        if title in created and prerequisite in created:
            deps.add_dependency(token, created[title]["task"]["id"],
                                created[prerequisite]["task"]["id"], db_path)

    prerequisites_of = {}
    for title, prerequisite in TEMPLATE_DEPENDENCIES:
        if title in created and prerequisite in created:
            prerequisites_of.setdefault(title, []).append(prerequisite)

    # Deadline ki tarteeb mein status lagao taake prerequisite hamesha pehle complete ho
    statuses = {}
    for title in titles:
        info = created[title]
        status = _pick_status(rng, info["offset"])
        if status == "completed" and any(
                statuses.get(p) != "completed" for p in prerequisites_of.get(title, [])):
            status = "in_progress"
        statuses[title] = status
        if status == "completed":
            tasks.update_task(token, info["task"]["id"], db_path=db_path,
                              status="completed", hours_spent=info["effort"])
        elif status == "in_progress":
            spent = round(info["effort"] * rng.choice([0.25, 0.5, 0.75]), 2)
            tasks.update_task(token, info["task"]["id"], db_path=db_path,
                              status="in_progress", hours_spent=spent)
    return count


def seed_database(db_path=None, today=None, seed=2026):
    """Demo users aur data banata hai. Agar demo users pehle se hon to ConflictError."""
    today = resolve_today(today)
    init_db(db_path)
    for spec in DEMO_USERS:
        if users.get_by_username(spec["username"], db_path):
            raise ConflictError("Demo data already exists. Run with --reset to rebuild it.")

    rng = random.Random(seed)
    summary = []
    for spec in DEMO_USERS:
        auth.register_user(spec["username"], spec["email"], DEMO_PASSWORD, db_path)
        token = auth.login_user(spec["username"], DEMO_PASSWORD, db_path)

        availability.set_default_hours(token, spec["default_hours"], db_path)
        for i in range(14):
            day = today + timedelta(days=i)
            if day.weekday() == 6:                      # Itwar ko kam time
                availability.set_availability(token, day, 2, db_path)

        task_total = 0
        for code, name in spec["courses"]:
            course = courses.create_course(token, name, code, db_path)
            task_total += _seed_course(rng, token, course, today, db_path)
        summary.append({"username": spec["username"], "password": DEMO_PASSWORD,
                        "courses": len(spec["courses"]), "tasks": task_total})
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Create demo users and sample data (local use only).")
    parser.add_argument("--db", help="database file (default: workload.db in the project folder)")
    parser.add_argument("--reset", action="store_true",
                        help="delete the existing database file first")
    args = parser.parse_args(argv)

    path = Path(get_db_path(args.db))
    if args.reset and path.exists():
        path.unlink()
    try:
        summary = seed_database(path)
    except ConflictError as exc:
        print(exc)
        return 1

    print(f"Demo database created: {path}")
    for item in summary:
        print(f"  username: {item['username']}   password: {item['password']}   "
              f"({item['courses']} courses, {item['tasks']} tasks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())