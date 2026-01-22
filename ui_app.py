"""
MEMORIA NEXUS - Minimalist RAG Intelligence Interface.

Grok-Style: Pure black, monochrome, high-end terminal aesthetic.
Run: streamlit run ui_app.py
"""

import sys
import time
from pathlib import Path
from typing import Any

import requests
import streamlit as st

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from shared.theme import get_grok_styles, render_bridge_badges
from shared.gitlab_selector import render_gitlab_selector

# =============================================================================
# CONFIGURATION
# =============================================================================

API_BASE_URL = "http://localhost:8000/api/v1"
POLL_INTERVAL_SECONDS = 2

# =============================================================================
# HELPER FUNCTIONS
# =============================================================================


def get_language_from_path(file_path: str) -> str:
    """Extract language from file extension."""
    ext_map = {
        ".kt": "kotlin",
        ".java": "java",
        ".swift": "swift",
        ".dart": "dart",
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".md": "markdown",
        ".json": "json",
        ".yaml": "yaml",
        ".yml": "yaml",
    }
    for ext, lang in ext_map.items():
        if file_path.endswith(ext):
            return lang
    return "text"


def api_request(
    method: str,
    endpoint: str,
    json_data: dict[str, Any] | None = None,
    timeout: int = 120,
) -> dict[str, Any] | None:
    """Make API request with error handling."""
    url = f"{API_BASE_URL}{endpoint}"
    try:
        if method.upper() == "GET":
            response = requests.get(url, timeout=timeout)
        else:
            response = requests.post(url, json=json_data, timeout=timeout)

        response.raise_for_status()
        return response.json()
    except requests.exceptions.ConnectionError:
        st.toast("Connection Error: Backend unreachable", icon="⚠")
        return None
    except requests.exceptions.Timeout:
        st.toast("Request timed out", icon="⚠")
        return None
    except requests.exceptions.HTTPError as e:
        st.toast(f"API Error: {e}", icon="⚠")
        return None
    except Exception as e:
        st.toast(f"Error: {e}", icon="⚠")
        return None


# =============================================================================
# SIDEBAR: COMMAND CENTER
# =============================================================================


def render_sidebar() -> None:
    """Render sidebar with ingestion controls."""
    with st.sidebar:
        st.markdown("### COMMAND CENTER")
        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        # Ingestion Section
        st.markdown("#### INGEST")

        git_url = st.text_input(
            "REPOSITORY",
            placeholder="https://github.com/user/repo.git",
            key="ingest_git_url",
        )

        col1, col2 = st.columns(2)
        with col1:
            project_tag = st.text_input(
                "TAG",
                placeholder="project_name",
                key="ingest_project_tag",
            )
        with col2:
            branch = st.text_input(
                "BRANCH",
                value="main",
                key="ingest_branch",
            )

        if st.button("START INGESTION", use_container_width=True):
            if not git_url:
                st.warning("Enter a repository URL")
            else:
                start_ingestion(git_url, project_tag or "default", branch or "main")

        # Ingestion status
        if st.session_state.get("ingestion_task_id"):
            render_ingestion_status()

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        # GitLab Project Selector (PIN-protected)
        try:
            render_gitlab_selector(api_request)
        except Exception as e:
            st.error(f"GitLab error: {e}")
        
        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        # Project Filter
        st.markdown("#### FILTER")
        st.session_state["active_project"] = st.text_input(
            "PROJECT TAG",
            value=st.session_state.get("active_project", ""),
            placeholder="All projects",
            key="project_filter_input",
        )

        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        # Controls
        st.markdown("#### ACTIONS")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("CLEAR CHAT", use_container_width=True):
                st.session_state["chat_history"] = []
                st.rerun()
        with col2:
            if st.button("HEALTH", use_container_width=True):
                health = api_request("GET", "/../health")
                if health and health.get("status") == "healthy":
                    st.toast("Backend online", icon="✅")
                else:
                    st.toast("Backend offline", icon="❌")


def start_ingestion(git_url: str, project_tag: str, branch: str) -> None:
    """Initiate git ingestion."""
    payload = {
        "repo_url": git_url,
        "branch": branch,
        "tag": project_tag,
    }

    with st.spinner("Initiating..."):
        result = api_request("POST", "/ingest/git", json_data=payload)

    if result and result.get("task_id"):
        st.session_state["ingestion_task_id"] = result["task_id"]
        st.toast("Ingestion started", icon="✅")
        st.rerun()


def render_ingestion_status() -> None:
    """Poll and display ingestion status."""
    task_id = st.session_state.get("ingestion_task_id")
    if not task_id:
        return

    result = api_request("GET", f"/ingest/status/{task_id}", timeout=10)

    if result:
        status = result.get("status", "unknown")
        progress = result.get("progress", 0)

        if status in ("completed", "done"):
            st.markdown('<span class="status-success">COMPLETE</span>', unsafe_allow_html=True)
            st.session_state["ingestion_task_id"] = None
        elif status == "failed":
            st.markdown('<span class="status-error">FAILED</span>', unsafe_allow_html=True)
            st.session_state["ingestion_task_id"] = None
        else:
            st.markdown(f'<span class="status-running">{status.upper()}...</span>', unsafe_allow_html=True)
            st.progress(progress / 100 if progress else 0.3)
            time.sleep(POLL_INTERVAL_SECONDS)
            st.rerun()


# =============================================================================
# MAIN AREA: CHAT INTERFACE
# =============================================================================


def render_chat_interface() -> None:
    """Render the main chat interface."""
    # Header
    st.markdown(
        """
        <div style="padding: 24px 0 32px 0;">
            <div class="nexus-title">MEMORIA</div>
            <div class="nexus-subtitle">Bridge Intelligence / Cross-Language Tracing</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Chat history
    for msg in st.session_state.get("chat_history", []):
        if msg["role"] == "user":
            st.markdown(
                f'''
                <div class="msg-user">
                    <div class="msg-label">YOU</div>
                    {msg["content"]}
                </div>
                ''',
                unsafe_allow_html=True,
            )
        else:
            st.markdown('<div class="msg-ai">', unsafe_allow_html=True)
            st.markdown(f'<div class="msg-label">MEMORIA</div>', unsafe_allow_html=True)
            st.markdown(msg["content"])
            st.markdown("</div>", unsafe_allow_html=True)

            # Source evidence
            if msg.get("sources"):
                render_source_evidence(msg["sources"])

    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

    # Chat input
    query = st.chat_input("Ask about your codebase...")

    if query:
        process_chat_query(query)


def process_chat_query(query: str) -> None:
    """Process user query and get AI response."""
    st.session_state.setdefault("chat_history", []).append(
        {"role": "user", "content": query}
    )

    payload: dict[str, Any] = {"query": query, "top_k": 10}

    active_project = st.session_state.get("active_project", "")
    if active_project:
        payload["project_tag"] = active_project

    with st.spinner("Analyzing..."):
        result = api_request("POST", "/chat", json_data=payload)

    if result:
        answer = result.get("answer", "No response generated.")
        sources = result.get("sources", [])

        st.session_state["chat_history"].append(
            {"role": "assistant", "content": answer, "sources": sources}
        )
    else:
        st.session_state["chat_history"].append(
            {
                "role": "assistant",
                "content": "Failed to get response. Check backend connection.",
                "sources": [],
            }
        )

    st.rerun()


def render_source_evidence(sources: list[dict[str, Any]]) -> None:
    """Render source evidence with bridge key visualization."""
    if not sources:
        return

    with st.expander("SOURCE TRACES", expanded=False):
        for idx, source in enumerate(sources):
            file_path = source.get("file_path", "Unknown")
            score = source.get("score", 0)
            content = source.get("content", "")
            metadata = source.get("metadata", {})
            bridge_keys = metadata.get("bridge_keys", [])
            language = metadata.get("language", get_language_from_path(file_path))

            # Source card
            st.markdown(
                f'''
                <div class="source-card">
                    <div class="source-path">{file_path}</div>
                    <span class="source-score">{score:.2f}</span>
                </div>
                ''',
                unsafe_allow_html=True,
            )

            # Bridge keys
            if bridge_keys:
                badges_html = render_bridge_badges(bridge_keys)
                st.markdown(f'<div style="margin: 8px 0;">{badges_html}</div>', unsafe_allow_html=True)

            # Code snippet
            if content:
                display_content = content[:600] + "..." if len(content) > 600 else content
                st.code(display_content, language=language)

            if idx < len(sources) - 1:
                st.markdown('<div class="divider"></div>', unsafe_allow_html=True)


# =============================================================================
# MAIN APP
# =============================================================================


def main() -> None:
    """Main application entry point."""
    st.set_page_config(
        page_title="MEMORIA",
        page_icon="◼",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # Inject Grok-style CSS
    st.markdown(get_grok_styles(), unsafe_allow_html=True)

    # Initialize session state
    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = []
    if "active_project" not in st.session_state:
        st.session_state["active_project"] = ""

    # Render components
    render_sidebar()
    render_chat_interface()


if __name__ == "__main__":
    main()
