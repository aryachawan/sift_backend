from enum import StrEnum
from typing import Any
from pydantic import BaseModel,Field

class Mode(StrEnum):
    GENERAL = "general"
    MEDICAL = "medical"

class InputType(StrEnum):
    TEXT = "text"
    AUDIO = "audio"
    VIDEO = "video"
    URL = "url"

class SubmissionStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    CLAIMS_READY =  "claims_ready"
    VERIFYING = "verifying"
    DONE = "done"
    FAILED = "failed"

class ErrorResponse(BaseModel):
    code: str = Field(examples=["TEXT_EMPTY"])
    message: str = Field(examples=["Text content cannot be empty"])
    details: dict[str,Any] | None = None

class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "sift-api"