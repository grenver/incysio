"""Central configuration, loaded from environment / .env.

Nothing else in the app reads os.environ directly — everything goes through
`settings` so provider/DB/storage choices live in exactly one place.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Model backend
    model_provider: str = "mock"  # "mock" | "ollama" | "bedrock"
    ollama_base_url: str = "http://localhost:11434"
    ollama_vision_model: str = "qwen2.5vl:7b"
    ollama_reasoning_model: str = "qwen3:8b"

    # Bedrock (used when model_provider == "bedrock")
    aws_region: str = "us-east-2"
    bedrock_model_id: str = "us.anthropic.claude-haiku-4-5-20251001-v1:0"

    # Database
    database_url: str = "sqlite:///./postop.sqlite3"

    # Storage
    upload_dir: str = "./uploads"


settings = Settings()
