import streamlit as st

from src.services import analytics_service
from ui import common, formatting, session


def analytics_page():
    token = session.get_token(st.session_state)
    st.title("Progress analytics")

    progress = common.call(analytics_service.get_progress, token)
    if progress["total_tasks"] == 0:
        st.info("You have no tasks yet. Add courses and tasks to see your progress.")
        return

    first = st.columns(4)
    first[0].metric("Total tasks", progress["total_tasks"])
    first[1].metric("Completed", progress["completed_tasks"])
    first[2].metric("Pending", progress["pending_tasks"])
    first[3].metric("Overdue", progress["overdue_tasks"])

    second = st.columns(4)
    second[0].metric("Hours remaining", progress["remaining_hours"])
    second[1].metric("Total estimated hours", progress["total_estimated_hours"])
    second[2].metric("Tasks completed", f"{progress['completion_percentage']}%")
    second[3].metric("Effort completed", f"{progress['effort_completion_percentage']}%")

    st.caption("'Tasks completed' counts finished tasks. 'Effort completed' counts hours: "
               "finished tasks plus the hours already spent on unfinished ones.")
    st.progress(min(max(progress["effort_completion_percentage"] / 100, 0.0), 1.0))

    st.subheader("By course")
    st.dataframe(formatting.course_progress_rows(progress["by_course"]), hide_index=True)
    for course in progress["by_course"]:
        st.write(f"**{course['course_code']}** - {course['course_name']}")
        st.progress(min(max(course["completion_percentage"] / 100, 0.0), 1.0))
        st.caption(f"{course['completed_tasks']} of {course['total_tasks']} tasks completed "
                   f"({course['completion_percentage']}%), {course['remaining_hours']} hours left")
