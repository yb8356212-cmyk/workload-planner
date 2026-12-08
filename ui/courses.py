import streamlit as st

from src.services import course_service, task_service
from ui import common, formatting, session


def courses_page():
    token = session.get_token(st.session_state)
    st.title("Courses")
    common.show_flash()

    course_list = common.call(course_service.list_courses, token)
    task_list = common.call(task_service.list_tasks, token)
    task_counts = {}
    for task in task_list:
        task_counts[task["course_id"]] = task_counts.get(task["course_id"], 0) + 1

    if course_list:
        st.dataframe(
            [{"Code": c["code"], "Name": c["name"], "Tasks": task_counts.get(c["id"], 0)}
             for c in course_list],
            hide_index=True,
        )
    else:
        st.info("You have no courses yet. Add your first course below.")

    st.subheader("Add a course")
    fid = common.form_id("add_course")
    with st.form(fid):
        code = st.text_input("Course code (for example CS-301)", key=f"{fid}_code")
        name = st.text_input("Course name", key=f"{fid}_name")
        submitted = st.form_submit_button("Add course")
    if submitted:
        ok, course = common.attempt(course_service.create_course, token, name, code)
        if ok:
            common.flash(f"Course {course['code']} added.")
            common.reset_form("add_course")
            st.rerun()

    if not course_list:
        return

    st.subheader("Edit or delete a course")
    by_id = {c["id"]: c for c in course_list}
    chosen = st.selectbox("Course to edit", list(by_id),
                          format_func=lambda cid: formatting.course_label(by_id[cid]))
    course = by_id[chosen]

    with st.form(f"edit_course_form_{chosen}"):
        new_code = st.text_input("Course code", value=course["code"], key=f"edit_course_code_{chosen}")
        new_name = st.text_input("Course name", value=course["name"], key=f"edit_course_name_{chosen}")
        saved = st.form_submit_button("Save changes")
    if saved:
        ok, updated = common.attempt(course_service.update_course, token, chosen,
                                     name=new_name, code=new_code)
        if ok:
            common.flash(f"Course {updated['code']} updated.")
            st.rerun()

    with st.expander("Delete this course"):
        count = task_counts.get(chosen, 0)
        st.warning(f"This also deletes its {count} task(s). It cannot be undone.")
        confirmed = st.checkbox("Yes, delete this course and its tasks",
                                key=f"delete_course_confirm_{chosen}")
        if st.button("Delete course", key=f"delete_course_{chosen}"):
            if not confirmed:
                st.error("Tick the confirmation box first.")
            else:
                ok, _ = common.attempt(course_service.delete_course, token, chosen)
                if ok:
                    common.flash(f"Course {course['code']} deleted.")
                    st.rerun()