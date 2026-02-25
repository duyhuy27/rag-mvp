"""
Cross-Platform Code Review API Endpoints.

Provides REST API for:
- Code ingestion (Dart/Kotlin → Neo4j)
- Cross-platform trace visualization
- Multi-agent MR review
- Ghost bridge detection

These endpoints power the "WOW" demo and production code review workflows.
"""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.neo4j_driver import Neo4jDriver, get_neo4j_driver
from app.services.code_parser import CodeParser
from app.services.neo4j_ingestor import Neo4jIngestor
from app.agents.orchestrator import ReviewOrchestrator
from app.services.embedding_service import EmbeddingService, get_embedding_service
from app.services.gitlab_service import get_gitlab_service, GitLabService
from app.services.telegram_service import get_telegram_service, TelegramService
from app.services.vector_store import VectorService, get_vector_service
from app.utils.cypher_queries import (
    get_cross_platform_trace,
    detect_ghost_bridges,
    get_bridge_statistics,
    get_traceable_methods,
    get_impact_analysis,
    has_native_nodes,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/review", tags=["review"])


# ================================
# Request/Response Models
# ================================


class IngestRequest(BaseModel):
    """Request model for code ingestion."""

    repo_path: str = Field(
        ...,
        description="Absolute path to the repository to ingest",
        examples=["/Users/dev/projects/my-flutter-app"],
    )
    project_type: Literal["flutter", "native"] = Field(
        ..., description="Project type: 'flutter' or 'native'"
    )
    batch_size: int = Field(
        default=50,
        ge=1,
        le=100,
        description="Number of files to process per batch",
    )


class IngestResponse(BaseModel):
    """Response model for ingestion results."""

    status: str
    stats: dict[str, int]
    message: str


class TraceRequest(BaseModel):
    """Request model for cross-platform trace."""

    method_name: str = Field(..., description="The method name to trace")
    channel: str | None = Field(
        default=None, description="Optional channel filter"
    )


class AnalyzeRequest(BaseModel):
    """Request model for MR analysis."""

    jira_description: str = Field(
        ...,
        description="Jira ticket description or MR title",
        examples=["Fix WiFi connection timeout issue"],
    )
    mr_diff: str = Field(
        ..., description="Git diff of the merge request"
    )
    project_type: str = Field(
        default="flutter",
        description="Project type: 'flutter', 'native', or 'general'",
    )
    full_health_check: bool = Field(
        default=False,
        description="If True, report all ghost bridges in codebase. If False, only ghost bridges in MR-changed files.",
    )


class AnalyzeFromMRRequest(BaseModel):
    """Request model for MR analysis from MR URL."""

    mr_url: str = Field(
        ...,
        description="GitLab MR URL",
        examples=["https://gitlab.com/project/repo/-/merge_requests/123"],
    )
    jira_description: str | None = Field(
        default=None,
        description="Optional Jira ticket description",
    )
    reviewer_description: str | None = Field(
        default=None,
        description="Optional reviewer notes",
    )
    telegram_chat_id: str | None = Field(
        default=None,
        description="Optional Telegram chat ID override",
    )
    project_type: str = Field(
        default="flutter",
        description="Project type: 'flutter', 'native', or 'general'",
    )
    full_health_check: bool = Field(
        default=False,
        description="If True, report all ghost bridges in codebase (Full Health Check).",
    )


class MRDetailsRequest(BaseModel):
    """Request model for MR details preview."""

    mr_url: str = Field(
        ...,
        description="GitLab MR URL",
        examples=["https://gitlab.com/project/repo/-/merge_requests/123"],
    )


class MRDetailsResponse(BaseModel):
    """Response model for MR details preview."""

    title: str
    author: str
    web_url: str
    description: str | None


class AnalyzeResponse(BaseModel):
    """Response model for MR analysis."""

    status: str
    report: str
    reasoning_trace: list[str]
    impact_paths_count: int
    ghost_bridges_count: int


class AnalyzeFromMRResponse(BaseModel):
    """Response model for MR URL analysis."""

    status: str
    report: str
    reasoning_trace: list[str]
    impact_paths_count: int
    ghost_bridges_count: int
    telegram_sent: bool
    mr_title: str
    mr_author: str
    mr_url: str


class ImpactAnalysisRequest(BaseModel):
    """Request model for impact analysis."""

    changed_files: list[str] = Field(
        ...,
        description="List of file paths that were modified",
        examples=[["lib/wifi_manager.dart", "android/WifiHandler.kt"]],
    )


# ================================
# Dependency Injection
# ================================

Neo4jDriverDep = Annotated[Neo4jDriver, Depends(get_neo4j_driver)]


async def get_code_parser() -> CodeParser:
    """Get or create the code parser instance."""
    return CodeParser()


async def get_neo4j_ingestor(
    driver: Neo4jDriverDep,
    parser: Annotated[CodeParser, Depends(get_code_parser)],
) -> Neo4jIngestor:
    """Get or create the Neo4j ingestor instance."""
    return Neo4jIngestor(driver, parser)


async def get_review_orchestrator(
    driver: Neo4jDriverDep,
    project_type: str = "flutter",
) -> ReviewOrchestrator:
    """
    Get or create the review orchestrator instance with RAG services.
    
    Args:
        driver: Neo4j driver instance.
        project_type: Project type ('flutter', 'native', 'general').
    
    Returns:
        ReviewOrchestrator instance with VectorService and EmbeddingService.
    """
    # Inject RAG services (graceful fallback if not available)
    vector_service: VectorService | None = None
    embedding_service: EmbeddingService | None = None
    try:
        vector_service = await get_vector_service()
    except Exception as e:
        logger.warning("VectorService not available for review: %s", e)
    try:
        embedding_service = await get_embedding_service()
    except Exception as e:
        logger.warning("EmbeddingService not available for review: %s", e)

    return ReviewOrchestrator(
        driver,
        project_type=project_type,
        vector_service=vector_service,
        embedding_service=embedding_service,
    )


async def get_gitlab_client() -> GitLabService:
    """Get GitLab service instance."""
    return await get_gitlab_service()


async def get_telegram_client() -> TelegramService:
    """Get Telegram service instance."""
    return get_telegram_service()


# ================================
# API Endpoints
# ================================


@router.post("/ingest", response_model=IngestResponse)
async def ingest_code(
    request: IngestRequest,
    ingestor: Annotated[Neo4jIngestor, Depends(get_neo4j_ingestor)],
) -> IngestResponse:
    """
    Ingest a repository into Neo4j graph database.

    This endpoint parses Dart or Kotlin code using Tree-sitter and
    ingests the parsed structure (methods, bridge calls, handlers)
    into Neo4j for cross-platform analysis.

    Args:
        request: Ingestion request with repo path and project type.
        ingestor: Neo4j ingestor instance (injected).

    Returns:
        Ingestion statistics and status.

    Raises:
        HTTPException: If ingestion fails.
    """
    try:
        logger.info(
            f"Starting ingestion: {request.repo_path} ({request.project_type})"
        )

        stats = await ingestor.ingest_repository(
            repo_path=request.repo_path,
            project_type=request.project_type,
            batch_size=request.batch_size,
        )

        return IngestResponse(
            status="success",
            stats=stats,
            message=f"Successfully ingested {stats['files_processed']} files",
        )

    except Exception as e:
        logger.error(f"Ingestion failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ingestion failed: {str(e)}",
        ) from e


@router.get("/trace/{method_name}")
async def get_trace(
    method_name: str,
    channel: str | None = None,
    driver: Neo4jDriverDep = None,
):
    """
    Get cross-platform trace for a specific method.

    This is the "WOW" endpoint for demo - it visualizes the complete
    path from Flutter method → BridgeKey → Native handler.

    Args:
        method_name: The Flutter method name to trace.
        channel: Optional channel filter.
        driver: Neo4j driver instance (injected).

    Returns:
        Trace result with nodes, edges, and file paths.

    Raises:
        HTTPException: If trace retrieval fails.
    """
    try:
        logger.info(f"Getting trace for method: {method_name}")

        trace = await get_cross_platform_trace(driver, method_name, channel)

        if not trace.get("found"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No cross-platform trace found for method: {method_name}",
            )

        return trace

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Trace retrieval failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Trace retrieval failed: {str(e)}",
        ) from e


class TraceableMethodItem(BaseModel):
    """One traceable method (Flutter -> BridgeKey -> Native)."""

    method_name: str = Field(..., description="Flutter method name")
    channel: str = Field(default="", description="MethodChannel / bridge channel")


class TraceableMethodsResponse(BaseModel):
    """List of methods that have a full cross-platform trace (for demo/testing)."""

    methods: list[TraceableMethodItem] = Field(
        default_factory=list,
        description="Method names and channels that can be used with GET /trace/{method_name}",
    )


@router.get(
    "/traceable-methods",
    response_model=TraceableMethodsResponse,
    status_code=status.HTTP_200_OK,
    summary="List traceable methods",
    description=(
        "Return Flutter method names that have a full cross-platform trace in the graph. "
        "Use these method names (and optional channel) to test GET /trace/{method_name}."
    ),
)
async def list_traceable_methods(
    limit: int = 100,
    project_tag: str | None = None,
    driver: Neo4jDriverDep = None,
) -> TraceableMethodsResponse:
    """
    List methods that have a trace (Flutter -> BridgeKey -> Native).

    Query params:
        limit: Max number to return (default 100).
        project_tag: Optional filter by project_tag (e.g. from @mentions).
    """
    if driver is None:
        return TraceableMethodsResponse(methods=[])
    try:
        project_tags = [project_tag] if project_tag else None
        items = await get_traceable_methods(driver, limit=limit, project_tags=project_tags)
        return TraceableMethodsResponse(
            methods=[TraceableMethodItem(method_name=m["method_name"], channel=m.get("channel") or "") for m in items]
        )
    except Exception as e:
        logger.error(f"Traceable methods list failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list traceable methods: {str(e)}",
        ) from e


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_mr(
    request: AnalyzeRequest,
    driver: Neo4jDriverDep,
) -> AnalyzeResponse:
    """
    Run multi-agent code review on a merge request.

    This endpoint orchestrates specialized agents to perform
    comprehensive cross-platform code review with:
    - Code quality analysis
    - Graph-based impact analysis
    - Security and performance review
    - Detailed audit with line-specific recommendations

    Args:
        request: Analysis request with Jira description and MR diff.
        driver: Neo4j driver instance (injected).

    Returns:
        Analysis report with reasoning trace.

    Raises:
        HTTPException: If analysis fails.
    """
    try:
        logger.info("Starting multi-agent MR analysis")

        orchestrator = await get_review_orchestrator(driver, request.project_type)
        result = await orchestrator.run(
            {
                "jira_description": request.jira_description,
                "mr_diff": request.mr_diff,
                "project_type": request.project_type,
                "full_health_check": request.full_health_check,
            }
        )

        return AnalyzeResponse(
            status="success",
            report=result["final_report"],
            reasoning_trace=result["reasoning_trace"],
            impact_paths_count=len(result["impact_paths"]),
            ghost_bridges_count=len(result["ghost_bridges"]),
        )

    except Exception as e:
        logger.error(f"MR analysis failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}",
        ) from e


@router.post("/analyze-from-mr", response_model=AnalyzeFromMRResponse)
async def analyze_mr_from_url(
    request: AnalyzeFromMRRequest,
    driver: Neo4jDriverDep,
    gitlab_service: Annotated[GitLabService, Depends(get_gitlab_client)],
    telegram_service: Annotated[TelegramService, Depends(get_telegram_client)],
) -> AnalyzeFromMRResponse:
    """
    Analyze a GitLab Merge Request by URL and send report to Telegram.

    Args:
        request: MR analysis request with MR URL and optional context.
        driver: Neo4j driver instance.
        gitlab_service: GitLab service for API calls.
        telegram_service: Telegram service for notifications.

    Returns:
        AnalyzeFromMRResponse with report and Telegram status.
    """
    try:
        logger.info("Starting MR analysis from URL: %s", request.mr_url)

        details = await gitlab_service.get_merge_request_details(request.mr_url)
        mr_info = details.get("mr_info", {})
        mr_diff = await gitlab_service.get_merge_request_diff(request.mr_url)

        mr_title = mr_info.get("title", "")
        mr_author = mr_info.get("author", {}).get("username", "unknown")
        mr_description = mr_info.get("description", "") or ""

        context_blocks = []
        if mr_title:
            context_blocks.append(f"MR Title: {mr_title}")
        if mr_description:
            context_blocks.append(f"MR Description:\n{mr_description}")
        if request.jira_description:
            context_blocks.append(f"Jira Description:\n{request.jira_description}")
        if request.reviewer_description:
            context_blocks.append(
                f"Reviewer Notes:\n{request.reviewer_description}"
            )

        combined_description = "\n\n".join(context_blocks).strip()

        orchestrator = await get_review_orchestrator(driver, request.project_type)
        result = await orchestrator.run(
            {
                "jira_description": combined_description,
                "mr_diff": mr_diff,
                "project_type": request.project_type,
                "full_health_check": request.full_health_check,
            }
        )

        telegram_sent = False
        if request.telegram_chat_id:
            try:
                telegram_sent = await telegram_service.send_review_report(
                    report=result["final_report"],
                    mr_url=request.mr_url,
                    chat_id=request.telegram_chat_id,
                )
            except Exception as tg_err:
                logger.warning(
                    "Telegram send failed (report still returned in response): %s",
                    tg_err,
                )

        return AnalyzeFromMRResponse(
            status="success",
            report=result["final_report"],
            reasoning_trace=result["reasoning_trace"],
            impact_paths_count=len(result["impact_paths"]),
            ghost_bridges_count=len(result["ghost_bridges"]),
            telegram_sent=telegram_sent,
            mr_title=mr_title,
            mr_author=mr_author,
            mr_url=request.mr_url,
        )

    except Exception as e:
        logger.error("MR analysis from URL failed: %s", str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Analysis failed: {str(e)}",
        ) from e


@router.post("/mr-details", response_model=MRDetailsResponse)
async def get_mr_details(
    request: MRDetailsRequest,
    gitlab_service: Annotated[GitLabService, Depends(get_gitlab_client)],
) -> MRDetailsResponse:
    """
    Fetch MR details for confirmation UI.

    Args:
        request: MR details request with MR URL.
        gitlab_service: GitLab service for API calls.

    Returns:
        MRDetailsResponse with title, author, and URL.
    """
    try:
        details = await gitlab_service.get_merge_request_details(request.mr_url)
        mr_info = details.get("mr_info", {})
        return MRDetailsResponse(
            title=mr_info.get("title", ""),
            author=mr_info.get("author", {}).get("username", "unknown"),
            web_url=mr_info.get("web_url", request.mr_url),
            description=mr_info.get("description"),
        )
    except Exception as e:
        logger.error("Failed to fetch MR details: %s", str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch MR details: {str(e)}",
        ) from e


@router.get("/ghost-bridges")
async def get_ghost_bridges(driver: Neo4jDriverDep):
    """
    Detect ghost bridges (bridge calls with no Native handlers).

    Smart filter: disabled when graph has no Android/iOS code (returns empty list).
    Blacklisted channels (indirect, api, http, dio) are excluded.
    """
    try:
        has_native = await has_native_nodes(driver)
        if not has_native:
            return {
                "status": "success",
                "ghost_bridges_count": 0,
                "ghost_bridges": [],
                "severity": "OK",
                "ghost_bridges_disabled": True,
                "reason": "No Android/iOS code in graph; ghost bridge check skipped to avoid false positives.",
            }
        ghosts = await detect_ghost_bridges(driver)
        return {
            "status": "success",
            "ghost_bridges_count": len(ghosts),
            "ghost_bridges": ghosts,
            "severity": "HIGH" if ghosts else "OK",
            "ghost_bridges_disabled": False,
        }
    except Exception as e:
        logger.error("Ghost bridge detection failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Detection failed: {str(e)}",
        ) from e


@router.get("/statistics")
async def get_statistics(driver: Neo4jDriverDep):
    """
    Get overall bridge usage statistics.

    Provides dashboard metrics about bridge coverage, ghost bridges,
    and overall health of the cross-platform integration.

    Args:
        driver: Neo4j driver instance (injected).

    Returns:
        Statistics dictionary.

    Raises:
        HTTPException: If statistics retrieval fails.
    """
    try:
        logger.info("Getting bridge statistics")

        stats = await get_bridge_statistics(driver)

        return {
            "status": "success",
            "statistics": stats,
        }

    except Exception as e:
        logger.error(f"Statistics retrieval failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Statistics failed: {str(e)}",
        ) from e


@router.post("/impact-analysis")
async def analyze_impact(
    request: ImpactAnalysisRequest,
    driver: Neo4jDriverDep,
):
    """
    Analyze the impact of changes to specific files.

    Given a list of changed files (from MR diff), identifies all
    downstream dependencies and affected areas in the codebase.

    Args:
        request: Impact analysis request with changed files.
        driver: Neo4j driver instance (injected).

    Returns:
        Impact analysis report.

    Raises:
        HTTPException: If analysis fails.
    """
    try:
        logger.info(f"Analyzing impact of {len(request.changed_files)} changed files")

        impact = await get_impact_analysis(driver, request.changed_files)

        return {
            "status": "success",
            "impact_analysis": impact,
        }

    except Exception as e:
        logger.error(f"Impact analysis failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Impact analysis failed: {str(e)}",
        ) from e


@router.get("/health")
async def health_check(driver: Neo4jDriverDep):
    """
    Check health of Neo4j connection and graph database.

    Args:
        driver: Neo4j driver instance (injected).

    Returns:
        Health status dictionary.

    Raises:
        HTTPException: If health check fails.
    """
    try:
        health = await driver.health_check()
        return {
            "status": "healthy",
            "neo4j": health,
        }
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Neo4j health check failed: {str(e)}",
        ) from e
