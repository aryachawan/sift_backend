from pathlib import Path
from typing import Any,Annotated
from tempfile import TemporaryDirectory
from fastapi import APIRouter,File,Form,Response,UploadFile
from core.config import get_settings
from core.errors import SiftError
from repositories.submissions import SubmissionRepository
from schemas.common import InputType,SubmissionStatus,Mode
from schemas.submissions import SubmissionResponse,TextSubmissionRequest,VideoUrlSubmissionRequest
from services.downloader import download_video
from services.hashing import sha256_file,sha256text
from services.media import prepare_audio,validate_media
from services.transcription import transcribe_audio
from services.url_validation import validate_video_url
from starlette.concurrency import run_in_threadpool
from services.uploads import AUDIO_EXTENSIONS,VIDEO_EXTENSIONS,save_upload

import logging
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/submissions",tags=["submissions"])
repository = SubmissionRepository()

def response_from_record(record: dict[str,Any],*,cache_hit:bool) -> SubmissionResponse:
    return  SubmissionResponse(
        id = record["id"],
        input_type = record["input_type"],
        mode = record["mode"],
        status = record["status"],
        raw_text = record["raw_text"],
        cache_hit=cache_hit
    )

def mark_submission_failed(submission_id:str,exc:Exception) -> None:
    if isinstance(exc,SiftError):
        error_code = exc.code
        error_message = exc.message
    else:
        error_code = "PROCESSING_FAILED"
        error_message = "The submission could not be processed"

    try:
        repository.mark_failed(
            submission_id,
            error_code=error_code,
            error_message=error_message
        )
    except Exception:
        logger.exception(
            "Could not persist failed submission state",
            extra={"submission_id":submission_id}
        )

def prepare_submission(*,lookup_column:str,lookup_value: str,input_type: InputType,mode: Mode,extra_data: dict[str,Any]) -> tuple[dict[str,Any],bool]:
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
        "pipeline_version":settings.pipeline_version,
        "error_code":None,
        "error_message":None
    }

    if existing:
        return repository.update(existing["id"],payload),False

    return repository.create(payload),False

async def process_uploaded_media(*,upload: UploadFile,mode: Mode,input_type: InputType,expected_type: str,allowed_extensions: set[str],max_size_mb: int,max_duration_minutes:int) -> tuple[dict[str,Any],bool]:
    settings = get_settings()
    settings.temp_media_dir.mkdir(parents=True,exist_ok=True)

    with TemporaryDirectory(dir=settings.temp_media_dir) as temp_dir:
        directory = Path(temp_dir)
        source_path,content_hash = await save_upload(
            upload=upload,
            target_directory=directory,
            allowed_extensions=allowed_extensions,
            max_size_mb=max_size_mb
        )

        record,cache_hit = prepare_submission(
            lookup_column="content_hash",
            lookup_value=content_hash,
            input_type=input_type,
            mode=mode,
            extra_data={"content_hash":content_hash}
        )

        if cache_hit:
            return record,True

        try:
            await run_in_threadpool(
                validate_media,
                path=source_path,
                expected_type=expected_type,
                max_size_mb=max_size_mb,
                max_duration_minutes=max_duration_minutes
            )
            prepared_audio_path = directory / "prepared.wav"

            await run_in_threadpool(
                prepare_audio,
                source_path,
                prepared_audio_path
            )

            transcript = await run_in_threadpool(
                transcribe_audio,
                prepared_audio_path,
            )

            record = repository.update(
                record["id"],
                {
                    "raw_text":transcript,
                    "status":SubmissionStatus.PROCESSING.value
                }
            )
            return record,False
        except Exception as exc:
            mark_submission_failed(record["id"],exc)
            raise

@router.post("/text",response_model=SubmissionResponse,status_code=201)
async def submit_text(payload: TextSubmissionRequest,response: Response) -> SubmissionResponse:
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
        mode=payload.mode,
        extra_data={
            "text_hash":text_hash,
            "raw_text":payload.text,
        },
    )

    if cache_hit:
        response.status_code=200

    return response_from_record(record,cache_hit=cache_hit)

@router.post("/audio",response_model=SubmissionResponse,status_code=201)
async def submit_audio(
    mode: Annotated[Mode,Form(...)],
    file: Annotated[UploadFile,File(...)],
    response: Response
) -> SubmissionResponse:
    settings = get_settings()
    record,cache_hit = await process_uploaded_media(
        upload=file,
        mode=mode,
        input_type=InputType.AUDIO,
        expected_type="audio",
        allowed_extensions=AUDIO_EXTENSIONS,
        max_size_mb=settings.max_audio_size_mb,
        max_duration_minutes=settings.max_audio_duration_minutes
    )
    if cache_hit:
        response.status_code = 200
    return response_from_record(record,cache_hit=cache_hit)

@router.post("/video-file",response_model=SubmissionResponse,status_code=201)
async def submit_video_file(
    mode: Annotated[Mode,Form(...)],
    file: Annotated[UploadFile,File(...)],
    response: Response,
) -> SubmissionResponse:
    settings = get_settings()
    record,cache_hit = await process_uploaded_media(
        upload = file,
        mode = mode,
        input_type = InputType.VIDEO_FILE,
        expected_type = "video",
        allowed_extensions = VIDEO_EXTENSIONS,
        max_size_mb = settings.max_video_size_mb,
        max_duration_minutes = settings.max_video_duration_minutes
    )
    if cache_hit:
        response.status_code = 200
    return response_from_record(record,cache_hit=cache_hit)

@router.post("/video-url",response_model=SubmissionResponse,status_code=201)
async def submit_video_url(payload: VideoUrlSubmissionRequest,response: Response) -> SubmissionResponse:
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
        response.status_code = 200
        return response_from_record(record,cache_hit=True)

    settings.temp_media_dir.mkdir(parents=True,exist_ok=True)
    try:
        with TemporaryDirectory(dir=settings.temp_media_dir) as temp_dir:
            directory = Path(temp_dir)
            video_path = await run_in_threadpool(
                download_video,
                url,
                directory,
            )

            await run_in_threadpool(
                validate_media,
                path=video_path,
                expected_type="video",
                max_size_mb=settings.max_video_size_mb,
                max_duration_minutes=settings.max_video_duration_minutes
            )

            audio_path = directory / "prepared.wav"

            await run_in_threadpool(
                prepare_audio,
                video_path,
                audio_path
            )
            transcript = await run_in_threadpool(
                transcribe_audio,
                audio_path,
            )

            record = repository.update(
                record["id"],
                {
                    "raw_text":transcript,
                    "status":SubmissionStatus.PROCESSING.value,
                }
            )

    except Exception as exc:
        mark_submission_failed(record["id"],exc)
        raise

    return response_from_record(record,cache_hit=False)

