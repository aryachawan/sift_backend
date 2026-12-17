from pathlib import Path
from typing import Any
from tempfile import TemporaryDirectory
from fastapi import APIRouter
from core.config import get_settings
from core.errors import SiftError
from repositories.submissions import SubmissionRepository
from schemas.common import InputType,SubmissionStatus
from schemas.submissions import SubmissionResponse,TextSubmissionRequest,VideoUrlSubmissionRequest
from services.downloader import download_video
from services.hashing import sha256_file,sha256text
from services.media import prepare_audio,validate_media
from services.transcription import transcribe_audio
from services.url_validation import validate_video_url

router = APIRouter(prefix="/submissions",tags=["submissions"])
repository = SubmissionRepository()

def response_from_record(record: dict,*,cache_hit:bool) -> SubmissionResponse:
    return  SubmissionResponse(
        id = record["id"],
        input_type = record["input_type"],
        mode = record["mode"],
        status = record["status"],
        raw_text = record["raw_text"],
        cache_hit=cache_hit
    )

def prepare_submission(*,lookup_column:str,lookup_value: str,input_type: InputType,mode: str,extra_data: dict) -> tuple[dict[str,Any],bool]:
    settings = get_settings()
    existing = repository.find_by(lookup_column,lookup_value,mode)

    if(existing and existing["status"] == SubmissionStatus.DONE.value and existing.get("pipeline_version") == settings.pipeline_version):
        return existing,True

    if existing and existing["status"] in {SubmissionStatus.PENDING.value,SubmissionStatus.PROCESSING.value,SubmissionStatus.CLAIMS_READY.value,SubmissionStatus.VERIFYING.value}:
        raise SiftError(
            code="SUBMISSION_IN_PROGRESS",
            message="This submission is already being processed",
            status_code=409,
            details={"submission_id":existing["id"]}
        )

    payload = {
        **extra_data,
        "input_type":input_type.value,
        "mode":mode,
        "status":SubmissionStatus.PROCESSING.value,
        "pipeline_version":settings.pipeline_version
    }

    if existing:
        return repository.update(existing["id"],payload),False

    return repository.create(payload),False

@router.post("/text",response_model=SubmissionResponse,status_code=201)
async def submit_text(payload: TextSubmissionRequest) -> SubmissionResponse:
    if not payload.text.strip():
        raise SiftError(
            code="TEXT_EMPTY",
            message="Text cannot be empty",
            status_code=422
        )

    text_hash = sha256text(payload.text)
    record,cache_hit = prepare_submission(
        lookup_column="text_hash",
        lookup_value=text_hash,
        input_type=InputType.TEXT,
        mode=payload.mode.value,
        extra_data={
            "text_hash":text_hash,
            "raw_text":payload.text,
        },
    )
    return response_from_record(record,cache_hit=cache_hit)

@router.post("/video-url",response_model=SubmissionResponse,status_code=201)
async def submit_video_url(payload: VideoUrlSubmissionRequest) -> SubmissionResponse:
    url = validate_video_url(payload.url)
    settings = get_settings()
    record,cache_hit = prepare_submission(
        lookup_column="raw_url",
        lookup_value=url,
        input_type=InputType.VIDEO_URL,
        mode=payload.mode.value,
        extra_data={
            "raw_url":url
        }
    )

    if cache_hit:
        return response_from_record(record,cache_hit=True)

    settings.temp_media_dir.mkdir(parents=True,exist_ok=True)
    try:
        with TemporaryDirectory(dir=settings.temp_media_dir) as temp_dir:
            directory = Path(temp_dir)
            video_path = download_video(url,directory)

            validate_media(
                path=video_path,
                expected_type="video",
                max_size_mb=settings.max_video_size_mb,
                max_duration_minutes=settings.max_video_duration_minutes
            )

            audio_path = directory / "prepared.wav"
            prepare_audio(video_path,audio_path)
            transcript = transcribe_audio(audio_path)
            content_hash = sha256_file(video_path)

            record = repository.update(
                record["id"],
                {
                    "raw_text":transcript,
                    "status":SubmissionStatus.PROCESSING.value,
                }
            )
    except Exception:
        repository.mark_failed(record["id"])
        raise

    return response_from_record(record,cache_hit=False)

