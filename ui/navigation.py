import streamlit as st

from ui import analytics_page, availability_page, courses, dashboard, planner, tasks


def student_pages():
    return [
        st.Page(dashboard.dashboard_page, title="Dashboard", url_path="dashboard", default=True),
        st.Page(planner.planner_page, title="Planner", url_path="planner"),
        st.Page(tasks.tasks_page, title="Tasks", url_path="tasks"),
        st.Page(courses.courses_page, title="Courses", url_path="courses"),
        st.Page(availability_page.availability_page, title="Availability",
                url_path="availability"),
        st.Page(analytics_page.analytics_page, title="Analytics", url_path="analytics"),
    ]


# Har role ko apne pages milte hain. Naya role ya page yahan add hota hai.
ROLE_PAGES = {
    "student": student_pages,
}


def pages_for_role(role):
    builder = ROLE_PAGES.get(role)
    return builder() if builder else []
