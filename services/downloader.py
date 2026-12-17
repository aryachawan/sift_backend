from pathlib import Path
import yt_dlp
from core.errors import SiftError
from core.config import get_settings

def download_video(url: str,target_directory: Path) -> Path:
    output_template = str(target_directory/"source.%(ext)s")
    settings = get_settings()
    options = {
        "outtmpl": output_template,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "restrictfilenames": True,
        "max_filesize": settings.max_video_size_mb * 1024 * 1024
    }
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            downloader.download([url])
    except Exception as exc:
        raise SiftError(
            code="VIDEO_DOWNLOAD_FAILED",
            message="The video could not be downloaded. It may be private, restricted, unavailable or unsupported",
            status_code=422
        ) from exc

    downloaded_files = [
        path
        for path in target_directory.iterdir()
        if path.is_file() and path.stem == "source"
    ]

    if len(downloaded_files) != 1:
        raise SiftError(
            code="VIDEO_DOWNLOAD_FAILED",
            message="The downloaded video file could not be located",
            status_code=422
        )
    return downloaded_files[0]