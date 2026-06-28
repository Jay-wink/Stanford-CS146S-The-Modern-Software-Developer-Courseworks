from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


BODY_LIMIT = 2_000


def truncate_body(value: str | None, limit: int = BODY_LIMIT) -> str | None:
    if value is None:
        return None
    if len(value) <= limit:
        return value
    return f"{value[:limit]}..."


class IssueSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    number: int
    title: str
    state: str
    url: str
    html_url: str
    author: str | None = None
    labels: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    comments_count: int = 0
    body: str | None = None

    @field_validator("body")
    @classmethod
    def truncate_issue_body(cls, value: str | None) -> str | None:
        return truncate_body(value)


class IssueComment(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    author: str | None = None
    body: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    html_url: str | None = None

    @field_validator("body")
    @classmethod
    def truncate_comment_body(cls, value: str | None) -> str | None:
        return truncate_body(value)


class IssueDetails(IssueSummary):
    comments: list[IssueComment] = Field(default_factory=list)


class ToolError(BaseModel):
    error: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
