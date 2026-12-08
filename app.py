import streamlit as st

from src.db.connection import init_db
from ui import auth_pages, navigation, session

st.set_page_config(page_title="Academic Workload Planner", layout="wide")


@st.cache_resource
def prepare_database():
    init_db()   # table pehle se hon to kuch nahi karta
    return True


def render_sidebar(user):
    with st.sidebar:
        st.caption(f"Signed in as **{user['username']}** ({user['role']})")
        if st.button("Log out", key="logout_button"):
            session.logout(st.session_state, "You have been logged out.")
            st.rerun()


prepare_database()
user = session.current_user(st.session_state)   # token har baar server par check hota hai

if user is None:
    page = st.navigation(
        [st.Page(auth_pages.login_page, title="Log in", url_path="login", default=True)]
    )
else:
    pages = navigation.pages_for_role(user["role"])
    if not pages:
        render_sidebar(user)
        st.error("No dashboard is available for your role yet.")
        st.stop()
    page = st.navigation(pages)
    render_sidebar(user)

page.run()