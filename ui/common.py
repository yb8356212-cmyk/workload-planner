import streamlit as st

from src.utils.exceptions import AppError, AuthenticationError
from ui import session

FLASH_KEY = "page_flash"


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


def attempt(func, *args, **kwargs):
    """Form ke action ke liye: (True, natija) ya (False, None). Error screen par dikha deta hai."""
    try:
        return True, func(*args, **kwargs)
    except AuthenticationError as exc:
        session.logout(st.session_state, str(exc))
        st.rerun()
    except AppError as exc:
        st.error(str(exc))
        return False, None


def flash(message):
    """Agle run mein dikhane ke liye paigham (rerun ke baad bhi nazar aata hai)."""
    st.session_state[FLASH_KEY] = message


def show_flash():
    message = st.session_state.pop(FLASH_KEY, None)
    if message:
        st.success(message)


def form_id(name):
    """Form ka naam; reset_form ke baad badal jata hai taake form khali ho jaye."""
    return f"{name}_{st.session_state.get(name + '_n', 0)}"


def reset_form(name):
    st.session_state[name + "_n"] = st.session_state.get(name + "_n", 0) + 1