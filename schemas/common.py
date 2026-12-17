from enum import StrEnum
from typing import Any
from pydantic import BaseModel

class Mode(StrEnum):
    GENERAL = "general"
    MEDICAL = "medical"

class InputType(StrEnum):
    TEXT = "text"
    AUDIO = "audio"
    VIDEO_URL = "video_url"
    VIDEO_FILE = "video_file"

class SubmissionStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    CLAIMS_READY =  "claims_ready"
    VERIFYING = "verifying"
    DONE = "done"
    FAILED = "failed"

class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict[str,Any] | None = None

class HealthResponse(BaseModel):
    status: str = "ok"
    service: str = "sift-api"