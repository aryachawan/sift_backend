import hashlib
from pathlib import Path
from fastapi import UploadFile
from core.errors import SiftError

CHUNK_SIZE = 1024 * 1024  # 1 MB

AUDIO_EXTENSIONS = {
    ".mp3",
    ".wav",
    ".m4a",
    ".aac",
    ".ogg",
    ".flac",
}

VIDEO_EXTENSIONS = {
    ".mp4",
}


async def save_upload(
    *,
    upload: UploadFile,
    target_directory: Path,
    allowed_extensions: set[str],
    max_size_mb: int,
) -> tuple[Path, str]:
    filename = upload.filename or ""
    suffix = Path(filename).suffix.lower()

    try:
        if suffix not in allowed_extensions:
            supported = ", ".join(sorted(allowed_extensions))
            raise SiftError(
                code="FILE_TYPE_UNSUPPORTED",
                message=f"Unsupported file type. Supported types: {supported}.",
                status_code=422,
            )

        target_path = target_directory / f"source{suffix}"
        max_size_bytes = max_size_mb * 1024 * 1024
        total_bytes = 0
        digest = hashlib.sha256()

        with target_path.open("wb") as destination:
            while chunk := await upload.read(CHUNK_SIZE):
                total_bytes += len(chunk)

                if total_bytes > max_size_bytes:
                    destination.close()
                    target_path.unlink(missing_ok=True)

                    raise SiftError(
                        code="MEDIA_TOO_LARGE",
                        message=f"The file exceeds the {max_size_mb} MB limit.",
                        status_code=413,
                    )

                digest.update(chunk)
                destination.write(chunk)

        if total_bytes == 0:
            target_path.unlink(missing_ok=True)

            raise SiftError(
                code="FILE_EMPTY",
                message="The uploaded file is empty.",
                status_code=422,
            )

        return target_path, digest.hexdigest()

    finally:
        await upload.close()