import streamlit as st

from src.utils.exceptions import AppError, AuthenticationError
from ui import session


def call(func, *args, **kwargs):
    """Service function chalata hai. Session expire ho to logout, koi aur error ho to dikha kar rok deta hai."""
    try:
        return func(*args, **kwargs)
    except AuthenticationError as exc:
        session.logout(st.session_state, str(exc))
        st.rerun()
    except AppError as exc:
        st.error(str(exc))
        st.stop()