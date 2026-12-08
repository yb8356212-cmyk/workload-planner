# Academic Workload Planner

A multi-user application that helps a student plan, prioritize, schedule and monitor academic
work. Students enter courses, tasks, deadlines, estimated effort, importance, task
dependencies and daily study availability. The application calculates priorities, analyses
workload, detects deadline conflicts, suggests a study schedule and shows progress.

Course project for **CSC3109 Introduction to Software Engineering**, SZABIST University Larkana.

## Features

| Requirement | What it does |
|---|---|
| FR-01 | Create, view, update and delete courses and tasks |
| FR-02 | Priority score from Urgency (U), Importance (I) and Effort (E) |
| FR-03 | Daily and weekly workload compared with available study hours |
| FR-04 | Conflicts: overdue tasks, overloaded days, clustered deadlines, not enough time, impossible dependencies |
| FR-05 | Study schedule that never exceeds daily capacity and reports tasks that do not fit |
| FR-06 | Task dependencies (no self or circular dependencies, no completing before prerequisites) |
| FR-07 | Progress analytics calculated from the stored data |
| FR-08 | Registration and login, bcrypt password hashing, duplicate account protection |
| FR-09 | JWT authentication (signed, expiring tokens, checked on every action) |
| FR-10 | Separate Streamlit pages, navigation chosen by user role |
| FR-11 | Logout clears the token and all session data; expired tokens force a new login |

## Technology

Python 3.10 or newer (developed and tested with 3.13), Streamlit, SQLite, PyJWT, bcrypt, pytest.

## Run it on a clean computer

Run these commands in a terminal inside the project folder.

**Windows (PowerShell)**

```powershell
python -m venv venv
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned   # only if activation is blocked
venv\Scripts\activate
pip install -r requirements.txt
```

**macOS / Linux**

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 1. Create the demo data (optional but recommended)

```
python -m seed.seed_data
```

This creates a local database file `workload.db` with two demo students, each with 6 to 7
courses and 8 to 12 tasks per course. To rebuild it from scratch use
`python -m seed.seed_data --reset`.

| Demo account | Password |
|---|---|
| `demo_ayesha` | `DemoPass123` |
| `demo_bilal` | `DemoPass123` |

These accounts exist only on your own computer for demonstration. You can also register
your own account on the login page and enter your own data.

### 2. Start the application

```
streamlit run app.py
```

Open the address shown in the terminal (normally http://localhost:8501). The database is
created automatically on first start. Stop the application with `Ctrl + C`.

### 3. Run the automated tests

```
python -m pytest
```

Tests use their own temporary databases and a test-only JWT secret. They never read or
change `workload.db`.

## Configuration

| Environment variable | Purpose | Default |
|---|---|---|
| `WORKLOAD_JWT_SECRET` | Key used to sign login tokens | a built-in development value |
| `WORKLOAD_DB_PATH` | Database file to use | `workload.db` in the project folder |

The built-in JWT value is for local demonstration only. Set your own long random value for
any other use:

```powershell
$env:WORKLOAD_JWT_SECRET = "put-a-long-random-value-here"      # Windows PowerShell
```

```bash
export WORKLOAD_JWT_SECRET="put-a-long-random-value-here"      # macOS / Linux
```

## Architecture

```
Streamlit pages (ui/)            presentation only, no business rules
        |
Application services (src/services/)   authentication, authorization, priority, workload,
        |                              dependencies, conflicts, scheduling, analytics
Repositories (src/db/)           SQL queries; every query is limited to the owning user
        |
SQLite database
```

* Every service function receives the login token, validates the signature and expiry, and
  then works only with that user's records. Asking for another user's record gives "not
  found".
* Passwords are stored only as bcrypt hashes.
* Tokens live in the server-side Streamlit session. Refreshing the page or logging out ends
  the session. Tokens expire after 60 minutes.

## How the calculations work

**Priority** = (0.5 x U + 0.3 x I + 0.2 x E) / 5 x 100, from 20 to 100.
U is 5 when due today or overdue, 4 within 2 days, 3 within 5 days, 2 within 10 days, else 1.
I is the 1 to 5 importance entered by the student. E is 1 for up to 1 hour of remaining work,
2 up to 3 hours, 3 up to 6 hours, 4 up to 12 hours, else 5.

**Schedule** is built one day at a time starting today. For each day the available hours are
filled with tasks that are ready (remaining work, deadline not passed, prerequisites
completed), choosing the earliest deadline first and the higher priority when deadlines tie.
A task that must be done before another inherits the earlier deadline. A day never gets more
hours than the student has available. Work that does not fit is listed with a reason.

## Project structure

```
app.py                  Streamlit entry point and navigation
seed/seed_data.py       demo users and sample data
src/db/                 database connection, schema, repositories
src/services/           business logic
src/utils/              validation, configuration, helpers, exceptions
ui/                     Streamlit pages and display helpers
tests/                  unit and integration tests
docs/                   SRS, SDS and STS documents
.github/workflows/      GitHub Actions workflow (CI)
```

## Continuous integration

`.github/workflows/ci.yml` runs the full test suite on every push and pull request using a
test-only JWT secret supplied through the workflow configuration.

## Troubleshooting

* `ModuleNotFoundError: No module named 'src'` : run the commands from the project folder.
* Activation blocked on Windows: run
  `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` and try again.
* Start from fresh demo data: `python -m seed.seed_data --reset`.

## Out of scope

Cloud deployment, third-party APIs, advanced AI or machine learning, mobile or web
(non-Streamlit) applications, and a commercial-grade product.
