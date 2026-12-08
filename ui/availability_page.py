from datetime import date

import streamlit as st

from src.services import availability_service
from ui import common, formatting, session


def availability_page():
    token = session.get_token(st.session_state)
    st.title("Study availability")
    common.show_flash()
    st.write("Tell the planner how many hours you can study. Days without a custom value use "
             "your default.")

    default = common.call(availability_service.get_default_hours, token)
    overrides = common.call(availability_service.list_availability, token)

    st.subheader("Default hours per day")
    with st.form("default_hours_form"):
        hours = st.number_input("Hours per day", min_value=0.0, max_value=24.0,
                                value=float(default), step=0.5, key="default_hours_input")
        saved = st.form_submit_button("Save default")
    if saved:
        ok, _ = common.attempt(availability_service.set_default_hours, token, hours)
        if ok:
            common.flash(f"Default availability set to {hours:g} hours per day.")
            st.rerun()

    st.subheader("Set hours for a specific day")
    fid = common.form_id("day_hours")
    with st.form(fid):
        day = st.date_input("Day", value=date.today(), key=f"{fid}_day")
        day_hours = st.number_input("Available hours", min_value=0.0, max_value=24.0,
                                    value=float(default), step=0.5, key=f"{fid}_hours")
        saved_day = st.form_submit_button("Save for this day")
    if saved_day:
        ok, _ = common.attempt(availability_service.set_availability, token, day, day_hours)
        if ok:
            common.flash(f"{day.isoformat()} set to {day_hours:g} hours.")
            common.reset_form("day_hours")
            st.rerun()

    if overrides:
        st.subheader("Custom days")
        st.dataframe(formatting.availability_rows(overrides), hide_index=True)
        reset_day = st.selectbox("Day to reset to the default", sorted(overrides))
        if st.button("Reset this day", key="reset_day_button"):
            ok, _ = common.attempt(availability_service.clear_availability, token, reset_day)
            if ok:
                common.flash(f"{reset_day} now uses the default hours.")
                st.rerun()

    st.subheader("Next 14 days")
    st.dataframe(formatting.capacity_preview(date.today(), 14, overrides, default),
                 hide_index=True)
