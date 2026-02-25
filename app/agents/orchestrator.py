"""
Multi-Agent Review Orchestrator.

Orchestrates a LangGraph workflow with specialized agents:
1. Analyst Agent - Extracts target features from Jira/MR description
2. Diff Analyzer - Parses git diff and extracts structured changes
3. Requirement Validator - Verifies MR implements Jira/task (first-class; wrong task -> FAIL)
4. Graph Explorer Agent - Queries Neo4j for impact paths; ghost bridges only in MR files unless full_health_check
5. Graph Validator Agent - Validates code using graph (OHText refs, arch guardrails, callers, duplication)
6. Code Quality Agent - Syntax rules (OHText, hardcoded text) regex-only; LLM only logic/security/performance
7. Audit Agent - Compares MR diff against graph structure with detailed analysis
8. Reporter Agent - Final report in Vietnamese, Pyramid: Kết luận → Critical → Details

The Reasoning Trace feature provides transparency by explaining how
the AI reached its conclusions (addresses review feedback).
"""

import logging
import os
from typing import Any, Optional, TypedDict

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END

from app.core.config import get_settings
from app.core.neo4j_driver import Neo4jDriver
from app.services.diff_analyzer import DiffAnalyzer
from app.services.embedding_service import EmbeddingService
from app.services.query_processor import QueryProcessor
from app.services.vector_store import VectorService
from app.agents.code_quality_agent import CodeQualityAgent, CodeQualityFinding
from app.agents.graph_validator import GraphValidator
from app.utils.cypher_queries import (
    get_cross_platform_trace,
    detect_ghost_bridges,
    detect_ghost_bridges_in_files,
    get_impact_analysis,
    has_native_nodes,
)

logger = logging.getLogger(__name__)

# RAG context limits (Phase 4)
RAG_MAX_CHUNKS = 30
RAG_MAX_CHARS = 40_000


# ================================
# State Definition
# ================================


class ReviewState(TypedDict):
    """
    State object passed between agents in the workflow.

    Attributes:
        jira_description: The Jira ticket description or MR title.
        mr_diff: The git diff of the merge request.
        diff_analysis: Parsed diff analysis with file changes.
        project_type: Project type ('flutter', 'native', 'general').
        extracted_features: Features/methods extracted by Analyst.
        impact_paths: Cross-platform paths found by Graph Explorer.
        ghost_bridges: Detected ghost bridges (unhandled calls).
        code_quality_findings: Code quality review findings.
        audit_findings: Audit results from comparing diff vs graph.
        reasoning_trace: Transparency log of AI decisions.
        missing_entities: Entities mentioned but with no graph data.
        graph_validation_findings: Graph-based validation findings.
        graph_context: Context information from graph (callers, etc.).
        filtered_rules: Rules to disable based on graph metadata.
        final_report: Generated Markdown report.
        rag_context: Codebase context chunks from Qdrant RAG.
        rag_sources: Source metadata for RAG chunks.
        flow_type: Detected flow type (bridge, be_first_notify, etc.).
        flow_feature: Detected feature name for flow queries.
    """

    jira_description: str
    mr_diff: str
    diff_analysis: Optional[Any]  # DiffAnalysis object
    project_type: str
    extracted_features: list[str]
    impact_paths: list[dict[str, Any]]
    ghost_bridges: list[dict[str, Any]]
    code_quality_findings: list[dict[str, Any]]
    missing_entities: list[str]
    graph_validation_findings: list[dict[str, Any]]
    graph_context: dict[str, Any]
    filtered_rules: list[str]
    audit_findings: str
    reasoning_trace: list[str]
    final_report: str
    full_health_check: bool
    requirement_pass: Optional[bool]
    requirement_verdict: str
    rag_context: list[str]
    rag_sources: list[dict[str, Any]]
    flow_type: Optional[str]
    flow_feature: Optional[str]


# ================================
# Review Orchestrator
# ================================


class ReviewOrchestrator:
    """
    Multi-agent workflow for cross-platform MR review.

    This orchestrator manages a LangGraph state machine that coordinates
    4 specialized agents to perform comprehensive code review with
    graph-based impact analysis.
    """

    def __init__(
        self,
        neo4j_driver: Neo4jDriver,
        project_type: str = "flutter",
        vector_service: Optional[VectorService] = None,
        embedding_service: Optional[EmbeddingService] = None,
    ):
        """
        Initialize the orchestrator with Neo4j driver, LLM, and RAG services.

        Args:
            neo4j_driver: Neo4j driver for graph queries.
            project_type: Project type ('flutter', 'native', 'general').
            vector_service: Qdrant vector store for RAG retrieval.
            embedding_service: Embedding service for query vectorization.
        """
        self.driver = neo4j_driver
        self.project_type = project_type
        settings = get_settings()

        # Initialize LLM (use OpenRouter with Grok for code analysis)
        self.llm = ChatOpenAI(
            model=settings.llm_model,
            api_key=settings.openrouter_api_key,
            base_url="https://openrouter.ai/api/v1",
            temperature=0.3,  # Low temperature for deterministic analysis
        )

        # Initialize services
        self.diff_analyzer = DiffAnalyzer()
        self.code_quality_agent = CodeQualityAgent()
        self.graph_validator = GraphValidator(neo4j_driver)

        # RAG services (Phase 1)
        self.vector_service = vector_service
        self.embedding_service = embedding_service
        self.query_processor = QueryProcessor()

        # Build the LangGraph workflow
        self.graph = self._build_graph()

        rag_status = "enabled" if (vector_service and embedding_service) else "disabled"
        logger.info("✅ Review orchestrator initialized (RAG: %s)", rag_status)

    def _build_graph(self) -> StateGraph:
        """
        Build the LangGraph state machine.

        Flow:
            Analyst → Diff Analyzer → Graph Explorer → Graph Validator → Code Quality → Audit → Reporter → END

        Returns:
            Compiled state graph.
        """
        workflow = StateGraph(ReviewState)

        # Add agent nodes
        workflow.add_node("analyst", self._analyst_agent)
        workflow.add_node("diff_analyzer", self._diff_analyzer_agent)
        workflow.add_node("rag_retriever", self._rag_retriever_agent)
        workflow.add_node("requirement_validator", self._requirement_validator_agent)
        workflow.add_node("graph_explorer", self._graph_explorer_agent)
        workflow.add_node("graph_validator", self._graph_validator_agent)
        workflow.add_node("code_quality", self._code_quality_agent)
        workflow.add_node("audit", self._audit_agent)
        workflow.add_node("reporter", self._reporter_agent)

        # Flow: Analyst → Diff → RAG Retriever → Requirement → Graph → Quality → Audit → Report
        workflow.set_entry_point("analyst")
        workflow.add_edge("analyst", "diff_analyzer")
        workflow.add_edge("diff_analyzer", "rag_retriever")
        workflow.add_edge("rag_retriever", "requirement_validator")
        workflow.add_edge("requirement_validator", "graph_explorer")
        workflow.add_edge("graph_explorer", "graph_validator")
        workflow.add_edge("graph_validator", "code_quality")
        workflow.add_edge("code_quality", "audit")
        workflow.add_edge("audit", "reporter")
        workflow.add_edge("reporter", END)

        return workflow.compile()

    async def run(self, inputs: dict[str, str]) -> ReviewState:
        """
        Execute the multi-agent review workflow.

        Args:
            inputs: Dictionary with 'jira_description' and 'mr_diff'.

        Returns:
            Final state with review report.
        """
        logger.info("Starting multi-agent review workflow")

        # Initialize state
        initial_state: ReviewState = {
            "jira_description": inputs.get("jira_description", ""),
            "mr_diff": inputs.get("mr_diff", ""),
            "diff_analysis": None,
            "project_type": inputs.get("project_type", self.project_type),
            "extracted_features": [],
            "impact_paths": [],
            "ghost_bridges": [],
            "code_quality_findings": [],
            "missing_entities": [],
            "graph_validation_findings": [],
            "graph_context": {},
            "filtered_rules": [],
            "audit_findings": "",
            "reasoning_trace": [],
            "final_report": "",
            "full_health_check": inputs.get("full_health_check", False),
            "requirement_pass": None,
            "requirement_verdict": "",
            "rag_context": [],
            "rag_sources": [],
            "flow_type": None,
            "flow_feature": None,
        }

        # Execute workflow
        final_state = await self.graph.ainvoke(initial_state)

        logger.info("✅ Review workflow completed")
        return final_state

    # ================================
    # Agent Implementations
    # ================================

    async def _analyst_agent(self, state: ReviewState) -> ReviewState:
        """
        Analyst Agent: Extract target methods/features from Jira description.

        This agent uses LLM to understand natural language descriptions
        and extract specific code entities (methods, classes, features).
        """
        logger.info("🔍 Analyst Agent: Extracting features from Jira description")

        jira_desc = state["jira_description"]

        prompt = f"""You are a code analyst. Extract the key methods, classes, or features 
mentioned in this Jira description.

Jira Description:
{jira_desc}

Return ONLY a JSON list of method names or feature identifiers, like:
["connectToWifi", "disconnectWifi", "getCurrentSSID"]

If no specific methods are mentioned, extract high-level feature names.
"""

        try:
            messages = [SystemMessage(content=prompt)]
            response = await self.llm.ainvoke(messages)

            # Parse response (expect JSON list)
            import json
            import re

            content = response.content.strip()
            # Remove markdown code blocks if present
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content, flags=re.MULTILINE).strip()
            
            extracted = json.loads(content)

            # Add reasoning trace
            state["reasoning_trace"].append(
                f"[Analyst] Extracted {len(extracted)} features from Jira: {', '.join(extracted)}"
            )

            state["extracted_features"] = extracted
            logger.info(f"Extracted features: {extracted}")

        except Exception as e:
            logger.error(f"Analyst agent failed: {e}")
            state["extracted_features"] = []
            state["reasoning_trace"].append(
                f"[Analyst] Failed to extract features: {e}"
            )

        return state

    # ================================
    # RAG Retriever Agent (Phase 1 + 2 + 4)
    # ================================

    async def _rag_retriever_agent(self, state: ReviewState) -> ReviewState:
        """
        RAG Retriever: Fetch codebase context from Qdrant for review agents.

        Phase 1: Build query from jira + features + changed_files → hybrid search.
        Phase 2: Detect flow_type/flow_feature → flow-aware queries.
        Phase 4: Cap at RAG_MAX_CHUNKS / RAG_MAX_CHARS.
        """
        if not self.vector_service or not self.embedding_service:
            state["reasoning_trace"].append(
                "[RAG Retriever] Skipped: VectorService or EmbeddingService not available"
            )
            return state

        logger.info("🧠 RAG Retriever: Fetching codebase context from Qdrant")

        jira_desc = state.get("jira_description", "")
        features = state.get("extracted_features", [])
        diff_analysis = state.get("diff_analysis")

        # Collect changed file basenames for targeted retrieval
        changed_files: list[str] = []
        changed_basenames: list[str] = []
        if diff_analysis and hasattr(diff_analysis, "changed_files"):
            for fc in diff_analysis.changed_files:
                changed_files.append(fc.file_path)
                basename = fc.file_path.rsplit("/", 1)[-1] if "/" in fc.file_path else fc.file_path
                changed_basenames.append(basename)

        # --- Phase 2: Detect flow type and feature ---
        combined_text = f"{jira_desc} {' '.join(features)} {' '.join(changed_basenames)}"
        flow_type = self.query_processor.detect_flow_type(combined_text)
        flow_feature = self.query_processor.detect_flow_feature(combined_text)
        state["flow_type"] = flow_type
        state["flow_feature"] = flow_feature

        if flow_type:
            state["reasoning_trace"].append(
                f"[RAG Retriever] Detected flow_type={flow_type}, flow_feature={flow_feature}"
            )

        all_results: list[dict] = []
        seen_ids: set = set()

        try:
            # --- Strategy 1: Main query (jira + features + files) ---
            query_parts = []
            if jira_desc:
                # Truncate jira to avoid overly long queries
                query_parts.append(jira_desc[:500])
            if features:
                query_parts.append(" ".join(features[:10]))
            if changed_basenames:
                query_parts.append(" ".join(changed_basenames[:10]))

            main_query = " ".join(query_parts).strip()
            if main_query:
                embeddings = await self.embedding_service.embed_query(main_query)
                results = await self.vector_service.hybrid_search(
                    query=main_query,
                    dense_vector=embeddings["dense"],
                    sparse_vector=embeddings["sparse"],
                    limit=20,
                )
                for r in results:
                    rid = r.get("id")
                    if rid not in seen_ids:
                        seen_ids.add(rid)
                        all_results.append(r)

                state["reasoning_trace"].append(
                    f"[RAG Retriever] Main query returned {len(results)} chunks"
                )

            # --- Strategy 2: Flow-aware queries (Phase 2) ---
            if flow_feature:
                flow_queries = self.query_processor.get_flow_layer_queries(
                    flow_feature, flow_type
                )
                for fq in flow_queries[:8]:  # Limit to 8 layer queries
                    try:
                        fq_embeddings = await self.embedding_service.embed_query(fq)
                        fq_results = await self.vector_service.hybrid_search(
                            query=fq,
                            dense_vector=fq_embeddings["dense"],
                            sparse_vector=fq_embeddings["sparse"],
                            limit=5,
                        )
                        for r in fq_results:
                            rid = r.get("id")
                            if rid not in seen_ids:
                                seen_ids.add(rid)
                                all_results.append(r)
                    except Exception as fq_err:
                        logger.debug("Flow query '%s' failed: %s", fq, fq_err)

                state["reasoning_trace"].append(
                    f"[RAG Retriever] Flow queries for '{flow_feature}' added {len(all_results) - len(results) if main_query else len(all_results)} chunks"
                )

            # --- Strategy 3: Scroll by file path for diff files (Phase 2) ---
            for basename in changed_basenames[:5]:  # Top 5 changed files
                try:
                    file_chunks = await self.vector_service.scroll_by_file_path(
                        file_path_pattern=basename.replace(".dart", "").replace(".kt", "").replace(".java", ""),
                        limit=5,
                    )
                    for r in file_chunks:
                        rid = r.get("id")
                        if rid not in seen_ids:
                            seen_ids.add(rid)
                            all_results.append(r)
                except Exception as scroll_err:
                    logger.debug("Scroll for '%s' failed: %s", basename, scroll_err)

            # --- Phase 4: Sort by score and apply caps ---
            all_results.sort(
                key=lambda x: x.get("boosted_score", x.get("score", 0)),
                reverse=True,
            )

            # Prioritize chunks from files in diff
            diff_results = []
            other_results = []
            for r in all_results:
                fp = r.get("payload", {}).get("file_path", "")
                fp_basename = fp.rsplit("/", 1)[-1] if "/" in fp else fp
                if any(cb in fp_basename or fp_basename in cb for cb in changed_basenames):
                    diff_results.append(r)
                else:
                    other_results.append(r)

            # Merge: diff files first, then others
            prioritized = diff_results + other_results

            # Apply caps
            rag_context: list[str] = []
            rag_sources: list[dict] = []
            total_chars = 0

            for r in prioritized[:RAG_MAX_CHUNKS]:
                payload = r.get("payload", {})
                content = payload.get("content", "")
                file_path = payload.get("file_path", "unknown")
                score = r.get("boosted_score", r.get("score", 0))

                # Check char limit
                if total_chars + len(content) > RAG_MAX_CHARS:
                    # Truncate last chunk to fit
                    remaining = RAG_MAX_CHARS - total_chars
                    if remaining > 200:  # Only add if meaningful
                        content = content[:remaining] + "\n... (truncated)"
                    else:
                        break

                chunk_text = f"### File: `{file_path}` (score: {score:.2f})\n```\n{content}\n```"
                rag_context.append(chunk_text)
                rag_sources.append({
                    "file_path": file_path,
                    "score": score,
                    "chunk_preview": content[:100],
                    "gap_fill": r.get("gap_fill", False),
                })
                total_chars += len(content)

            state["rag_context"] = rag_context
            state["rag_sources"] = rag_sources

            state["reasoning_trace"].append(
                f"[RAG Retriever] Final: {len(rag_context)} chunks, "
                f"{total_chars} chars (from {len(changed_basenames)} diff files, "
                f"flow_type={flow_type}, flow_feature={flow_feature})"
            )
            logger.info(
                "RAG Retriever: %d chunks, %d chars for review",
                len(rag_context), total_chars,
            )

        except Exception as e:
            logger.error("RAG Retriever failed: %s", e)
            state["rag_context"] = []
            state["rag_sources"] = []
            state["reasoning_trace"].append(f"[RAG Retriever] Failed: {e}")

        return state

    def _build_rag_context_block(self, state: ReviewState) -> str:
        """Build a formatted RAG context block for injection into prompts."""
        rag_context = state.get("rag_context", [])
        if not rag_context:
            return ""

        flow_info = ""
        flow_type = state.get("flow_type")
        if flow_type:
            flow_info = f"\n**Detected Flow Type:** `{flow_type}`"
            flow_feature = state.get("flow_feature")
            if flow_feature:
                flow_info += f" (feature: `{flow_feature}`)"

        context_block = f"""\n## Codebase Context (RAG - {len(rag_context)} chunks){flow_info}

Dưới đây là các đoạn code liên quan từ codebase, được truy xuất tự động.
Sử dụng context này để so sánh implementation trong diff với convention/luồng hiện có.

{chr(10).join(rag_context)}
"""
        return context_block

    async def _diff_analyzer_agent(self, state: ReviewState) -> ReviewState:
        """
        Diff Analyzer Agent: Parse git diff and extract structured changes.

        This agent parses the MR diff to extract:
        - Changed files with paths
        - Added/removed/modified lines with line numbers
        - Code blocks per file
        """
        logger.info("📊 Diff Analyzer: Parsing git diff")

        mr_diff = state["mr_diff"]

        try:
            diff_analysis = self.diff_analyzer.parse_diff(mr_diff)
            state["diff_analysis"] = diff_analysis

            # Add reasoning trace
            state["reasoning_trace"].append(
                f"[Diff Analyzer] Parsed {len(diff_analysis.changed_files)} changed files: "
                f"+{diff_analysis.total_additions} -{diff_analysis.total_deletions} lines"
            )

            # Log file changes summary
            for file_change in diff_analysis.changed_files:
                state["reasoning_trace"].append(
                    f"[Diff Analyzer] {file_change.file_path}: "
                    f"{file_change.change_type} ({len(file_change.added_lines)} added, "
                    f"{len(file_change.removed_lines)} removed)"
                )

        except Exception as e:
            logger.error(f"Diff analyzer failed: {e}")
            state["diff_analysis"] = None
            state["reasoning_trace"].append(f"[Diff Analyzer] Failed to parse diff: {e}")

        return state

    async def _code_quality_agent(self, state: ReviewState) -> ReviewState:
        """
        Code Quality Agent: Review code quality, best practices, security, performance.

        This agent analyzes code changes against configured rules and provides
        specific recommendations with line numbers.
        """
        logger.info("🔍 Code Quality Agent: Reviewing code quality")

        diff_analysis = state.get("diff_analysis")
        project_type = state.get("project_type", "flutter")

        if not diff_analysis:
            logger.warning("No diff analysis available, skipping code quality check")
            state["code_quality_findings"] = []
            state["reasoning_trace"].append(
                "[Code Quality] Skipped: No diff analysis available"
            )
            return state

        try:
            # Pass graph context, filtered rules, and graph validation findings (for Graph-over-Regex suppression)
            filtered_rules = state.get("filtered_rules", [])
            graph_context = state.get("graph_context", {})
            graph_validation_findings = state.get("graph_validation_findings", [])

            findings = await self.code_quality_agent.analyze_code_quality(
                diff_analysis,
                project_type,
                filtered_rules,
                graph_context,
                graph_validation_findings,
            )

            # Convert findings to dictionaries for state
            state["code_quality_findings"] = [f.to_dict() for f in findings]

            # Add reasoning trace
            errors = [f for f in findings if f.severity == "error"]
            warnings = [f for f in findings if f.severity == "warning"]
            infos = [f for f in findings if f.severity == "info"]

            state["reasoning_trace"].append(
                f"[Code Quality] Found {len(findings)} issues: "
                f"{len(errors)} errors, {len(warnings)} warnings, {len(infos)} info"
            )

            if errors:
                state["reasoning_trace"].append(
                    f"[Code Quality] ❌ {len(errors)} critical errors found"
                )

        except Exception as e:
            logger.error(f"Code quality agent failed: {e}")
            state["code_quality_findings"] = []
            state["reasoning_trace"].append(
                f"[Code Quality] Analysis failed: {e}"
            )

        return state

    async def _requirement_validator_agent(self, state: ReviewState) -> ReviewState:
        """
        Requirement Validator: Verify MR implements the Jira/task requirement.

        First-class step: "Có đúng task không?". If code does not match the task
        (e.g. task says "Fix WiFi" but code changes "Format SD card"), report FAIL
        immediately regardless of code quality.

        Phase 1+3: Injects RAG context for evidence-based analysis.
        """
        logger.info("📋 Requirement Validator: Checking Jira vs code")

        jira_desc = state.get("jira_description", "")
        diff_analysis = state.get("diff_analysis")

        if not jira_desc.strip():
            state["requirement_pass"] = True
            state["requirement_verdict"] = "Không có mô tả Jira để đối chiếu; bỏ qua kiểm tra yêu cầu."
            state["reasoning_trace"].append(
                "[Requirement Validator] No Jira description; skipped validation"
            )
            return state

        # Build short summary of what changed (files + added/removed code snippets)
        diff_summary = "Không có diff."
        if diff_analysis and hasattr(diff_analysis, "changed_files"):
            parts = []
            for fc in diff_analysis.changed_files:
                # Include both added and removed lines to show "Before vs After"
                added = "\n".join(f"+ {c[:100]}" for _, c in fc.added_lines[:10])
                removed = "\n".join(f"- {c[:100]}" for _, c in fc.removed_lines[:10])
                parts.append(f"File: {fc.file_path}\n{removed}\n{added}\n...")
            diff_summary = "\n\n".join(parts) if parts else "Không có thay đổi cụ thể."

        # Phase 1+3: Build RAG context block
        rag_block = self._build_rag_context_block(state)

        prompt = f"""Bạn là Tech Lead review MR. Nhiệm vụ: Phân tích sâu giải pháp code (Implementation) so với yêu cầu Jira.

**Context:**
- Jira Task: {jira_desc[:2000]}
- Code Changes (Diff):
{diff_summary}
{rag_block}

**Yêu cầu phân tích (Deep Dive Solution):**
Hãy chỉ ra chính xác Dev đã sửa gì để đạt được Kết Quả Mong Muốn (KQMM).
Phân tích theo luồng: **Vấn đề cũ -> Giải pháp code mới -> Kết quả đạt được**.

**QUAN TRỌNG - Evidence-Based (Phase 3):**
- Chỉ đánh giá dựa trên code trong Diff và Codebase context (RAG). Nếu thiếu thông tin thì nói rõ thiếu, KHÔNG BỊA.
- So sánh implementation trong diff với convention/luồng hiện có trong Codebase context nếu có.
- Nếu thấy luồng BE-first (API rồi notify Native) hoặc Bridge (Flutter → MethodChannel → Native) thì nêu rõ.
- Với mỗi nhận xét, trích dẫn file:dòng hoặc method nếu có trong Diff hoặc Codebase context.

Trả về format Markdown sau (Bắt buộc):
PASS hoặc FAIL

#### 🎯 Phân tích Mục tiêu & Giải pháp

1. **Mục tiêu (KQMM)**: User/Business muốn gì? (Ví dụ: Hiển thị toast khi format xong).

2. **Phân tích kỹ thuật (Before vs After)**:
   - **Vấn đề / Code cũ (Removed)**: Tại sao trước đây lỗi/thiếu? (Ví dụ: `onSuccess` rỗng, không có logic UI).
   - **Giải pháp / Code mới (Added)**: 
     - **File**: `[Tên file chính]`
     - **Thay đổi**: Cụ thể đã thêm hàm nào, logic nào? (Ví dụ: Thêm `OneToast.show` vào dòng 132).
     - **Tại sao đúng?**: Code này giải quyết vấn đề trên như thế nào?
   - **So sánh với codebase (RAG)**: Implementation có khớp với convention/pattern hiện tại không?

3. **Đánh giá Implementation**:
   - Giải pháp có đúng hướng không? (Hay chỉ là workaround?)
   - Có bao quát hết các case (Success/Fail) chưa?

**QUAN TRỌNG:**
- Nếu implementation dùng "Workaround" hoặc "Hack" để đạt outcome (ví dụ: catch lỗi rồi mới báo success), hãy FLAG lại.
- Đừng chỉ tick "PASS" nếu outcome đúng nhưng cách làm sai hoặc rủi ro.
- Nếu code quá phức tạp hoặc vi phạm Clean Code nghiêm trọng để đạt requirement -> Ghi chú rõ ở phần Đánh giá.
- KHÔNG bịa tên file/method nếu không có trong Diff hoặc Codebase context.
"""

        try:
            messages = [SystemMessage(content=prompt)]
            response = await self.llm.ainvoke(messages)
            content = (response.content or "").strip()
            lines = [l.strip() for l in content.split("\n") if l.strip()]
            first = (lines[0] or "").upper()
            verdict = "\n".join(lines[1:]) if len(lines) > 1 else content

            if "FAIL" in first:
                state["requirement_pass"] = False
                state["requirement_verdict"] = verdict or "MR không khớp với yêu cầu task."
                state["reasoning_trace"].append(
                    "[Requirement Validator] ❌ FAIL: MR không đúng với yêu cầu nghiệp vụ"
                )
            else:
                state["requirement_pass"] = True
                state["requirement_verdict"] = verdict or "MR phù hợp với yêu cầu task."
                state["reasoning_trace"].append(
                    "[Requirement Validator] ✅ PASS: MR đúng với yêu cầu"
                )
        except Exception as e:
            logger.error(f"Requirement validator failed: {e}")
            state["requirement_pass"] = None
            state["requirement_verdict"] = f"Không thể kiểm tra: {e}"
            state["reasoning_trace"].append(
                f"[Requirement Validator] Lỗi: {e}"
            )

        return state

    async def _graph_explorer_agent(self, state: ReviewState) -> ReviewState:
        """
        Graph Explorer Agent: Query Neo4j for impact paths.

        This agent queries the graph database to find cross-platform
        dependencies and potential impacts of the code changes.
        """
        logger.info("🔍 Graph Explorer: Querying Neo4j for impact paths")

        features = state["extracted_features"]
        impact_paths = []
        missing_entities = []  # Track entities with no graph data

        # Query cross-platform traces for each feature
        for feature in features:
            try:
                trace = await get_cross_platform_trace(self.driver, feature)
                if trace.get("found"):
                    impact_paths.append(trace)

                    # Add reasoning trace
                    state["reasoning_trace"].append(
                        f"[Graph Explorer] Found cross-platform link for '{feature}': "
                        f"{trace['files']['flutter']} → BridgeKey '{trace['bridge_method']}' → "
                        f"{trace['files']['native']}"
                    )
                else:
                    # Track missing entity for context gap warning
                    missing_entities.append(feature)
                    state["reasoning_trace"].append(
                        f"[Graph Explorer] ⚠️ No cross-platform trace found for '{feature}' - CONTEXT GAP"
                    )

            except Exception as e:
                logger.error(f"Failed to trace {feature}: {e}")
                state["reasoning_trace"].append(
                    f"[Graph Explorer] Query failed for '{feature}': {e}"
                )

        state["impact_paths"] = impact_paths
        state["missing_entities"] = missing_entities

        # Ghost bridges: only when graph has Native (Android/iOS) code; otherwise skip to avoid false positives
        try:
            if not await has_native_nodes(self.driver):
                state["ghost_bridges"] = []
                state["reasoning_trace"].append(
                    "[Graph Explorer] Ghost bridge check skipped: no Android/iOS code in graph (feature disabled)."
                )
            elif state.get("full_health_check"):
                ghost_bridges = await detect_ghost_bridges(self.driver)
                state["ghost_bridges"] = ghost_bridges
                if ghost_bridges:
                    state["reasoning_trace"].append(
                        f"[Graph Explorer] 🚨 Full Health Check: {len(ghost_bridges)} ghost bridges in codebase"
                    )
            else:
                changed_paths = []
                diff_analysis = state.get("diff_analysis")
                if diff_analysis and hasattr(diff_analysis, "changed_files"):
                    changed_paths = [fc.file_path for fc in diff_analysis.changed_files]
                ghost_bridges = await detect_ghost_bridges_in_files(
                    self.driver, changed_paths
                )
                state["ghost_bridges"] = ghost_bridges
                if ghost_bridges:
                    state["reasoning_trace"].append(
                        f"[Graph Explorer] 🚨 {len(ghost_bridges)} ghost bridge(s) in MR files (unhandled bridge calls)"
                    )
        except Exception as e:
            logger.error("Ghost bridge detection failed: %s", e)
            state["ghost_bridges"] = []

        logger.info(f"Found {len(impact_paths)} impact paths")
        return state

    async def _graph_validator_agent(self, state: ReviewState) -> ReviewState:
        """
        Graph Validator Agent: Validate code changes using Neo4j graph.

        This agent performs graph-backed validation:
        - Validates OHText.abc references against graph
        - Checks architectural guardrails (SERVICE can't depend on UI_WIDGET)
        - Finds function callers for regression impact analysis
        - Detects duplicate code using AST hash comparison

        This replaces regex-based guessing with fact-based validation.
        """
        logger.info("🔍 Graph Validator: Validating code changes against graph")

        diff_analysis = state.get("diff_analysis")
        project_type = state.get("project_type", "flutter")

        if not diff_analysis:
            logger.warning("No diff analysis available, skipping graph validation")
            state["graph_validation_findings"] = []
            state["graph_context"] = {}
            state["filtered_rules"] = []
            state["reasoning_trace"].append(
                "[Graph Validator] Skipped: No diff analysis available"
            )
            return state

        try:
            validation_result = await self.graph_validator.validate_diff(
                diff_analysis, project_type
            )

            # Store validation findings
            state["graph_validation_findings"] = [
                f.to_dict() for f in validation_result.findings
            ]

            # Store graph context (callers, etc.)
            state["graph_context"] = validation_result.context_info

            # Store filtered rules (to disable in CodeQualityAgent)
            state["filtered_rules"] = validation_result.filtered_rules

            # Add reasoning trace
            errors = [
                f
                for f in validation_result.findings
                if f.severity == "error"
            ]
            warnings = [
                f
                for f in validation_result.findings
                if f.severity == "warning"
            ]

            state["reasoning_trace"].append(
                f"[Graph Validator] Found {len(validation_result.findings)} graph-based issues: "
                f"{len(errors)} errors, {len(warnings)} warnings"
            )

            if validation_result.filtered_rules:
                state["reasoning_trace"].append(
                    f"[Graph Validator] Filtered {len(validation_result.filtered_rules)} rules "
                    f"based on file metadata: {', '.join(validation_result.filtered_rules)}"
                )

            if validation_result.context_info.get("function_callers"):
                num_functions = len(
                    validation_result.context_info["function_callers"]
                )
                state["reasoning_trace"].append(
                    f"[Graph Validator] Found caller context for {num_functions} modified functions"
                )

            if errors:
                state["reasoning_trace"].append(
                    f"[Graph Validator] ❌ {len(errors)} critical graph validation errors found"
                )

        except Exception as e:
            logger.error(f"Graph validator failed: {e}")
            state["graph_validation_findings"] = []
            state["graph_context"] = {}
            state["filtered_rules"] = []
            state["reasoning_trace"].append(
                f"[Graph Validator] Validation failed: {e}"
            )

        return state

    async def _audit_agent(self, state: ReviewState) -> ReviewState:
        """
        Audit Agent: Flutter-focused review with inverted pyramid.
        Priority: 1) Flutter logic 2) API integration 3) Bridge/SDK (only if file imports services.dart).
        Context-aware: if graph has no Native (module context), do not flag missing handlers.

        Phase 1+3: Injects RAG context. Evidence-based: cite file:line or method.
        """
        logger.info("🔍 Audit Agent: Flutter logic → API → Bridge (context-aware + RAG)")

        mr_diff = state["mr_diff"]
        impact_paths = state["impact_paths"]
        diff_analysis = state.get("diff_analysis")
        project_type = state.get("project_type", "flutter")
        graph_context = state.get("graph_context", {})

        graph_has_native = await has_native_nodes(self.driver)
        is_module_context = not graph_has_native

        impact_summary = "\n".join(
            [
                f"- **{path.get('method_name', 'unknown')}** (Channel: {path.get('channel', 'unknown')})\n"
                f"  - Flutter: `{path.get('files', {}).get('flutter', 'unknown')}`\n"
                f"  - Native: `{path.get('files', {}).get('native', 'unknown')}`"
                for path in impact_paths
            ]
        )

        file_analysis_context = ""
        if diff_analysis:
            file_analysis_context = "\n\n## Changed Files\n\n"
            for file_change in diff_analysis.changed_files:
                file_analysis_context += f"### {file_change.file_path} ({file_change.change_type})\n\n"
                if file_change.added_lines:
                    file_analysis_context += "**Added:**\n"
                    for line_num, content in file_change.added_lines[:20]:
                        file_analysis_context += f"- L{line_num}: `{content[:100]}`\n"
                if file_change.removed_lines:
                    file_analysis_context += "\n**Removed:**\n"
                    for line_num, content in file_change.removed_lines[:20]:
                        file_analysis_context += f"- L{line_num}: `{content[:100]}`\n"
                file_analysis_context += "\n"

        caller_context = ""
        function_callers = graph_context.get("function_callers", {})
        if function_callers:
            caller_context = "\n**Modified functions & callers (regression):**\n"
            for func_name, callers in function_callers.items():
                caller_context += f"- `{func_name}` called by: "
                caller_context += ", ".join(
                    f"`{c.get('name')}` ({c.get('file')})" for c in callers[:5]
                ) + "\n"

        context_note = (
            "**Context: Flutter Module (không có code Native trong graph).** "
            "Coi bridge calls là dependency bên ngoài; chỉ cảnh báo nhẹ nếu gọi sai tham số. "
            "KHÔNG báo thiếu handler."
            if is_module_context
            else "**Context: Full App (có code Native).** Có thể kiểm tra bridge ↔ handler."
        )

        # Phase 1+3: Inject RAG context
        rag_block = self._build_rag_context_block(state)

        prompt = f"""Bạn là auditor code review. Phân tích MR diff theo thứ tự ưu tiên dưới đây.
Trả lời bằng tiếng Việt, ngắn gọn. Cấu trúc báo cáo theo kim tự tháp ngược:

## Context

**Project Type:** {project_type}
{context_note}

**Impact paths (nếu có):**
{impact_summary if impact_summary else "Không có."}
{caller_context}
{file_analysis_context}
{rag_block}

## MR Diff (trích đoạn)

```
{mr_diff[:8000]}
```

## Quy tắc Evidence-Based (QUAN TRỌNG - Phase 3)

- Với mỗi nhận xét, PHẢI trích dẫn file:dòng hoặc method nếu có trong Diff hoặc Codebase context (RAG). KHÔNG bịa tên file/method.
- Nếu Codebase context cho thấy luồng (Bridge / BE-first / API-only), hãy nhắc ngắn khi liên quan.
- Nếu thiếu thông tin để đánh giá một điểm, nói rõ "⚠️ Thiếu context" thay vì đoán.
- So sánh implementation trong diff với convention/luồng trong Codebase context nếu có.

## Thứ tự ưu tiên audit

**Ưu tiên 1 – Logic thuần Flutter:** State management, null safety, lỗi business logic (if/else, loop, state). Tập trung vào code chạy có bug không.

**Ưu tiên 2 – API integration:** Xử lý lỗi API, loading state, timeout, retry. Chỉ nêu vấn đề thực sự.

**Ưu tiên 3 – SDK/Bridge (cuối cùng):** CHỉ review bridge khi file đó có `import 'package:flutter/services.dart'`. Nếu không có import này thì bỏ qua mục bridge. Khi review bridge: chỉ cảnh báo nếu tham số/kiểu gọi sai hoặc thiếu error handling; nếu đang ở context Module (không có Native trong graph) thì KHÔNG báo "thiếu handler".

## Output format (kim tự tháp ngược)

### 1. Jira / Task
- MR có đúng task không? (1–2 câu)

### 2. Logic Review
- Lỗi logic (if/else, loop, state) nếu có; không thì ghi "Không phát hiện."

### 3. Code Optimization
- Gợi ý viết ngắn gọn, clean code (ngắn).

### 4. Integration (API/SDK) – Optional
- Chỉ nhắc nếu có vấn đề thực sự với API hoặc bridge (file có import services.dart). Nếu không có vấn đề: "Không có."

Với mỗi file thay đổi, chỉ liệt kê điểm cần sửa hoặc "✅ Không vấn đề" — không viết dài dòng.
"""

        try:
            messages = [SystemMessage(content=prompt)]
            response = await self.llm.ainvoke(messages)
            state["audit_findings"] = response.content
            num_files = len(diff_analysis.changed_files) if diff_analysis else 0
            state["reasoning_trace"].append(
                f"[Audit] Flutter-first audit for {num_files} files (module_context={is_module_context})"
            )
        except Exception as e:
            logger.error("Audit agent failed: %s", e)
            state["audit_findings"] = f"Audit failed: {e}"
            state["reasoning_trace"].append(f"[Audit] Analysis failed: {e}")
        return state

    async def _reporter_agent(self, state: ReviewState) -> ReviewState:
        """
        Reporter Agent: Generate final Markdown report with actionable feedback.

        This agent consolidates all findings into a comprehensive,
        human-readable report with:
        - Code quality findings with specific line numbers
        - Detailed audit results
        - Actionable recommendations
        - Reasoning trace for transparency
        """
        logger.info("📝 Reporter Agent: Generating final report with actionable feedback")

        try:
            await self._reporter_agent_build(state)
        except Exception as e:
            logger.exception("Reporter agent failed: %s", e)
            state["final_report"] = (
                "# 🔍 Code Review Report\n\n"
                "**Report generation failed.** Please check server logs for details.\n\n"
                f"Error: {str(e)}"
            )
        return state

    async def _reporter_agent_build(self, state: ReviewState) -> None:
        """Build report with focused, professional structure."""
        # --- 1. GATHER DATA ---
        requirement_pass = state.get("requirement_pass")
        requirement_verdict = (state.get("requirement_verdict") or "").strip()
        
        code_findings = state.get("code_quality_findings", [])
        graph_findings = state.get("graph_validation_findings", [])
        ghost_bridges = state.get("ghost_bridges", [])
        impact_paths = state.get("impact_paths", [])

        errors = [f for f in code_findings if f.get("severity") == "error"]
        graph_errors = [f for f in graph_findings if f.get("severity") == "error"]
        
        has_critical = (
            requirement_pass is False
            or len(errors) > 0
            or len(graph_errors) > 0
            or len(ghost_bridges) > 0
        )

        # --- 2. BUILD SECTIONS ---

        # HEADER & CONCLUSION
        if requirement_pass is False:
            conclusion = "🔴 **KẾT LUẬN: KHÔNG ĐẠT** (Sai yêu cầu nghiệp vụ)"
        elif has_critical:
            conclusion = "⚠️ **KẾT LUẬN: CẦN SỬA** (Có lỗi nghiêm trọng)"
        else:
            conclusion = "✅ **KẾT LUẬN: ĐẠT** (Code ổn, đúng task)"

        # JIRA ALIGNMENT
        jira_section = f"## 1. Jira Alignment (KQMM và Implementation)\n{requirement_verdict}"

        # TECHNICAL INSIGHTS (Logic, Performance, Impact)
        tech_parts = []
        
        # 2a. Impact
        if impact_paths:
             tech_parts.append(f"**Impact Scope:** Thay đổi có ảnh hưởng đến {len(impact_paths)} luồng Native/Bridge.")
        
        # 2b. Critical Issues
        if ghost_bridges:
            tech_parts.append(f"**🔴 Ghost Bridges:** Cảnh báo {len(ghost_bridges)} bridge method thiếu handler.")
        if errors:
            tech_parts.append(f"**🔴 Logic/Security Errors:** Phát hiện {len(errors)} vấn đề cần fix gấp.")
        
        # 2c. Audit Summary (Agent Audit)
        audit_text = state.get("audit_findings", "").replace("## Output format (kim tự tháp ngược)", "").strip()
        # Clean up audit text key phrases if they exist
        audit_text = audit_text.replace("### 1. Jira / Task", "").replace("### 2. Logic Review", "").replace("### 3. Code Optimization", "")
        
        # Chỉ lấy phần Logic Review trở đi nếu audit_text dài
        tech_section_content = self._format_code_quality_findings(code_findings)
        if not code_findings and not ghost_bridges:
             tech_section_content = "Không phát hiện lỗi kỹ thuật đáng kể."

        tech_section = f"## 2. Technical Insights\n{tech_section_content}\n\n**Audit Notes:**\n{state.get('audit_findings', 'Không có ghi chú.')}"

        # RECOMMENDATIONS (Action Items)
        recommendations = self._build_recommendations_from_findings(state)
        action_section = f"## 3. Action Items (Khuyến nghị)\n{recommendations}"

        # --- 3. ASSEMBLE REPORT ---
        report = f"""# Báo cáo Review Code

{conclusion}

{jira_section}

---
{tech_section}

---
{action_section}
"""
        state["final_report"] = report
        logger.info("✅ Report generated (Streamlined format)")

    # ================================
    # Formatting Helpers
    # ================================

    def _build_recommendations_from_findings(self, state: ReviewState) -> str:
        """Build actionable recommendations list."""
        items = []
        
        if state.get("requirement_pass") is False:
             items.append("- **🔴 SCOPE**: Vui lòng kiểm tra lại yêu cầu Jira. Code hiện tại không khớp mục tiêu task.")

        # Group findings
        code_findings = state.get("code_quality_findings", [])
        ghosts = state.get("ghost_bridges", [])
        
        # Sort errors first
        severity_order = {"error": 0, "warning": 1, "info": 2}
        code_findings.sort(key=lambda x: severity_order.get(x.get("severity", "info"), 3))

        for f in code_findings:
            sev = f.get("severity", "info")
            icon = "🔴" if sev == "error" else "⚠️" if sev == "warning" else "💡"
            rule = f.get("rule_name", "Issue")
            loc = f"{f.get('file_path','.').split('/')[-1]}:{f.get('line_number','?')}"
            rec = f.get("recommendation") or f.get("message")
            
            # Actionable format
            items.append(f"- {icon} **{rule}** ({loc}): {rec}")

        for g in ghosts:
             items.append(f"- 🔴 **Ghost Bridge** ({g.get('flutter_file','').split('/')[-1]}): Method `{g.get('bridge_method')}` thiếu handler native.")

        if not items:
            return "✅ Code sạch, không có action item."

        return "\n".join(items)

    def _format_impact_paths(self, paths: list[dict[str, Any]]) -> str:
        """Format impact paths for report. Returns empty string when no paths (Zero Noise)."""
        if not paths:
            return ""
        formatted = []
        for path in paths:
            formatted.append(
                f"- **{path['method_name']}** ({path['channel']})\n"
                f"  - Flutter: `{path['files']['flutter']}`\n"
                f"  - Native: `{path['files']['native']}`\n"
            )
        return "\n".join(formatted)

    def _format_ghost_bridges(self, ghosts: list[dict[str, Any]]) -> str:
        """Format ghost bridges for report. Returns empty string when none (Zero Noise)."""
        if not ghosts:
            return ""

        formatted = []
        for ghost in ghosts:
            formatted.append(
                f"- ⚠️ **{ghost['bridge_method']}** (Channel: `{ghost['channel']}`)\n"
                f"  - Called in: `{ghost['flutter_file']}:{ghost['line']}`\n"
                f"  - **Issue:** {ghost['message']}\n"
            )

        return "\n".join(formatted)

    def _format_reasoning_trace(self, trace: list[str]) -> str:
        """
        Format reasoning trace for transparency.

        NEW FEATURE: This addresses the review feedback about adding
        a "Reasoning Trace" to explain how the AI found links.
        """
        if not trace:
            return "_No reasoning trace available._"

        formatted = "This trace shows how the AI analyzed your code:\n\n"
        for i, step in enumerate(trace, 1):
            formatted += f"{i}. {step}\n"

        formatted += "\n_This transparency helps you understand and trust the AI's conclusions._"
        return formatted

    def _format_code_quality_findings(
        self, findings: list[dict[str, Any]]
    ) -> str:
        """
        Format code quality findings into a readable report section.

        Args:
            findings: List of code quality finding dictionaries.

        Returns:
            Formatted markdown section.
        """
        if not findings:
            return "✅ **No code quality issues found.**"

        # Group by severity
        errors = [f for f in findings if f.get("severity") == "error"]
        warnings = [f for f in findings if f.get("severity") == "warning"]
        infos = [f for f in findings if f.get("severity") == "info"]

        sections = []

        # Errors section
        if errors:
            sections.append("### ❌ Critical Errors\n")
            for finding in errors:
                location = f"`{finding['file_path']}`"
                if finding.get("line_number"):
                    location += f":{finding['line_number']}"
                
                sections.append(f"**{finding['rule_name']}** - {location}")
                sections.append(f"- **Issue:** {finding.get('message', 'N/A')}")
                
                if finding.get("code_snippet"):
                    sections.append(f"- **Code:** `{finding['code_snippet'][:100]}`")
                
                if finding.get("recommendation"):
                    sections.append(f"- **Fix:** {finding['recommendation']}")
                
                sections.append("")

        # Warnings section
        if warnings:
            sections.append("### ⚠️ Warnings\n")
            for finding in warnings:
                location = f"`{finding['file_path']}`"
                if finding.get("line_number"):
                    location += f":{finding['line_number']}"
                
                sections.append(f"**{finding['rule_name']}** - {location}")
                sections.append(f"- {finding.get('message', 'N/A')}")
                
                if finding.get("recommendation"):
                    sections.append(f"- **Fix:** {finding['recommendation']}")
                
                sections.append("")

        # Info section
        if infos:
            sections.append("### ℹ️ Suggestions\n")
            for finding in infos:
                location = f"`{finding['file_path']}`"
                if finding.get("line_number"):
                    location += f":{finding['line_number']}"
                
                sections.append(f"- **{finding['rule_name']}** - {location}: {finding.get('message', 'N/A')}")

        return "\n".join(sections)

    def _format_graph_validation_findings(
        self, findings: list[dict[str, Any]]
    ) -> str:
        """
        Format graph validation findings into a readable report section.

        Args:
            findings: List of graph validation finding dictionaries.

        Returns:
            Formatted markdown section.
        """
        if not findings:
            return "✅ **No graph validation issues found.**"

        # Group by finding type
        invalid_refs = [
            f for f in findings if f.get("finding_type") == "invalid_reference"
        ]
        arch_violations = [
            f for f in findings if f.get("finding_type") == "arch_violation"
        ]
        duplicates = [
            f for f in findings if f.get("finding_type") == "duplicate"
        ]

        sections = []

        # Invalid references section
        if invalid_refs:
            sections.append("### ❌ Invalid References (Graph-Backed Validation)\n")
            for finding in invalid_refs:
                location = f"`{finding['file_path']}`"
                if finding.get("line_number"):
                    location += f":{finding['line_number']}"

                sections.append(f"**{location}**")
                sections.append(f"- **Issue:** {finding.get('message', 'N/A')}")
                if finding.get("code_snippet"):
                    sections.append(f"- **Code:** `{finding['code_snippet'][:100]}`")
                if finding.get("recommendation"):
                    sections.append(f"- **Fix:** {finding['recommendation']}")
                sections.append("")

        # Architectural violations section
        if arch_violations:
            sections.append("### 🚨 Architectural Violations\n")
            for finding in arch_violations:
                location = f"`{finding['file_path']}`"
                if finding.get("line_number"):
                    location += f":{finding['line_number']}"

                sections.append(f"**{location}**")
                sections.append(f"- **Issue:** {finding.get('message', 'N/A')}")
                if finding.get("recommendation"):
                    sections.append(f"- **Fix:** {finding['recommendation']}")
                sections.append("")

        # Duplicate code section
        if duplicates:
            sections.append("### ⚠️ Duplicate Code Detected\n")
            for finding in duplicates:
                location = f"`{finding['file_path']}`"
                if finding.get("line_number"):
                    location += f":{finding['line_number']}"

                sections.append(f"**{location}**")
                sections.append(f"- **Issue:** {finding.get('message', 'N/A')}")
                metadata = finding.get("metadata", {})
                if metadata.get("duplicate_file"):
                    sections.append(
                        f"- **Duplicate Location:** `{metadata['duplicate_file']}:{metadata.get('duplicate_line', '?')}`"
                    )
                if finding.get("recommendation"):
                    sections.append(f"- **Fix:** {finding['recommendation']}")
                sections.append("")

        return "\n".join(sections)

    def _format_context_gap_warning(self, missing_entities: list[str]) -> str:
        """
        Format context gap warning for missing entities.

        NEW FEATURE: Active Clarification - warns when entities mentioned
        in the review have no graph data, prompting the user to provide
        missing documentation or code repositories.
        """
        if not missing_entities:
            return ""

        formatted = f"""
---

## ⚠️ CONTEXT GAP WARNING

The following entities were mentioned but have no graph data:
{', '.join(f'`{entity}`' for entity in missing_entities)}

**Action Required:** Please provide:
1. Documentation links for these components
2. Code repository containing these methods
3. Or confirm if these are external dependencies

"""
        return formatted
