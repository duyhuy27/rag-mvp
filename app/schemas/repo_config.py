"""
Repo Config Schemas Module (Phase 3.6).

Pydantic models for multi-repository configuration and categorization.
Enables ingesting multiple repos (Main App + Dependencies) into a single vector collection.
"""

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class RepoCategory(str, Enum):
    """
    Repository categorization for filtering and semantic search.
    
    Values:
        MAIN: Primary application code (e.g., Flutter app, mobile UI).
        DEPENDENCY: External SDKs or libraries (e.g., Payment SDK, Analytics).
        INTERNAL_LIB: Internal shared libraries (e.g., common utilities).
    """
    
    MAIN = "main"
    DEPENDENCY = "dependency"
    INTERNAL_LIB = "internal_lib"


class RepoConfig(BaseModel):
    """
    Configuration for a single repository ingestion.
    
    Used by Multi-Repo Orchestrator to define which repos to ingest
    and how to categorize them for later retrieval.
    
    Attributes:
        url: Repository URL (HTTPS or SSH format).
        branch: Branch to ingest (default: "main").
        category: Repository categorization (default: MAIN).
        clone_url: Optional authenticated clone URL (GitLab Enterprise with OAuth2 token).
        context_description: Optional metadata for semantic search context.
    
    Examples:
        Main app:
            RepoConfig(
                url="https://gitlab.com/enterprise/mobile-app.git",
                branch="develop",
                category=RepoCategory.MAIN,
            )
        
        Dependency SDK:
            RepoConfig(
                url="https://gitlab.com/enterprise/payment-sdk.git",
                branch="main",
                category=RepoCategory.DEPENDENCY,
                context_description="Payment gateway integration SDK",
            )
    """
    
    url: str = Field(
        ...,
        description="Repository URL (HTTPS or SSH)",
        examples=[
            "https://gitlab.com/enterprise/mobile-app.git",
            "git@github.com:user/sdk-library.git",
        ],
    )
    branch: str = Field(
        default="main",
        description="Branch to ingest",
        examples=["main", "develop", "master"],
    )
    category: RepoCategory = Field(
        default=RepoCategory.MAIN,
        description="Repository categorization for filtering",
    )
    clone_url: Optional[str] = Field(
        default=None,
        description="Optional authenticated clone URL (GitLab Enterprise with OAuth2 token)",
        examples=["https://oauth2:TOKEN@gitlab.com/enterprise/mobile-app.git"],
    )
    context_description: Optional[str] = Field(
        default=None,
        description="Optional context metadata for semantic search",
        examples=["Payment module with Stripe integration", "Camera SDK for iOS/Android"],
    )
    project_tag: Optional[str] = Field(
        default=None,
        description="Phase 3.7.3: Explicit project tag override (bypasses auto-discovery)",
        examples=["smarthome_v2", "super_app", "payment_gateway"],
    )
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "url": "https://gitlab.com/enterprise/mobile-app.git",
                    "branch": "develop",
                    "category": "main",
                    "clone_url": None,
                    "context_description": "Flutter mobile banking application",
                },
                {
                    "url": "https://github.com/user/payment-sdk.git",
                    "branch": "main",
                    "category": "dependency",
                    "clone_url": None,
                    "context_description": "Payment gateway SDK with Visa/Mastercard support",
                },
            ]
        }
    }
