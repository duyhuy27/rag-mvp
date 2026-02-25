"""
Deep Search Agent with LangGraph Multi-Agent Workflow.

Auto-discovers related methods and performs comprehensive searches
using a multi-agent architecture with error handling and fallbacks.

Phase 4 (Week 3): Multi-agent deep search with parallel expansion.
"""

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional

from langgraph.graph import StateGraph, END

from app.services.code_parser import CodeParser
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import VectorService

logger = logging.getLogger(__name__)


class DeepSearchAgent:
    """
    Multi-agent workflow for deep code search with auto-expansion.
    
    Workflow:
    1. Query Analyzer: Classify query type and extract keywords
    2. Initial Retrieval: Standard hybrid search
    3. Entity Extractor: Parse retrieved chunks to find all methods/classes
    4. Expansion Search (conditional): Search for related discovered methods
    5. Synthesizer: Combine all results and format for LLM
    
    Features:
    - Error handling at each node with timeouts
    - Fallback paths when nodes fail
    - Parallel expansion search for 3x speedup
    """
    
    def __init__(
        self,
        vector_service: VectorService,
        embedding_service: EmbeddingService,
        code_parser: Optional[CodeParser] = None,
        timeout_per_node: float = 10.0,
        max_expansion_methods: int = 10,
    ):
        """
        Initialize the deep search agent.
        
        Args:
            vector_service: Vector store service for search.
            embedding_service: Embedding service for query encoding.
            code_parser: Code parser for extracting methods (optional).
            timeout_per_node: Timeout for each workflow node (seconds).
            max_expansion_methods: Max methods to search during expansion.
        """
        self.vector = vector_service
        self.embedding = embedding_service
        self.code_parser = code_parser or CodeParser()
        self.timeout_per_node = timeout_per_node
        self.max_expansion_methods = max_expansion_methods
        
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """
        Build LangGraph workflow with error handling at each node.
        
        Returns:
            Compiled StateGraph instance.
        """
        # Define state type
        from typing import TypedDict
        
        class AgentState(TypedDict, total=False):
            original_query: str
            query_analysis: Dict[str, Any]
            initial_chunks: List[Dict[str, Any]]
            discovered_methods: List[Dict[str, Any]]
            expanded_chunks: List[Dict[str, Any]]
            final_answer: str
            error: Optional[str]
            fallback_mode: bool
            project_tags: Optional[List[str]]
            reasoning_trace: List[str]  # NEW: Track agent reasoning steps
        
        # Create graph
        workflow = StateGraph(AgentState)
        
        # Add nodes (each wrapped with error handling)
        workflow.add_node("query_analyzer", self._safe_analyze_query)
        workflow.add_node("initial_retrieval", self._safe_initial_search)
        workflow.add_node("entity_extractor", self._safe_extract_entities)
        workflow.add_node("expansion_search", self._safe_expand_search)
        workflow.add_node("synthesizer", self._safe_synthesize_answer)
        
        # Set entry point
        workflow.set_entry_point("query_analyzer")
        
        # Add edges
        workflow.add_edge("query_analyzer", "initial_retrieval")
        workflow.add_edge("initial_retrieval", "entity_extractor")
        
        # Conditional edge: decide whether to expand
        workflow.add_conditional_edges(
            "entity_extractor",
            self._should_expand,
            {
                "expand": "expansion_search",
                "synthesize": "synthesizer",
                "fallback": "synthesizer",  # Fallback path if extraction fails
            }
        )
        
        workflow.add_edge("expansion_search", "synthesizer")
        workflow.add_edge("synthesizer", END)
        
        return workflow.compile()
    
    async def run(
        self,
        query: str,
        project_tags: Optional[List[str]] = None,
        limit: int = 10,
    ) -> Dict[str, Any]:
        """
        Run the deep search workflow.
        
        Args:
            query: User query string.
            project_tags: Optional list of project tags for filtering.
            limit: Max results to return.
        
        Returns:
            Dict with keys: final_answer, all_chunks, discovered_methods,
            expansion_triggered, error (if any).
        """
        # Initialize state
        initial_state = {
            "original_query": query,
            "query_analysis": {},
            "initial_chunks": [],
            "discovered_methods": [],
            "expanded_chunks": [],
            "final_answer": "",
            "error": None,
            "fallback_mode": False,
            "project_tags": project_tags,
            "limit": limit,
            "reasoning_trace": [],  # Initialize reasoning trace
        }
        
        try:
            # Run workflow
            final_state = await self.graph.ainvoke(initial_state)
            
            # Combine all chunks
            all_chunks = (
                final_state.get("initial_chunks", []) +
                final_state.get("expanded_chunks", [])
            )
            
            # Deduplicate by ID
            unique_chunks = {c.get("id"): c for c in all_chunks if c.get("id")}
            
            return {
                "final_answer": final_state.get("final_answer", ""),
                "all_chunks": list(unique_chunks.values()),
                "discovered_methods": final_state.get("discovered_methods", []),
                "expansion_triggered": len(final_state.get("expanded_chunks", [])) > 0,
                "error": final_state.get("error"),
                "reasoning_trace": final_state.get("reasoning_trace", []),  # Include agent reasoning
            }
        
        except Exception as e:
            logger.error(f"Deep search workflow failed: {e}", exc_info=True)
            return {
                "final_answer": f"Error: {str(e)}",
                "all_chunks": [],
                "discovered_methods": [],
                "expansion_triggered": False,
                "error": str(e),
            }
    
    # ==========================================
    # Node Implementations (with error handling)
    # ==========================================
    
    async def _safe_analyze_query(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Query analyzer with timeout and error handling."""
        try:
            return await asyncio.wait_for(
                self._analyze_query(state),
                timeout=self.timeout_per_node
            )
        except asyncio.TimeoutError:
            logger.error("⏱️ Query analysis timeout")
            state["error"] = "timeout"
            state["fallback_mode"] = True
            return state
        except Exception as e:
            logger.exception(f"❌ Query analysis failed: {e}")
            state["error"] = str(e)
            state["fallback_mode"] = True
            return state
    
    async def _analyze_query(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analyze query to detect type and extract keywords.
        
        Query types:
        - "how": Flow/explanation queries
        - "what": Definition queries
        - "trace_flow": Cross-platform tracing
        - "debug": Bug investigation
        """
        query = state["original_query"]
        
        # Simple heuristic classification
        query_lower = query.lower()
        
        query_type = "general"
        if any(word in query_lower for word in ["how", "luồng", "flow", "process"]):
            query_type = "how"
        elif any(word in query_lower for word in ["what", "là gì", "define"]):
            query_type = "what"
        elif any(word in query_lower for word in ["trace", "connect", "liên kết"]):
            query_type = "trace_flow"
        elif any(word in query_lower for word in ["bug", "error", "fix", "debug"]):
            query_type = "debug"
        
        # Extract keywords (simple regex for now)
        # Look for camelCase identifiers (likely method/class names)
        keywords = re.findall(r'\b[a-z]+[A-Z]\w*\b', query)
        
        state["query_analysis"] = {
            "type": query_type,
            "keywords": keywords,
        }
        
        # Add reasoning trace
        state.setdefault("reasoning_trace", []).append(
            f"[Query Analyzer] Detected query type: '{query_type}', extracted {len(keywords)} keywords"
        )
        
        logger.info(f"Query analysis: type={query_type}, keywords={keywords}")
        return state
    
    async def _safe_initial_search(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Initial search with timeout and error handling."""
        try:
            return await asyncio.wait_for(
                self._initial_search(state),
                timeout=self.timeout_per_node
            )
        except asyncio.TimeoutError:
            logger.error("⏱️ Initial search timeout")
            state["error"] = "timeout"
            state["fallback_mode"] = True
            return state
        except Exception as e:
            logger.exception(f"❌ Initial search failed: {e}")
            state["error"] = str(e)
            state["fallback_mode"] = True
            return state
    
    async def _initial_search(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Standard hybrid search with reranking."""
        query = state["original_query"]
        limit = state.get("limit", 10)
        project_tags = state.get("project_tags")
        
        # Generate embeddings
        embeddings = await self.embedding.embed_query(query)
        
        # Build filter
        filter_conditions = {}
        if project_tags:
            filter_conditions["project_tag"] = {"$in": project_tags}
        
        # Hybrid search
        results = await self.vector.hybrid_search(
            query=query,
            dense_vector=embeddings["dense"],
            sparse_vector=embeddings["sparse"],
            limit=limit,
            filter_conditions=filter_conditions,
        )
        
        state["initial_chunks"] = results
        
        # Add reasoning trace
        state.setdefault("reasoning_trace", []).append(
            f"[Initial Retrieval] Hybrid search found {len(results)} chunks"
            + (f" (filtered by projects: {', '.join(project_tags)})" if project_tags else "")
        )
        
        logger.info(f"Initial search: {len(results)} chunks found")
        return state
    
    async def _safe_extract_entities(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Entity extraction with timeout and error handling."""
        try:
            return await asyncio.wait_for(
                self._extract_entities(state),
                timeout=self.timeout_per_node
            )
        except asyncio.TimeoutError:
            logger.error("⏱️ Entity extraction timeout")
            state["error"] = "timeout"
            state["fallback_mode"] = True
            return state
        except Exception as e:
            logger.exception(f"❌ Entity extraction failed: {e}")
            state["error"] = str(e)
            state["fallback_mode"] = True
            return state
    
    async def _extract_entities(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract methods/classes from retrieved chunks.
        
        Uses regex and code parser to find all methods in retrieved files.
        """
        chunks = state["initial_chunks"]
        
        if not chunks:
            logger.warning("No chunks to extract entities from")
            state["discovered_methods"] = []
            return state
        
        # Extract unique file paths from chunks
        files = set()
        for chunk in chunks:
            payload = chunk.get("payload", {})
            file_path = payload.get("file_path", "")
            if file_path:
                files.add(file_path)
        
        logger.info(f"Extracting entities from {len(files)} files")
        
        # Extract methods from each file's content
        # For simplicity, we'll extract from the chunk content itself
        discovered_methods = []
        
        for chunk in chunks:
            payload = chunk.get("payload", {})
            content = payload.get("content", "")
            file_path = payload.get("file_path", "")
            
            # Look for method definitions using regex
            # Dart: void methodName(
            # Kotlin: fun methodName(
            # Python: def methodName(
            # JavaScript: function methodName(
            
            patterns = [
                r'\b(?:void|Future|Stream|int|String|bool|double)\s+(\w+)\s*\(',  # Dart
                r'\bfun\s+(\w+)\s*\(',  # Kotlin
                r'\bdef\s+(\w+)\s*\(',  # Python
                r'\bfunction\s+(\w+)\s*\(',  # JavaScript
                r'\b(\w+)\s*\([^)]*\)\s*{',  # Generic method pattern
            ]
            
            for pattern in patterns:
                matches = re.findall(pattern, content)
                for method_name in matches:
                    if len(method_name) > 2:  # Filter out very short names
                        discovered_methods.append({
                            "name": method_name,
                            "file_path": file_path,
                            "source_chunk_id": chunk.get("id"),
                        })
        
        # Deduplicate by method name
        unique_methods = {m["name"]: m for m in discovered_methods}
        state["discovered_methods"] = list(unique_methods.values())
        
        # Add reasoning trace
        method_names = [m["name"] for m in state["discovered_methods"][:5]]  # First 5
        state.setdefault("reasoning_trace", []).append(
            f"[Entity Extractor] Discovered {len(state['discovered_methods'])} unique methods/functions: "
            + (", ".join(method_names) + ("..." if len(state['discovered_methods']) > 5 else ""))
        )
        
        logger.info(f"Discovered {len(state['discovered_methods'])} unique methods")
        return state
    
    def _should_expand(self, state: Dict[str, Any]) -> str:
        """
        Decide if expansion search is needed.
        
        Expansion criteria:
        - Query type is "how" or "trace_flow"
        - OR discovered methods > 1 and initial chunks < 3
        """
        if state.get("fallback_mode"):
            return "fallback"
        
        query_type = state.get("query_analysis", {}).get("type", "general")
        discovered_methods = state.get("discovered_methods", [])
        initial_chunks = state.get("initial_chunks", [])
        
        # Trigger expansion for flow/trace queries
        if query_type in ["how", "trace_flow"]:
            logger.info(f"Triggering expansion: query type is {query_type}")
            return "expand"
        
        # Trigger expansion if we found multiple methods but few chunks
        if len(discovered_methods) > 1 and len(initial_chunks) < 3:
            logger.info(
                f"Triggering expansion: {len(discovered_methods)} methods, "
                f"{len(initial_chunks)} chunks"
            )
            return "expand"
        
        logger.info("Skipping expansion: synthesizing directly")
        return "synthesize"
    
    async def _safe_expand_search(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Expansion search with timeout and error handling."""
        try:
            return await asyncio.wait_for(
                self._expand_search(state),
                timeout=self.timeout_per_node * 2  # Double timeout for parallel ops
            )
        except asyncio.TimeoutError:
            logger.error("⏱️ Expansion search timeout")
            state["error"] = "timeout"
            state["expanded_chunks"] = []  # Continue with empty expansion
            return state
        except Exception as e:
            logger.exception(f"❌ Expansion search failed: {e}")
            state["error"] = str(e)
            state["expanded_chunks"] = []  # Continue with empty expansion
            return state
    
    async def _expand_search(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Create sub-queries for each discovered method and search in parallel.
        
        ⚠️ OPTIMIZATION: Run queries in parallel (3x faster than sequential).
        """
        methods = state.get("discovered_methods", [])
        project_tags = state.get("project_tags")
        
        # Limit to top N methods to avoid explosion
        methods = methods[:self.max_expansion_methods]
        
        logger.info(f"Expanding search for {len(methods)} methods in parallel")
        
        async def search_method(method: Dict[str, Any]) -> List[Dict[str, Any]]:
            """Search for a single method with error handling."""
            try:
                method_name = method["name"]
                file_path = method.get("file_path", "")
                
                # Build sub-query
                sub_query = f"Implementation of {method_name}"
                if file_path:
                    sub_query += f" in {file_path}"
                
                # Get embeddings
                embeddings = await self.embedding.embed_query(sub_query)
                
                # Build filter
                filter_conditions = {}
                if project_tags:
                    filter_conditions["project_tag"] = {"$in": project_tags}
                
                # Search
                results = await self.vector.hybrid_search(
                    query=sub_query,
                    dense_vector=embeddings["dense"],
                    sparse_vector=embeddings["sparse"],
                    limit=2,  # Only top 2 per method
                    filter_conditions=filter_conditions,
                )
                
                logger.debug(f"Method {method_name}: {len(results)} chunks found")
                return results
            
            except Exception as e:
                logger.warning(f"Method search failed for {method.get('name')}: {e}")
                return []  # Non-blocking: continue with other methods
        
        # Execute all searches in parallel
        tasks = [search_method(m) for m in methods]
        results_list = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Flatten results, filter out exceptions
        expanded_chunks = []
        for result in results_list:
            if isinstance(result, Exception):
                logger.warning(f"Expansion search exception: {result}")
            elif result:
                expanded_chunks.extend(result)
        
        # Deduplicate by chunk ID
        unique_expanded = {c.get("id"): c for c in expanded_chunks if c.get("id")}
        state["expanded_chunks"] = list(unique_expanded.values())
        
        # Add reasoning trace
        state.setdefault("reasoning_trace", []).append(
            f"[Expansion Search] Searched {len(methods)} methods in parallel → found {len(state['expanded_chunks'])} additional chunks"
        )
        
        logger.info(f"✅ Expanded search: {len(state['expanded_chunks'])} additional chunks found")
        return state
    
    async def _safe_synthesize_answer(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Synthesizer with timeout and error handling."""
        try:
            return await asyncio.wait_for(
                self._synthesize_answer(state),
                timeout=self.timeout_per_node
            )
        except asyncio.TimeoutError:
            logger.error("⏱️ Synthesis timeout")
            state["error"] = "timeout"
            state["final_answer"] = "Search completed but synthesis timed out."
            return state
        except Exception as e:
            logger.exception(f"❌ Synthesis failed: {e}")
            state["error"] = str(e)
            state["final_answer"] = f"Error synthesizing answer: {str(e)}"
            return state
    
    async def _synthesize_answer(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """
        Synthesize final answer from all chunks.
        
        Note: This just formats the chunks. The actual LLM generation
        happens in the chat endpoint using the returned chunks.
        """
        initial_chunks = state.get("initial_chunks", [])
        expanded_chunks = state.get("expanded_chunks", [])
        
        # Combine and deduplicate
        all_chunks = initial_chunks + expanded_chunks
        unique_chunks = {c.get("id"): c for c in all_chunks if c.get("id")}
        
        # Format summary
        summary = (
            f"Deep search completed:\n"
            f"- Initial retrieval: {len(initial_chunks)} chunks\n"
            f"- Expanded search: {len(expanded_chunks)} chunks\n"
            f"- Total unique chunks: {len(unique_chunks)}\n"
            f"- Discovered methods: {len(state.get('discovered_methods', []))}"
        )
        
        # Add reasoning trace
        state.setdefault("reasoning_trace", []).append(
            f"[Synthesizer] Combined {len(initial_chunks)} + {len(expanded_chunks)} chunks → {len(unique_chunks)} unique results"
        )
        
        state["final_answer"] = summary
        logger.info(summary)
        return state
