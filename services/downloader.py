from pathlib import Path
import yt_dlp
from core.errors import SiftError
from core.config import get_settings
import logging
logger = logging.getLogger(__name__)

def download_video(url: str,target_directory: Path) -> Path:
    settings = get_settings()
    target_directory.mkdir(parents=True,exist_ok=True)
    final_video_path = target_directory / "source.mp4"
    options = {
        "outtmpl": str(target_directory / "source.%(ext)s"),
        "format": "bv*+ba/b",
        "merge_output_format": "mp4",
        "ffmpeg_location": settings.ffmpeg_binary,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
        "max_filesize": settings.max_video_size_mb * 1024 * 1024,
    }
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            downloader.extract_info(url,download=True)
    except Exception as exc:
        logger.exception("yt-dlp download failed for submitted URL")
        raise SiftError(
            code="VIDEO_DOWNLOAD_FAILED",
            message="The video could not be downloaded. It may be private, restricted, unavailable or unsupported",
            status_code=422
        ) from exc

    if final_video_path.exists() and final_video_path.is_file():
        return final_video_path

    produced_files = [
        path.name
        for path in target_directory.iterdir()
        if path.is_file()
    ]

    logger.error(
        "yt-dlp did not produce the merged output file. Files produced: %s",
        produced_files,
    )

    raise SiftError(
        code="VIDEO_MERGE_FAILED",
        message=(
            "The video and audio streams could not be merged into a usable file."
        ),
        status_code=422,
    )