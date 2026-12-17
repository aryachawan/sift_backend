from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel,Field,field_validator
import os

load_dotenv()

# my project settings
class Settings(BaseModel):
    app_name: str = "Sift API"
    app_env: str = Field(default_factory=lambda: os.getenv("APP_ENV","development"))
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    supabase_url: str = Field(default_factory=lambda: os.getenv("SUPABASE_URL", ""))
    supabase_service_key: str = Field(default_factory=lambda: os.getenv("SUPABASE_SERVICE_KEY", ""))
    groq_api_key: str = Field(default_factory=lambda: os.getenv("GROQ_API_KEY", ""))
    whisper_model: str = Field(default_factory=lambda: os.getenv("WHISPER_MODEL","whisper-large-v3-turbo",))
    groq_llm_model: str = Field(default_factory=lambda: os.getenv("GROQ_LLM_MODEL", ""))
    max_video_duration_minutes: int = Field(default_factory=lambda: int(os.getenv("MAX_VIDEO_DURATION_MINUTES", "5")))
    max_audio_duration_minutes: int = Field(default_factory=lambda: int(os.getenv("MAX_AUDIO_DURATION_MINUTES", "5")))
    max_video_size_mb: int = Field(default_factory=lambda: int(os.getenv("MAX_VIDEO_SIZE_MB", "100")))
    max_audio_size_mb: int = Field(default_factory=lambda: int(os.getenv("MAX_AUDIO_SIZE_MB", "50")))
    asr_max_file_size_mb: int = Field(default_factory=lambda: int(os.getenv("ASR_MAX_FILE_SIZE_MB", "25")))
    temp_media_dir: Path = Field(default_factory=lambda: Path(os.getenv("TEMP_MEDIA_DIR", "./tmp/media")))
    claim_extraction_strategy: str = Field(default_factory=lambda: os.getenv("CLAIM_EXTRACTION_STRATEGY", "nlp"))
    claim_extraction_threshold: float = Field(default_factory=lambda: float(os.getenv("CLAIM_EXTRACTION_THRESHOLD", "0.65")))
    claim_edit_validator: str = Field(default_factory=lambda: os.getenv("CLAIM_EDIT_VALIDATOR", "bart"))
    pipeline_version: str = Field(default_factory=lambda: os.getenv("PIPELINE_VERSION", "1"))
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
            if origin.strip()
        ]
    )
    ffmpeg_binary: str = Field(default_factory=lambda: os.getenv("FFMPEG_BINARY","ffmpeg"))
    ffprobe_binary: str = Field(default_factory=lambda: os.getenv("FFPROBE_BINARY","ffprobe"))
    

@lru_cache
def get_settings() -> Settings:
    return Settings()