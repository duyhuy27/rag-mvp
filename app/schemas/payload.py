"""
Payload Schemas Module.

Pydantic models for rich metadata stored in Qdrant vector payloads.
Supports enterprise-grade context tracking with Jira integration readiness.
"""

from typing import List, Optional

from pydantic import BaseModel, Field


class RichChunkMetadata(BaseModel):
    """
    Enterprise-grade metadata schema for Qdrant vector payloads.
    
    Designed for Phase 3.5+ Local-First Git Intelligence with Phase 3.6
    Multi-Repo Infrastructure support and Phase 4 Jira integration readiness.
    All metadata is extracted from local git history without external API dependencies.
    
    Attributes:
        file_path: Relative path to source file (e.g., "lib/auth/login.dart").
        repo_name: Repository name extracted from URL.
        commit_hash: Latest commit hash that touched this file chunk.
        
        repo_url: (Phase 3.6) Full repository URL for multi-repo disambiguation.
            Optional for backward compatibility with data ingested before Phase 3.6.
            New ingestions MUST provide this field (enforced in GitIngestor).
        repo_category: (Phase 3.6) Repository categorization for filtering.
            Values: "main" (primary app), "dependency" (SDKs), "internal_lib".
        
        ticket_ids: Extracted ticket IDs from commit messages (e.g., ["M2M-123", "PROJ-99"]).
        commit_messages: All commit messages that modified this file.
        intent_summary: Formatted context string for semantic search.
            Format: "Context: [TICKET-ID] message; [TICKET-ID2] message2"
        
        jira_title: (Phase 4) JIRA ticket title from API.
        jira_description: (Phase 4) JIRA ticket description.
        qc_comments: (Phase 4) QC tester comments from JIRA.
        bug_priority: (Phase 4) Bug severity level (Critical, High, Medium, Low).
    """
    
    # === Core Identity ===
    file_path: str = Field(
        ...,
        description="Relative path to source file",
        examples=["lib/auth/login.dart", "src/payment/processor.py"],
    )
    repo_name: str = Field(
        ...,
        description="Repository name",
        examples=["camera-module-flutter", "payment-backend"],
    )
    commit_hash: str = Field(
        ...,
        description="Latest commit hash that touched this file",
        min_length=7,
        max_length=40,
        examples=["a1b2c3d", "a1b2c3d4e5f67890abcdef1234567890abcdef12"],
    )
    
    # === Phase 3.6: Multi-Repo Infrastructure ===
    repo_url: Optional[str] = Field(
        default=None,
        description="Full repository URL to disambiguate across repos (Phase 3.6+)",
        examples=[
            "https://gitlab.com/enterprise/mobile-app.git",
            "https://github.com/user/sdk-library.git",
        ],
    )
    repo_category: str = Field(
        default="main",
        description="Repository category: main | dependency | internal_lib",
        examples=["main", "dependency", "internal_lib"],
    )
    
    # === Phase 3.6.1: Context Enrichment ===
    repo_description: Optional[str] = Field(
        default=None,
        description="Repository context description (e.g., Payment SDK, Core IoT Library)",
        examples=[
            "Payment gateway SDK for VNPT Pay",
            "Core IoT library for device management",
        ],
    )
    
    # === Phase 3.7.2a: Project Governance Layer ===
    project_tag: Optional[str] = Field(
        default=None,
        description=(
            "Project Identifier (Namespace). Links this chunk to a Project Context. "
            "Enables filtering by project in hybrid search and AI context assembly."
        ),
        examples=["smarthome_v2", "payment_gateway", "iot_core"],
    )
    
    # === Phase 3.8: Code Structure & Bridge Intelligence ===
    bridge_keys: List[str] = Field(
        default_factory=list,
        description=(
            "MethodChannel method names for Flutter ↔ Native tracing. "
            "Dart: outgoing invokeMethod calls. Kotlin/Swift: incoming handlers."
        ),
        examples=[["native_start_cam", "turn_off_flash"], ["getUserProfile"]],
    )
    imported_modules: List[str] = Field(
        default_factory=list,
        description=(
            "Imported package names (system imports filtered). "
            "Enables dependency tracing between repositories."
        ),
        examples=[["vnpt_camera_sdk", "payment_core"], ["dio", "get"]],
    )
    defined_symbols: List[str] = Field(
        default_factory=list,
        description=(
            "Class and function names defined in this chunk. "
            "Enables symbol lookup across codebase."
        ),
        examples=[["CameraManager", "startPreview"], ["PaymentController"]],
    )
    
    # === Intelligence Layer (Local Git Extraction) ===
    ticket_ids: List[str] = Field(
        default_factory=list,
        description="Extracted ticket IDs from commit messages",
        examples=[["M2M-123", "PROJ-99"], ["CAMERA-101"]],
    )
    commit_messages: List[str] = Field(
        default_factory=list,
        description="All commit messages that modified this file",
        examples=[
            ["fix null pointer exception", "refactor authentication logic"],
            ["implement camera preview feature"],
        ],
    )
    intent_summary: str = Field(
        default="",
        description="Formatted context for semantic search (semicolon-separated)",
        examples=[
            "Context: [M2M-123] fix null pointer; [PROJ-99] refactor auth",
            "Context: [CAMERA-101] implement preview",
        ],
    )
    
    # === Future Layer (Phase 4 - Jira Integration Placeholders) ===
    jira_title: Optional[str] = Field(
        default=None,
        description="(Phase 4) JIRA ticket title",
        examples=["Fix login crash on iOS 14", "Implement payment gateway"],
    )
    jira_description: Optional[str] = Field(
        default=None,
        description="(Phase 4) JIRA ticket description",
    )
    qc_comments: List[str] = Field(
        default_factory=list,
        description="(Phase 4) QC tester comments from JIRA",
        examples=[["Reopen: Failed on iOS", "Verified on Android"]],
    )
    bug_priority: Optional[str] = Field(
        default=None,
        description="(Phase 4) Bug severity level",
        examples=["Critical", "High", "Medium", "Low"],
    )
    
    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "file_path": "lib/auth/login_controller.dart",
                    "repo_name": "mobile-app",
                    "commit_hash": "a1b2c3d4e5f6",
                    "repo_url": "https://gitlab.com/enterprise/mobile-app.git",
                    "repo_category": "main",
                    "ticket_ids": ["M2M-123", "M2M-124"],
                    "commit_messages": [
                        "fix null pointer in login",
                        "update login UI",
                    ],
                    "intent_summary": "Context: [M2M-123] fix null pointer; [M2M-124] update UI",
                    "jira_title": None,
                    "jira_description": None,
                    "qc_comments": [],
                    "bug_priority": None,
                }
            ]
        }
    }
