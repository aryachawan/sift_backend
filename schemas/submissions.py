from uuid import UUID
from pydantic import BaseModel,Field
from schemas.common import InputType,Mode,SubmissionStatus

class TextSubmissionRequest(BaseModel):
    text: str = Field(min_length=10,max_length=100_000)
    mode: Mode

class VideoUrlSubmissionRequest(BaseModel):
    url: str = Field(min_length=10,max_length=2_0000)
    mode: Mode

class SubmissionResponse(BaseModel):
    id: UUID
    input_type: InputType
    mode: Mode
    status: SubmissionStatus
    raw_text: str | None = None
    cache_hit: bool = False