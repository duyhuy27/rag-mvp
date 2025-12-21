"""
GitLab Service Module.

Production-grade async client for GitLab Enterprise API integration.
Supports fetching projects from groups and preparing authenticated clone URLs
for private repositories behind corporate VPN.

Features:
- Async HTTP client with configurable SSL verification
- Group projects listing with pagination support
- OAuth2 token injection into clone URLs
- Comprehensive error handling and logging
"""

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import quote, urlparse, urlunparse

import httpx

from app.core.config import Settings, get_settings
from app.core.exceptions import VectorStoreException

# Configure module logger
logger = logging.getLogger(__name__)


class GitLabService:
    """
    Async service for GitLab API interactions.

    This service provides methods for:
    - Fetching projects from GitLab groups
    - Preparing authenticated clone URLs
    - Handling corporate network SSL certificates

    Attributes:
        settings: Application settings instance.
        client: Async HTTP client for GitLab API calls.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        """
        Initialize the GitLabService.

        Args:
            settings: Optional Settings instance. If not provided,
                     will use the global settings.
        """
        self.settings = settings or get_settings()
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def client(self) -> httpx.AsyncClient:
        """
        Get the HTTP client, initializing if necessary.

        Returns:
            httpx.AsyncClient: The async HTTP client instance.

        Raises:
            VectorStoreException: If client initialization fails.
        """
        if self._client is None:
            raise VectorStoreException(
                message="GitLab client not initialized. Call connect() first.",
                details={"service": "gitlab"},
            )
        return self._client

    async def connect(self) -> None:
        """
        Initialize the async HTTP client.

        Configures authentication headers and SSL verification
        based on application settings.
        """
        if not self.settings.gitlab_token:
            logger.warning(
                "GitLab token not configured. API calls will fail for private repos."
            )

        self._client = httpx.AsyncClient(
            base_url=self.settings.gitlab_url,
            headers={
                "PRIVATE-TOKEN": self.settings.gitlab_token,
                "Content-Type": "application/json",
            },
            verify=self.settings.gitlab_verify_ssl,
            timeout=30.0,
        )

        logger.info(
            "GitLab client connected to %s (SSL verify: %s)",
            self.settings.gitlab_url,
            self.settings.gitlab_verify_ssl,
        )

    async def disconnect(self) -> None:
        """Close the HTTP client connection."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            logger.debug("GitLab client disconnected")

    async def get_group_projects(
        self,
        group_id: int,
        per_page: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Fetch all projects from a GitLab group.

        Handles pagination automatically to retrieve all projects
        even if count exceeds per_page limit.

        Args:
            group_id: GitLab group ID.
            per_page: Number of projects per page (max 100).

        Returns:
            List of project dictionaries with keys:
                - id: Project ID
                - name: Project name
                - http_url_to_repo: HTTPS clone URL
                - default_branch: Default branch name
                - description: Project description

        Raises:
            VectorStoreException: If API call fails or times out.
        """
        projects: List[Dict[str, Any]] = []
        page = 1

        try:
            while True:
                logger.debug(
                    "Fetching group %d projects (page %d, per_page %d)",
                    group_id,
                    page,
                    per_page,
                )

                response = await self.client.get(
                    f"/api/v4/groups/{group_id}/projects",
                    params={
                        "per_page": per_page,
                        "page": page,
                        "simple": True,  # Simplified response for performance
                        "order_by": "name",
                        "sort": "asc",
                    },
                )

                response.raise_for_status()
                page_projects = response.json()

                if not page_projects:
                    # No more projects, pagination complete
                    break

                projects.extend(page_projects)
                logger.debug("Fetched %d projects from page %d", len(page_projects), page)

                # GitLab returns empty array when no more pages
                if len(page_projects) < per_page:
                    break

                page += 1

            logger.info(
                "Successfully fetched %d projects from group %d",
                len(projects),
                group_id,
            )

            return projects

        except httpx.TimeoutException as e:
            logger.error("Timeout fetching GitLab group projects: %s", str(e))
            raise VectorStoreException(
                message="Timeout while fetching GitLab projects. VPN may be unstable.",
                details={"group_id": group_id, "error": str(e)},
            ) from e

        except httpx.HTTPStatusError as e:
            logger.error("HTTP error fetching GitLab projects: %s", str(e))
            raise VectorStoreException(
                message=f"GitLab API error: {e.response.status_code}",
                details={
                    "group_id": group_id,
                    "status_code": e.response.status_code,
                    "error": str(e),
                },
            ) from e

        except Exception as e:
            logger.error("Unexpected error fetching GitLab projects: %s", str(e))
            raise VectorStoreException(
                message="Failed to fetch GitLab group projects",
                details={"group_id": group_id, "error": str(e)},
            ) from e

    @staticmethod
    def prepare_clone_url(http_url: str, token: str) -> str:
        """
        Inject OAuth2 token into HTTPS clone URL.

        Transforms GitLab clone URL to include authentication token
        for cloning private repositories without interactive prompts.

        Args:
            http_url: Original HTTPS clone URL
                     (e.g., "https://gitlab.com/group/repo.git")
            token: GitLab personal access token

        Returns:
            Authenticated clone URL
            (e.g., "https://oauth2:TOKEN@gitlab.com/group/repo.git")

        Example:
            >>> prepare_clone_url(
            ...     "https://gitlab.company.com/team/project.git",
            ...     "glpat-abc123"
            ... )
            'https://oauth2:glpat-abc123@gitlab.company.com/team/project.git'
        """
        # Parse URL components
        parsed = urlparse(http_url)

        # URL-encode token to handle special characters
        encoded_token = quote(token, safe="")

        # Reconstruct URL with oauth2:token@ prefix
        # Format: https://oauth2:TOKEN@host/path
        new_netloc = f"oauth2:{encoded_token}@{parsed.hostname}"
        if parsed.port:
            new_netloc += f":{parsed.port}"

        authenticated_url = urlunparse(
            (
                parsed.scheme,
                new_netloc,
                parsed.path,
                parsed.params,
                parsed.query,
                parsed.fragment,
            )
        )

        logger.debug("Prepared authenticated clone URL for: %s", parsed.path)
        return authenticated_url


# ==================================
# Dependency Injection
# ==================================

_gitlab_service: Optional[GitLabService] = None


async def get_gitlab_service() -> GitLabService:
    """
    Get the global GitLabService instance.

    This function is used for FastAPI dependency injection.

    Returns:
        GitLabService: The global GitLab service instance.

    Raises:
        VectorStoreException: If service is not initialized.
    """
    global _gitlab_service

    if _gitlab_service is None:
        _gitlab_service = GitLabService()
        await _gitlab_service.connect()

    return _gitlab_service


async def init_gitlab_service(settings: Optional[Settings] = None) -> GitLabService:
    """
    Initialize the global GitLabService instance.

    Should be called during application startup.

    Args:
        settings: Optional Settings instance.

    Returns:
        GitLabService: The initialized GitLab service.
    """
    global _gitlab_service

    _gitlab_service = GitLabService(settings=settings)
    await _gitlab_service.connect()

    return _gitlab_service


async def shutdown_gitlab_service() -> None:
    """
    Shutdown the global GitLabService instance.

    Should be called during application shutdown.
    """
    global _gitlab_service

    if _gitlab_service is not None:
        await _gitlab_service.disconnect()
        _gitlab_service = None
