import streamlit as st

from ui import dashboard


def student_pages():
    return [
        st.Page(dashboard.dashboard_page, title="Dashboard", url_path="dashboard", default=True),
    ]


# Har role ko apne pages milte hain. Naya role ya page yahan add hota hai.
ROLE_PAGES = {
    "student": student_pages,
}


def pages_for_role(role):
    builder = ROLE_PAGES.get(role)
    return builder() if builder else []