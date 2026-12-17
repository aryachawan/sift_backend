from urllib.parse import urlparse
from core.errors import SiftError

SUPPORTED_VIDEO_HOSTS = {
    "youtube.com",
    "youtu.be",
    "instagram.com",
    "facebook.com",
    "fb.watch",
}

def validate_video_url(raw_url: str) -> str:
    value = raw_url.strip()
    parsed = urlparse(value)
    if parsed.scheme not in {"http","https"}:
        raise SiftError(
            code="URL_SCHEME_UNSUPPORTED",
            message="Only HTTP and HTTPS video urls are supported",
            status_code=422,
        )
    hostname = (parsed.hostname or "").lower()

    if not hostname:
        raise SiftError(
            code="URL_INVALID",
            message="The video URL is malformed",
            status_code=422
        )

    is_supported = any(
        hostname == domain or hostname.endswith(f".{domain}")
        for domain in SUPPORTED_VIDEO_HOSTS
    )

    if not is_supported:
        raise SiftError(
            code="URL_PLATFORM_UNSUPPORTED",
            message="Only Youtube, Instagram and Facebook video URLs are supported",
            status_code=422
        )

    return value