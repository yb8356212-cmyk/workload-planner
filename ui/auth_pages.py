import streamlit as st

from src.services import auth_service as auth
from src.utils.exceptions import AppError
from ui import session


def login_page():
    st.title("Academic Workload Planner")
    st.caption("Plan, prioritize, schedule and monitor your academic work.")

    flash = st.session_state.pop(session.FLASH_KEY, None)
    if flash:
        st.info(flash)

    login_tab, register_tab = st.tabs(["Log in", "Register"])

    with login_tab:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log in")
        if submitted:
            try:
                session.login(st.session_state, username, password)
            except AppError as exc:
                st.error(str(exc))
            else:
                st.rerun()

    with register_tab:
        with st.form("register_form"):
            new_username = st.text_input("Username (3-30 lowercase letters, digits or _)")
            email = st.text_input("Email")
            new_password = st.text_input("Password (at least 8 characters)", type="password")
            confirm = st.text_input("Confirm password", type="password")
            created = st.form_submit_button("Create account")
        if created:
            if new_password != confirm:
                st.error("Passwords do not match.")
            else:
                try:
                    auth.register_user(new_username, email, new_password)
                except AppError as exc:
                    st.error(str(exc))
                else:
                    st.success("Account created. You can log in now.")

    with st.expander("Demo accounts (local demo only)"):
        st.write("After running `python -m seed.seed_data` you can log in with "
                 "`demo_ayesha` or `demo_bilal`. Password: `DemoPass123`.")