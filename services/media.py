import json
import subprocess
from pathlib import Path
from core.config import get_settings
from core.errors import SiftError

def probe_media(path: Path) -> dict:
    settings = get_settings()
    command = [
        settings.ffprobe_binary,
        "-v",
        "error",
        "-show_entries",
        "format=duration,size:stream=codec_type",
        "-of",
        "json",
        str(path),
    ]

    try:
        result = subprocess.run(command,capture_output=True,text=True,check=False,timeout=120)
    except subprocess.TimeoutExpired as exc:
        raise SiftError(
            code="MEDIA_PROCESSING_TIMEOUT",
            message="Media processing took too long",
            status_code=422
        ) from exc
    except FileNotFoundError as exc:
        raise SiftError(
            code="FFPROBE_NOT_AVAILABLE",
            message="FFprobe is not installed or is not available on PATH",
            status_code=500
        )  
      
    if result.returncode != 0:
        raise SiftError(
            code="MEDIA_INVALID",
            message="The uploaded media could not be decoded",
            status_code=422
        )

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SiftError(
            code="MEDIA_INVALID",
            message="The media metadata could not be read.",
            status_code=422,
            ) from exc

def validate_media(*,path: Path,expected_type: str,max_size_mb: int,max_duration_minutes: int) -> None:
    max_size_bytes = max_size_mb * 1024 * 1024

    if path.stat().st_size > max_size_bytes:
        raise SiftError(
            code="MEDIA_TOO_LARGE",
            message=f"The file exceeds the {max_size_mb} MB limit",
            status_code=413
        )

    metadata = probe_media(path)
    streams = metadata.get("streams",[])
    stream_types = {stream.get("codec_type") for stream in streams}

    if "audio" not in stream_types:
        raise SiftError(
            code="AUDIO_STREAM_MISSING",
            message="The media does not contain a readable audio stream",
            status_code=422,
        )

    if expected_type == "video" and "video" not in stream_types:
        raise SiftError(
            code="VIDEO_STREAM_MISSING",
            message="The uploaded file is not a valid video",
            status_code=422
        )

    try:
        duration = float(metadata.get("format", {}).get("duration") or 0)
    except (TypeError, ValueError) as exc:
        raise SiftError(
            code="MEDIA_DURATION_INVALID",
            message="The media duration could not be determined.",
            status_code=422,
            ) from exc
    max_duration_seconds = max_duration_minutes * 60

    if duration <= 0:
        raise SiftError(
            code="MEDIA_DURATION_INVALID",
            message="The media duration could not be determined",
            status_code=422
        )

    if duration > max_duration_seconds:
        raise SiftError(
            code="MEDIA_DURATION_EXCEEDED",
            message=f"The media exceeds the {max_duration_minutes}- minute duration limit",
            status_code=422
        )

def prepare_audio(input_path: Path, output_path: Path) -> None:
    settings = get_settings()
    command = [
        settings.ffmpeg_binary,
        "-y",
        "-i",
        str(input_path),
        "-map",
        "0:a:0",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    
    try:
        result = subprocess.run(command,capture_output=True,text=True,check=False,)
    except FileNotFoundError as exc:
        raise SiftError(
            code="FFMPEG_NOT_AVAILABLE",
            message="FFmpeg is not installed or is not available",
            status_code=500,
    ) from exc

    if result.returncode != 0 or not output_path.exists():
        raise SiftError(
            code="AUDIO_PREPARATION_FAILED",
            message="Audio could not be prepared for transcription",
            status_code=422
        )

    max_asr_bytes = settings.asr_max_file_size_mb * 1024 * 1024

    if output_path.stat().st_size > max_asr_bytes:
        raise SiftError(
            code="ASR_FILE_TOO_LARGE",
            message=f"The prepared audio exceeds the transcription size limit of {settings.asr_max_file_size_mb} MB",
            status_code=413
        )