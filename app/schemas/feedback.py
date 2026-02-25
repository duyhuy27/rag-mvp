"""
Feedback Schemas Module.

Pydantic models for feedback endpoint request/response validation.
"""

from pydantic import BaseModel, Field


class FeedbackRequest(BaseModel):
    """
    Request model for submitting human corrections.

    Attributes:
        query: The original query that was answered incorrectly.
        correction: Human-provided correct answer or explanation.
        project_tag: Project scope (MANDATORY - per-project feedback).
    """

    query: str = Field(
        ...,
        min_length=1,
        max_length=4096,
        description="The original user query that was answered incorrectly",
        json_schema_extra={"example": "What is the WiFi timeout?"},
    )
    correction: str = Field(
        ...,
        min_length=1,
        max_length=8192,
        description="Human-provided correct answer or explanation",
        json_schema_extra={
            "example": "The WiFi timeout is 60 seconds, configured in wifi_config.dart line 42"
        },
    )
    project_tag: str = Field(
        ...,
        min_length=1,
        max_length=256,
        description="Project identifier for scoped feedback (MANDATORY)",
        json_schema_extra={"example": "FlutterApp"},
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "query": "What is the WiFi timeout?",
                    "correction": "The WiFi timeout is 60 seconds, configured in wifi_config.dart line 42",
                    "project_tag": "FlutterApp",
                }
            ]
        }
    }


class FeedbackResponse(BaseModel):
    """
    Response model for feedback submission.

    Attributes:
        feedback_id: Unique identifier for the stored feedback.
        message: Confirmation message.
        project_tag: Project scope of the feedback.
    """

    feedback_id: str = Field(
        ...,
        description="Unique identifier for the stored feedback",
    )
    message: str = Field(
        ...,
        description="Confirmation message",
        json_schema_extra={"example": "Feedback stored successfully. Team Brain will learn from this."},
    )
    project_tag: str = Field(
        ...,
        description="Project scope of the feedback",
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "feedback_id": "fb_1234567890abcdef",
                    "message": "Feedback stored successfully. Team Brain will learn from this.",
                    "project_tag": "FlutterApp",
                }
            ]
        }
    }
