from datetime import date

import streamlit as st

from src.services import conflict_service, priority_service, scheduler_service, workload_service
from ui import common, formatting, session


def planner_page():
    token = session.get_token(st.session_state)
    st.title("Planner")

    priorities_tab, workload_tab, conflicts_tab, schedule_tab = st.tabs(
        ["Priorities", "Workload", "Conflicts", "Schedule"]
    )
    with priorities_tab:
        _priorities(token)
    with workload_tab:
        _workload(token)
    with conflicts_tab:
        _conflicts(token)
    with schedule_tab:
        _schedule(token)


def _priorities(token):
    ranked = common.call(priority_service.get_prioritized_tasks, token)
    st.caption("Priority = (0.5 x Urgency + 0.3 x Importance + 0.2 x Effort) / 5 x 100. "
               "A higher score means you should work on it sooner.")
    if ranked:
        st.dataframe(formatting.priority_rows(ranked), hide_index=True)
    else:
        st.info("You have no pending tasks.")
    with st.expander("How is the priority calculated?"):
        st.write("**Urgency (U)** is 5 when the task is due today or overdue, 4 within 2 days, "
                 "3 within 5 days, 2 within 10 days and 1 after that.")
        st.write("**Importance (I)** is the 1 to 5 value you entered.")
        st.write("**Effort (E)** is 1 for up to 1 hour of remaining work, 2 up to 3 hours, "
                 "3 up to 6 hours, 4 up to 12 hours and 5 above that. Bigger tasks need an "
                 "earlier start.")


def _workload(token):
    st.caption("Work due on a day is the remaining effort of tasks whose deadline is that day. "
               "It is compared with your available study hours.")
    day = st.date_input("Day to analyse", value=date.today(), key="planner_workload_day")

    info = common.call(workload_service.get_day_workload, token, day)
    columns = st.columns(4)
    columns[0].metric("Work due (h)", info["total_hours"])
    columns[1].metric("Available (h)", info["capacity_hours"])
    columns[2].metric("Free (h)", info["free_hours"])
    columns[3].metric("Status", "Overloaded" if info["overloaded"] else "OK")

    week = common.call(workload_service.get_week_workload, token, day)
    st.subheader(f"Week {week['week_start']} to {week['week_end']}")
    columns = st.columns(3)
    columns[0].metric("Work due this week (h)", week["total_hours"])
    columns[1].metric("Available this week (h)", week["capacity_hours"])
    columns[2].metric("Overloaded days", len(week["overloaded_days"]))
    st.dataframe(formatting.workload_week_rows(week), hide_index=True)
    if week["overloaded_days"]:
        st.warning("Work due is more than your available hours on: "
                   + ", ".join(week["overloaded_days"]))


def _show_conflict(item):
    if item["severity"] == "high":
        st.error(item["message"])
    elif item["severity"] == "medium":
        st.warning(item["message"])
    else:
        st.info(item["message"])


def _conflicts(token):
    conflicts = common.call(conflict_service.get_conflicts, token)
    if not conflicts:
        st.success("No conflicts detected. Your plan looks realistic.")
        return
    counts = formatting.conflict_counts(conflicts)
    kinds = ["all"] + list(counts)
    chosen = st.selectbox(
        "Show warnings", kinds,
        format_func=lambda kind: f"All ({len(conflicts)})" if kind == "all"
        else f"{formatting.CONFLICT_TYPE_LABELS.get(kind, kind)} ({counts[kind]})")
    for item in conflicts:
        if chosen == "all" or item["type"] == chosen:
            _show_conflict(item)


def _schedule(token):
    schedule = common.call(scheduler_service.get_schedule, token)
    st.caption("Tasks are planned day by day: earliest deadline first, and higher priority first "
               "when deadlines tie. A day never gets more hours than you have available.")

    columns = st.columns(3)
    columns[0].metric("Hours planned", schedule["total_allocated_hours"])
    columns[1].metric("Days with study time", len(schedule["days"]))
    columns[2].metric("Tasks not fully scheduled", len(schedule["unscheduled"]))

    if schedule["days"]:
        st.subheader("Plan by day")
        st.dataframe(formatting.schedule_day_rows(schedule), hide_index=True)
        st.subheader("What to study")
        st.dataframe(formatting.schedule_rows(schedule), hide_index=True)
    else:
        st.info("Nothing to schedule right now.")

    if schedule["unscheduled"]:
        st.subheader("Could not be fully scheduled")
        st.dataframe(formatting.unscheduled_rows(schedule), hide_index=True)
        st.caption("These tasks need more available hours, an earlier start or a later deadline.")
