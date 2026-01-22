"""
GitLab Project Selector Component for MEMORIA NEXUS.

PIN-protected interface for browsing and selecting GitLab projects.
"""

from typing import Any

import streamlit as st

from shared.theme import render_bridge_badge

# =============================================================================
# CONSTANTS
# =============================================================================

DEFAULT_PIN = "272727"
SESSION_KEY_UNLOCKED = "gitlab_unlocked"
SESSION_KEY_PIN_ATTEMPTS = "gitlab_pin_attempts"
MAX_PIN_ATTEMPTS = 3

# =============================================================================
# PIN PROTECTION
# =============================================================================


def check_pin_unlock() -> bool:
    """Check if GitLab features are unlocked."""
    return st.session_state.get(SESSION_KEY_UNLOCKED, False)


def render_pin_input() -> None:
    """Render PIN input interface."""
    st.markdown("#### SECURE ACCESS")
    st.markdown(
        '<div style="color: #888; font-size: 0.85rem; margin-bottom: 16px;">Enter PIN to access GitLab features</div>',
        unsafe_allow_html=True,
    )

    # PIN input
    pin = st.text_input(
        "PIN CODE",
        type="password",
        max_chars=6,
        placeholder="Enter 6-digit PIN",
        key="gitlab_pin_input",
    )

    # Unlock button
    if st.button("UNLOCK", use_container_width=True):
        attempts = st.session_state.get(SESSION_KEY_PIN_ATTEMPTS, 0)

        if attempts >= MAX_PIN_ATTEMPTS:
            st.error("Maximum attempts exceeded. Refresh to try again.")
            return

        if pin == DEFAULT_PIN:
            st.session_state[SESSION_KEY_UNLOCKED] = True
            st.session_state[SESSION_KEY_PIN_ATTEMPTS] = 0
            st.toast("Access granted", icon="✅")
            st.rerun()
        else:
            st.session_state[SESSION_KEY_PIN_ATTEMPTS] = attempts + 1
            remaining = MAX_PIN_ATTEMPTS - (attempts + 1)
            st.error(f"Invalid PIN. {remaining} attempts remaining.")


# =============================================================================
# PROJECT SELECTOR
# =============================================================================


def render_gitlab_selector(api_request_fn) -> None:
    """
    Render GitLab project selector interface.

    Args:
        api_request_fn: Function to make API requests (from ui_app.py).
    """
    # Check if unlocked
    if not check_pin_unlock():
        render_pin_input()
        return

    # Unlocked - show project selector
    st.markdown("#### GITLAB PROJECTS")

    # Group ID input
    group_id = st.number_input(
        "GROUP ID",
        min_value=1,
        value=st.session_state.get("gitlab_group_id", 1),
        help="Enter your GitLab group ID",
        key="gitlab_group_input",
    )

    # Fetch projects button
    if st.button("FETCH PROJECTS", use_container_width=True):
        with st.spinner("Loading projects..."):
            result = api_request_fn("GET", f"/gitlab/groups/{group_id}/projects")

        if result:
            st.session_state["gitlab_projects"] = result.get("projects", [])
            st.session_state["gitlab_group_id"] = group_id
            st.toast(f"Loaded {len(result.get('projects', []))} projects", icon="✅")
            st.rerun()
        else:
            st.error("Failed to fetch projects")

    # Display projects if loaded
    projects = st.session_state.get("gitlab_projects", [])
    if projects:
        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
        st.markdown(f"**{len(projects)} PROJECTS FOUND**")

        # Project selection
        project_options = {
            f"{p['name']} ({p['path']})": p for p in projects
        }

        selected_name = st.selectbox(
            "SELECT PROJECT",
            options=list(project_options.keys()),
            key="gitlab_project_select",
        )

        if selected_name:
            selected_project = project_options[selected_name]

            # Show project details
            with st.expander("PROJECT DETAILS", expanded=True):
                st.markdown(f"**Name:** {selected_project['name']}")
                st.markdown(f"**Path:** {selected_project['path']}")
                st.markdown(f"**URL:** {selected_project['http_url_to_repo']}")

                if selected_project.get("description"):
                    st.markdown(f"**Description:** {selected_project['description']}")

            # Ingestion form
            render_ingestion_form(selected_project, api_request_fn)

    # Lock button
    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
    if st.button("LOCK GITLAB", use_container_width=True):
        st.session_state[SESSION_KEY_UNLOCKED] = False
        st.session_state["gitlab_projects"] = []
        st.rerun()


def render_ingestion_form(project: dict[str, Any], api_request_fn) -> None:
    """
    Render ingestion configuration form.

    Args:
        project: Selected GitLab project data.
        api_request_fn: Function to make API requests.
    """
    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)
    st.markdown("#### INGESTION CONFIG")

    with st.form("gitlab_ingest_form", clear_on_submit=False):
        # Branch (required)
        branch = st.text_input(
            "BRANCH *",
            value="main",
            placeholder="main/master/develop",
            help="Required: Git branch to ingest",
        )

        # Project Tag (required)
        project_tag = st.text_input(
            "PROJECT TAG *",
            value=project["path"],
            placeholder="unique_project_identifier",
            help="Required: Unique tag for this project",
        )

        # Context Description (required)
        context_description = st.text_area(
            "CONTEXT DESCRIPTION *",
            placeholder="Describe what this project does, key features, tech stack...",
            help="Required: Context to help AI understand the codebase",
            height=100,
        )

        # Submit button
        submitted = st.form_submit_button("START INGESTION", use_container_width=True)

        if submitted:
            # Validate required fields
            if not branch:
                st.error("Branch is required")
                return
            if not project_tag:
                st.error("Project tag is required")
                return
            if not context_description or len(context_description.strip()) < 10:
                st.error("Context description is required (min 10 characters)")
                return

            # Start ingestion
            start_gitlab_ingestion(
                project=project,
                branch=branch,
                project_tag=project_tag,
                context_description=context_description,
                api_request_fn=api_request_fn,
            )


def start_gitlab_ingestion(
    project: dict[str, Any],
    branch: str,
    project_tag: str,
    context_description: str,
    api_request_fn,
) -> None:
    """
    Start GitLab project ingestion.

    Args:
        project: GitLab project data.
        branch: Git branch.
        project_tag: Project identifier.
        context_description: Context metadata.
        api_request_fn: Function to make API requests.
    """
    payload = {
        "repo_url": project["http_url_to_repo"],
        "branch": branch,
        "tag": project_tag,
        "context_description": context_description,
    }

    with st.spinner("Starting ingestion..."):
        result = api_request_fn("POST", "/ingest/git", json_data=payload)

    if result and result.get("task_id"):
        st.session_state["ingestion_task_id"] = result["task_id"]
        st.success(f"Ingestion started for **{project['name']}**")
        st.toast("Task queued", icon="✅")
        st.rerun()
    else:
        st.error("Failed to start ingestion")
