from datetime import date

import streamlit as st

from src.services import analytics_service, conflict_service, priority_service, scheduler_service
from ui import common, session

TOP_PRIORITIES = 5
VISIBLE_WARNINGS = 6


def _show_warning(item):
    if item["severity"] == "high":
        st.error(item["message"])
    elif item["severity"] == "medium":
        st.warning(item["message"])
    else:
        st.info(item["message"])


def dashboard_page():
    token = session.get_token(st.session_state)
    st.title("Dashboard")

    progress = common.call(analytics_service.get_progress, token)
    if progress["total_tasks"] == 0:
        st.info("You have no tasks yet. Add courses and tasks to get started.")
        return

    columns = st.columns(5)
    columns[0].metric("Completed", f"{progress['completed_tasks']} / {progress['total_tasks']}")
    columns[1].metric("Pending", progress["pending_tasks"])
    columns[2].metric("Overdue", progress["overdue_tasks"])
    columns[3].metric("Hours remaining", progress["remaining_hours"])
    columns[4].metric("Completion", f"{progress['completion_percentage']}%")
    st.progress(min(max(progress["completion_percentage"] / 100, 0.0), 1.0))

    st.subheader("Top priorities")
    ranked = common.call(priority_service.get_prioritized_tasks, token)
    if ranked:
        st.dataframe(
            [
                {
                    "Task": t["title"],
                    "Course": t["course_code"],
                    "Due": t["due_date"],
                    "Priority": t["priority_score"],
                    "Hours left": t["remaining_effort"],
                    "Overdue": "yes" if t["is_overdue"] else "",
                }
                for t in ranked[:TOP_PRIORITIES]
            ],
            hide_index=True,
        )
    else:
        st.write("All tasks are completed. Nice work!")

    st.subheader("Planning warnings")
    conflicts = common.call(conflict_service.get_conflicts, token)
    if not conflicts:
        st.success("No conflicts detected.")
    else:
        st.write(f"{len(conflicts)} warning(s) found, most serious first.")
        for item in conflicts[:VISIBLE_WARNINGS]:
            _show_warning(item)
        if len(conflicts) > VISIBLE_WARNINGS:
            with st.expander(f"Show all {len(conflicts)} warnings"):
                for item in conflicts[VISIBLE_WARNINGS:]:
                    _show_warning(item)

    st.subheader("Today's study plan")
    schedule = common.call(scheduler_service.get_schedule, token)
    today = date.today().isoformat()
    todays = next((d for d in schedule["days"] if d["day"] == today), None)
    if todays:
        st.dataframe(
            [
                {"Task": a["title"], "Course": a["course_code"], "Hours": a["hours"]}
                for a in todays["allocations"]
            ],
            hide_index=True,
        )
        st.caption(f"{todays['allocated_hours']} of {todays['capacity_hours']} available hours planned.")
    else:
        st.write("Nothing is scheduled for today.")
    if schedule["unscheduled"]:
        st.warning(f"{len(schedule['unscheduled'])} task(s) could not be fully scheduled "
                   f"with your available hours.")