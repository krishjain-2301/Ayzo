"""AYZO settings, read from .env in AYZO's home folder (see paths.py) and the environment."""

import json

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ayzo import __version__
from ayzo.core import paths

load_dotenv(paths.env_file(), override=True)


class Settings(BaseSettings):

    # ---- App ----
    APP_NAME: str = "AYZO"
    APP_VERSION: str = __version__

    # ---- API ----
    API_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] | str = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | list) -> list[str]:
        if isinstance(v, list):
            return v
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                try:
                    return json.loads(v)
                except json.JSONDecodeError:
                    pass
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    # ---- Database ----
    DATABASE_URL: str = paths.default_database_url()

    # ---- LLM / AI ----
    OPENAI_API_KEY: str | None = None
    GEMINI_API_KEY: str | None = None
    GROQ_API_KEY: str | None = None
    DEFAULT_EVAL_MODEL: str = "ollama/llama3.2"
    MUTATOR_MODEL: str | None = None
    MAX_CONCURRENT_ATTACKS: int = 5
    # 0 = run every payload in selected categories
    MAX_PAYLOADS_PER_CATEGORY: int = 20
    CICD_FAIL_RISK_THRESHOLD: float = 40.0
    # How long to wait for one reply from the target app.
    TARGET_TIMEOUT_SECONDS: float = 120.0
    # Folder holding local clones of HarmBench / JailbreakBench for the
    # harmful_content and adversarial_jailbreak categories (loaded by reference).
    AYZO_EXTERNAL_PAYLOADS: str | None = None

    model_config = SettingsConfigDict(env_file=paths.env_file(), env_file_encoding="utf-8", case_sensitive=True, extra="ignore")


settings = Settings()
