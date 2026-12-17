from pathlib import Path
from groq import Groq
from core.config import get_settings
from core.errors import SiftError

def transcribe_audio(audio_path: Path) -> str:
    settings = get_settings()

    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY not configured")

    client = Groq(api_key=settings.groq_api_key)
    try:
        with audio_path.open("rb") as audio_file:
            result = client.audio.transcriptions.create(
                file=(audio_path.name,audio_file.read()),
                model=settings.whisper_model,
                response_format="json"
            )
    except Exception as exc:
        raise SiftError(
            code="TRANSCRIPTION_FAILED",
            message="Audio transcription could not be completed",
            status_code=502,
        ) from exc

    transcript = result.text.strip()
    if not transcript:
        raise SiftError(
            code="TRANSCRIPT_EMPTY",
            message="No speech could be extracted from submitted media",
            status_code=422
        )
    return transcript