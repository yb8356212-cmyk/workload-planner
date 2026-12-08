from datetime import date

import streamlit as st

from src.services import course_service, dependency_service, task_service
from ui import common, formatting, session

STATUSES = ["pending", "in_progress", "completed"]
ALL_COURSES = 0      # course ids 1 se shuru hoti hain, 0 ka matlab 'sab'
ALL_STATUSES = "all"


def _status_label(status):
    return formatting.STATUS_LABELS[status]


def tasks_page():
    token = session.get_token(st.session_state)
    st.title("Tasks")
    common.show_flash()

    course_list = common.call(course_service.list_courses, token)
    if not course_list:
        st.info("Create a course first, then add tasks to it.")
        return
    courses_by_id = {c["id"]: c for c in course_list}
    course_ids = list(courses_by_id)
    all_tasks = common.call(task_service.list_tasks, token)
    prerequisites = common.call(dependency_service.prerequisite_map, token)

    _show_table(courses_by_id, all_tasks, prerequisites)
    _add_form(token, courses_by_id)
    if all_tasks:
        _edit_form(token, courses_by_id, all_tasks)
        _dependencies(token, all_tasks)


def _show_table(courses_by_id, all_tasks, prerequisites):
    left, right = st.columns(2)
    course_filter = left.selectbox(
        "Filter by course", [ALL_COURSES] + list(courses_by_id),
        format_func=lambda cid: "All courses" if cid == ALL_COURSES
        else formatting.course_label(courses_by_id[cid]))
    status_filter = right.selectbox(
        "Filter by status", [ALL_STATUSES] + STATUSES,
        format_func=lambda s: "All statuses" if s == ALL_STATUSES else _status_label(s))

    visible = formatting.filter_tasks(all_tasks, course_filter, status_filter)
    if not all_tasks:
        st.info("No tasks yet. Add your first task below.")
    elif not visible:
        st.write("No tasks match these filters.")
    else:
        st.caption(f"Showing {len(visible)} of {len(all_tasks)} tasks.")
        st.dataframe(formatting.task_rows(visible, all_tasks, prerequisites), hide_index=True)


def _add_form(token, courses_by_id):
    st.subheader("Add a task")
    fid = common.form_id("add_task")
    with st.form(fid):
        course_id = st.selectbox("Course", list(courses_by_id), key=f"{fid}_course",
                                 format_func=lambda cid: formatting.course_label(courses_by_id[cid]))
        title = st.text_input("Title", key=f"{fid}_title")
        due = st.date_input("Due date", value=date.today(), key=f"{fid}_due")
        importance = st.slider("Importance (1 = low, 5 = high)", 1, 5, 3, key=f"{fid}_importance")
        effort = st.number_input("Estimated effort (hours)", min_value=0.25, max_value=200.0,
                                 value=2.0, step=0.25, key=f"{fid}_effort")
        submitted = st.form_submit_button("Add task")
    if submitted:
        ok, task = common.attempt(task_service.create_task, token, course_id, title, due,
                                  importance, effort)
        if ok:
            common.flash(f"Task '{task['title']}' added.")
            common.reset_form("add_task")
            st.rerun()


def _edit_form(token, courses_by_id, all_tasks):
    st.subheader("Edit or delete a task")
    by_id = {t["id"]: t for t in all_tasks}
    course_ids = list(courses_by_id)
    chosen = st.selectbox("Task to edit", list(by_id),
                          format_func=lambda tid: formatting.task_label(by_id[tid]))
    task = by_id[chosen]

    with st.form(f"edit_task_form_{chosen}"):
        title = st.text_input("Title", value=task["title"], key=f"edit_title_{chosen}")
        course_id = st.selectbox(
            "Course", course_ids, index=course_ids.index(task["course_id"]),
            format_func=lambda cid: formatting.course_label(courses_by_id[cid]),
            key=f"edit_course_{chosen}")
        due = st.date_input("Due date", value=date.fromisoformat(task["due_date"]),
                            key=f"edit_due_{chosen}")
        importance = st.slider("Importance (1 = low, 5 = high)", 1, 5, int(task["importance"]),
                               key=f"edit_importance_{chosen}")
        effort = st.number_input("Estimated effort (hours)", min_value=0.01, max_value=200.0,
                                 value=float(task["estimated_effort"]), step=0.25,
                                 key=f"edit_effort_{chosen}")
        spent = st.number_input("Hours spent so far", min_value=0.0, max_value=200.0,
                                value=float(task["hours_spent"]), step=0.25,
                                key=f"edit_spent_{chosen}")
        status = st.selectbox("Status", STATUSES, index=STATUSES.index(task["status"]),
                              format_func=_status_label, key=f"edit_status_{chosen}")
        saved = st.form_submit_button("Save changes")
    if saved:
        ok, updated = common.attempt(
            task_service.update_task, token, chosen, title=title, course_id=course_id,
            due_date=due, importance=importance, estimated_effort=effort,
            hours_spent=spent, status=status)
        if ok:
            common.flash(f"Task '{updated['title']}' updated.")
            st.rerun()

    with st.expander("Delete this task"):
        st.warning("This cannot be undone.")
        confirmed = st.checkbox("Yes, delete this task", key=f"delete_task_confirm_{chosen}")
        if st.button("Delete task", key=f"delete_task_{chosen}"):
            if not confirmed:
                st.error("Tick the confirmation box first.")
            else:
                ok, _ = common.attempt(task_service.delete_task, token, chosen)
                if ok:
                    common.flash(f"Task '{task['title']}' deleted.")
                    st.rerun()


def _dependencies(token, all_tasks):
    st.subheader("Dependencies")
    st.caption("A task cannot be completed until all of its prerequisites are completed.")
    by_id = {t["id"]: t for t in all_tasks}
    chosen = st.selectbox("Task that depends on others", list(by_id),
                          format_func=lambda tid: formatting.task_label(by_id[tid]))
    current = common.call(dependency_service.list_prerequisites, token, chosen)

    if current:
        st.write("Must be completed first:")
        st.dataframe(
            [{"Prerequisite": p["title"], "Due": p["due_date"], "Status": _status_label(p["status"])}
             for p in current],
            hide_index=True,
        )
        remove_id = st.selectbox("Prerequisite to remove", [p["id"] for p in current],
                                 format_func=lambda pid: by_id[pid]["title"],
                                 key=f"remove_prereq_select_{chosen}")
        if st.button("Remove prerequisite", key=f"remove_prereq_{chosen}"):
            ok, _ = common.attempt(dependency_service.remove_dependency, token, chosen, remove_id)
            if ok:
                common.flash("Prerequisite removed.")
                st.rerun()
    else:
        st.write("This task has no prerequisites.")

    candidates = formatting.available_prerequisites(by_id[chosen], all_tasks,
                                                    [p["id"] for p in current])
    if candidates:
        add_id = st.selectbox("Prerequisite to add", [t["id"] for t in candidates],
                              format_func=lambda tid: formatting.task_label(by_id[tid]),
                              key=f"add_prereq_select_{chosen}")
        if st.button("Add prerequisite", key=f"add_prereq_{chosen}"):
            ok, _ = common.attempt(dependency_service.add_dependency, token, chosen, add_id)
            if ok:
                common.flash("Prerequisite added.")
                st.rerun()