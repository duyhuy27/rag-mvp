"""
MEMORIA NEXUS - Minimalist RAG Intelligence Interface.

Grok-Style: Pure black, monochrome, high-end terminal aesthetic.
Run: streamlit run ui_app.py
"""

import html
import sys
from pathlib import Path
from typing import Any

import requests
import streamlit as st

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from shared.theme import get_grok_styles, render_bridge_badges
from shared.gitlab_selector import render_gitlab_selector

# Import rule manager
try:
    from app.core.code_rules import get_rule_manager
    RULE_MANAGER_AVAILABLE = True
except ImportError:
    RULE_MANAGER_AVAILABLE = False
    def get_rule_manager():
        return None

# =============================================================================
# CONFIGURATION
# =============================================================================

API_BASE_URL = "http://localhost:8000/api/v1"
# Base URL for static pages (Graph Visualization) - same host as API
VISUALIZATION_BASE = API_BASE_URL.replace("/api/v1", "").rstrip("/")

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
        elif method.upper() == "DELETE":
            response = requests.delete(url, timeout=timeout)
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
# MR REVIEW UI
# =============================================================================


def render_mr_review_panel() -> None:
    """Render Merge Request review controls."""
    st.markdown("#### MR REVIEW")

    mr_url = st.text_input(
        "MR URL",
        placeholder="https://gitlab.com/project/repo/-/merge_requests/123",
        key="mr_review_url",
    )
    jira_description = st.text_area(
        "JIRA DESCRIPTION (optional)",
        key="mr_review_jira_desc",
        height=120,
    )
    reviewer_description = st.text_area(
        "REVIEWER NOTES (optional)",
        key="mr_review_reviewer_desc",
        height=120,
    )
    telegram_chat_id = st.text_input(
        "TELEGRAM CHAT ID (optional)",
        key="mr_review_telegram_chat_id",
        help="Override default chat ID if needed",
    )

    if st.button("FETCH MR DETAILS", use_container_width=True):
        if not mr_url:
            st.warning("Enter a GitLab MR URL")
        else:
            preview = api_request(
                "POST",
                "/review/mr-details",
                json_data={"mr_url": mr_url},
                timeout=30,
            )
            if preview:
                st.session_state["mr_preview"] = preview
                st.session_state["mr_confirm_open"] = True

    if st.session_state.get("mr_confirm_open") and st.session_state.get("mr_preview"):
        preview = st.session_state["mr_preview"]
        st.markdown("---")
        st.markdown("**CONFIRM CONTEXT**")
        st.markdown(f"- MR: {preview.get('title', '')}")
        st.markdown(f"- Author: {preview.get('author', '')}")
        st.markdown(f"- URL: {preview.get('web_url', '')}")
        if jira_description:
            st.markdown("- Jira: Provided")
        if reviewer_description:
            st.markdown("- Reviewer Notes: Provided")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("CONFIRM & ANALYZE", use_container_width=True):
                project_type = st.session_state.get("rules_project_type", "flutter")
                payload = {
                    "mr_url": mr_url,
                    "jira_description": jira_description or None,
                    "reviewer_description": reviewer_description or None,
                    "telegram_chat_id": telegram_chat_id or None,
                    "project_type": project_type,
                }
                with st.spinner("Analyzing MR..."):
                    result = api_request(
                        "POST",
                        "/review/analyze-from-mr",
                        json_data=payload,
                        timeout=180,
                    )
                if result:
                    st.session_state["mr_review_result"] = result
                st.session_state["mr_confirm_open"] = False
                st.rerun()
        with col2:
            if st.button("CANCEL", use_container_width=True):
                st.session_state["mr_confirm_open"] = False
                st.session_state.pop("mr_preview", None)
                st.rerun()

    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)


def render_mr_review_results() -> None:
    """Render MR review results in main area."""
    result = st.session_state.get("mr_review_result")
    if not result:
        return

    st.markdown("## MR REVIEW REPORT")
    st.markdown(f"**MR:** {result.get('mr_title', '')} — @{result.get('mr_author', '')}")
    st.markdown(f"**Telegram:** {'SENT' if result.get('telegram_sent') else 'FAILED'}")
    st.markdown("---")
    st.markdown(result.get("report", "No report generated."))

    reasoning_trace = result.get("reasoning_trace", [])
    if reasoning_trace:
        with st.expander("🧠 Review Reasoning Trace", expanded=False):
            for step in reasoning_trace:
                st.markdown(f"- {step}")


def render_rules_config_panel() -> None:
    """Render code review rules configuration panel."""
    if not RULE_MANAGER_AVAILABLE:
        return
    
    st.markdown("#### CODE REVIEW RULES")
    
    project_type = st.selectbox(
        "PROJECT TYPE",
        options=["flutter", "native", "general"],
        index=0,
        key="rules_project_type",
        help="Select project type to view applicable rules",
    )
    
    try:
        rule_manager = get_rule_manager()
        rules = rule_manager.get_rules_for_project(project_type)
        
        if not rules:
            st.info("No rules configured for this project type.")
            return
        
        # Group by category
        rules_by_category = {}
        for rule in rules:
            category = rule.category
            if category not in rules_by_category:
                rules_by_category[category] = []
            rules_by_category[category].append(rule)
        
        # Display rules by category
        for category, category_rules in rules_by_category.items():
            with st.expander(f"📋 {category.upper().replace('_', ' ')} ({len(category_rules)})", expanded=False):
                for rule in category_rules:
                    severity_icon = {
                        "error": "❌",
                        "warning": "⚠️",
                        "info": "ℹ️",
                    }.get(rule.severity, "📝")
                    
                    col1, col2 = st.columns([1, 4])
                    with col1:
                        enabled = st.checkbox(
                            "",
                            value=rule.enabled,
                            key=f"rule_{rule.id}",
                            help=f"{severity_icon} {rule.severity.upper()}",
                        )
                        # Update rule if changed (check in session state to avoid rerun loop)
                        state_key = f"rule_{rule.id}_enabled"
                        if state_key not in st.session_state:
                            st.session_state[state_key] = rule.enabled
                        
                        if enabled != st.session_state[state_key]:
                            rule_manager.enable_rule(rule.id, enabled)
                            st.session_state[state_key] = enabled
                            st.rerun()
                    
                    with col2:
                        st.markdown(f"**{rule.name}**")
                        st.caption(rule.description)
        
        # Summary
        enabled_count = sum(1 for r in rules if r.enabled)
        st.caption(f"📊 {enabled_count}/{len(rules)} rules enabled")
        
        # Reset button
        if st.button("🔄 Reset to Defaults", use_container_width=True, key="reset_rules"):
            # Reload default rules
            rule_manager._load_default_rules()
            st.success("Rules reset to defaults")
            st.rerun()
            
    except Exception as e:
        st.error(f"Error loading rules: {e}")


# =============================================================================
# SIDEBAR: COMMAND CENTER
# =============================================================================


def render_sidebar() -> None:
    """Render sidebar with ingestion controls."""
    with st.sidebar:
        st.markdown("### COMMAND CENTER")
        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        # GitLab Project Selector (PIN-protected)
        try:
            render_gitlab_selector(api_request)
        except Exception as e:
            st.error(f"GitLab error: {e}")
        
        st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

        # MR Review Section
        render_mr_review_panel()

        # Code Review Rules Configuration
        render_rules_config_panel()

        # Project Filter (@Mentions)
        st.markdown("#### FILTER (@MENTIONS)")
        
        # Fetch available project tags on first load
        if "project_tags" not in st.session_state:
            tags_response = api_request("GET", "/metadata/project-tags")
            st.session_state["project_tags"] = tags_response.get("tags", []) if tags_response else []
        
        selected_projects = st.multiselect(
            "SELECT PROJECTS",
            options=st.session_state.get("project_tags", []),
            default=st.session_state.get("selected_projects", []),
            help="Use @mentions to filter by project. Leave empty for all projects.",
            key="project_filter_multiselect",
        )
        st.session_state["selected_projects"] = selected_projects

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

    # MR review results (if any)
    render_mr_review_results()

    # Chat history
    for idx, msg in enumerate(st.session_state.get("chat_history", [])):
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

            # Deep ask: Gemini-style thinking steps (show first, then answer)
            if msg.get("is_deep") and msg.get("reasoning_trace"):
                st.markdown('<div class="thinking-block">', unsafe_allow_html=True)
                st.markdown(
                    '<div class="thinking-header">💭 Thinking</div>',
                    unsafe_allow_html=True,
                )
                for i, step in enumerate(msg["reasoning_trace"], 1):
                    safe_step = html.escape(str(step))
                    st.markdown(
                        f'<div class="thinking-step"><span class="thinking-num">{i}</span> {safe_step}</div>',
                        unsafe_allow_html=True,
                    )
                st.markdown("</div>", unsafe_allow_html=True)
                st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

            st.markdown(msg["content"])
            st.markdown("</div>", unsafe_allow_html=True)

            # Fast mode: collapsible reasoning trace
            if not msg.get("is_deep") and msg.get("reasoning_trace"):
                with st.expander("🧠 View Thought Process", expanded=False):
                    for step in msg["reasoning_trace"]:
                        st.markdown(f"- {step}")

            # Graph Context
            if msg.get("graph_context"):
                with st.expander("🔗 Graph Context Used", expanded=False):
                    st.code(msg["graph_context"], language="text")

            # Query cho Graph Visualization (khi có channel/method từ RAG)
            if msg.get("visualization_queries"):
                st.markdown("**🔗 Query cho Graph Visualization**")
                for vq in msg["visualization_queries"]:
                    method_name = vq.get("method_name", "")
                    channel = vq.get("channel") or ""
                    params = f"method={method_name}"
                    if channel:
                        params += f"&channel={channel}"
                    url = f"{VISUALIZATION_BASE}/static/graph_visualization.html?{params}"
                    label = f"`{method_name}`" + (f" (channel: `{channel}`)" if channel else "")
                    st.markdown(f"- {label} → [Mở Visualization]({url})")

            # Source evidence
            if msg.get("sources"):
                render_source_evidence(msg["sources"])
            
            # Feedback button
            col1, col2 = st.columns([1, 5])
            with col1:
                if st.button("🔧 Correct AI", key=f"correct_{idx}"):
                    st.session_state[f"show_feedback_{idx}"] = True
            
            # Show feedback modal if button clicked
            if st.session_state.get(f"show_feedback_{idx}"):
                with st.expander("✏️ What is the correct logic?", expanded=True):
                    correction = st.text_area(
                        "Provide the correct answer or explanation:",
                        key=f"correction_{idx}",
                        height=150,
                    )
                    
                    col1, col2 = st.columns([1, 1])
                    with col1:
                        if st.button("Submit Correction", key=f"submit_{idx}"):
                            # Get project_tag from selected projects
                            selected_projects = st.session_state.get("selected_projects", [])
                            project_tag = selected_projects[0] if selected_projects else "general"
                            
                            feedback_payload = {
                                "query": msg.get("original_query", ""),
                                "correction": correction,
                                "project_tag": project_tag,
                            }
                            
                            feedback_response = api_request("POST", "/chat/feedback", json_data=feedback_payload)
                            
                            if feedback_response:
                                st.success("✅ Correction saved! Team Brain will learn from this.")
                                st.session_state[f"show_feedback_{idx}"] = False
                                st.rerun()
                    
                    with col2:
                        if st.button("Cancel", key=f"cancel_{idx}"):
                            st.session_state[f"show_feedback_{idx}"] = False
                            st.rerun()

    st.markdown('<div class="divider"></div>', unsafe_allow_html=True)

    # Chat mode + Clear history
    st.markdown('<p class="msg-label">MODE</p>', unsafe_allow_html=True)
    col_mode, col_clear = st.columns([3, 1])
    with col_mode:
        chat_mode = st.selectbox(
            "Chat mode",
            options=["fast", "deep"],
            format_func=lambda x: "Fast" if x == "fast" else "Deep ask",
            index=0 if st.session_state.get("chat_mode", "fast") == "fast" else 1,
            key="chat_mode_select",
            label_visibility="collapsed",
        )
        st.session_state["chat_mode"] = chat_mode
    with col_clear:
        if st.button("🗑️ Xóa lịch sử chat", key="clear_chat_history", help="Xóa toàn bộ lịch sử và bắt đầu hội thoại mới"):
            result = api_request("DELETE", "/chat/history", timeout=10)
            st.session_state["chat_history"] = []
            if result:
                st.toast("Đã xóa lịch sử chat.", icon="✅")
            st.rerun()

    # Chat input
    query = st.chat_input("Ask about your codebase...")

    if query:
        process_chat_query(query)


def process_chat_query(query: str) -> None:
    """Process user query and get AI response (fast or deep based on chat_mode)."""
    # Build @mentions from selected projects
    selected_projects = st.session_state.get("selected_projects", [])
    mention_prefix = " ".join([f"@{project}" for project in selected_projects])
    final_query = f"{mention_prefix} {query}".strip() if mention_prefix else query
    
    is_deep = st.session_state.get("chat_mode") == "deep"
    st.session_state.setdefault("chat_history", []).append(
        {"role": "user", "content": query, "original_query": query}
    )

    payload: dict[str, Any] = {"query": final_query, "top_k": 10}
    endpoint = "/chat/deep-search" if is_deep else "/chat"
    spinner_label = "Deep search (thinking…)" if is_deep else "Analyzing…"

    with st.spinner(spinner_label):
        result = api_request("POST", endpoint, json_data=payload, timeout=180 if is_deep else 120)

    if result:
        answer = result.get("answer", "No response generated.")
        sources = result.get("sources", [])
        reasoning_trace = result.get("reasoning_trace", []) or []
        graph_context = result.get("graph_context")
        visualization_queries = result.get("visualization_queries") or []

        st.session_state["chat_history"].append(
            {
                "role": "assistant",
                "content": answer,
                "sources": sources,
                "reasoning_trace": reasoning_trace,
                "graph_context": graph_context,
                "is_deep": is_deep,
                "original_query": query,
                "visualization_queries": visualization_queries,
            }
        )
    else:
        st.session_state["chat_history"].append(
            {
                "role": "assistant",
                "content": "Failed to get response. Check backend connection.",
                "sources": [],
                "reasoning_trace": [],
                "graph_context": None,
                "is_deep": is_deep,
                "original_query": query,
                "visualization_queries": [],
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
        # Try to hydrate from backend persistent history (for demo replay)
        try:
            history_response = api_request("GET", "/chat/history")
        except Exception:
            history_response = None

        if history_response and isinstance(history_response, dict):
            st.session_state["chat_history"] = history_response.get("messages", [])
        else:
            st.session_state["chat_history"] = []
    if "active_project" not in st.session_state:
        st.session_state["active_project"] = ""
    if "chat_mode" not in st.session_state:
        st.session_state["chat_mode"] = "fast"  # "fast" | "deep"

    # Render components
    render_sidebar()
    render_chat_interface()


if __name__ == "__main__":
    main()
