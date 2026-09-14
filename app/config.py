"""Central configuration: env (.env local) + optional SSM Parameter Store on EC2."""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    GOOGLE_AI_STUDIO_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash"
    JOLPICA_BASE_URL: str = "https://api.jolpi.ca/ergast/f1"
    TAVILY_API_KEY: str = ""
    AWS_REGION: str = "us-east-1"
    S3_BUCKET_NAME: str = ""
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    USE_SSM: bool = False  # set true on EC2 to pull secrets from Parameter Store


def _load_ssm_overrides(settings: Settings) -> Settings:
    """Optionally overlay Parameter Store values (/gridprecis/KEY). Best-effort."""
    if not settings.USE_SSM:
        return settings
    try:
        import boto3

        ssm = boto3.client("ssm", region_name=settings.AWS_REGION)
        mapping = {
            "/gridprecis/GOOGLE_AI_STUDIO_API_KEY": "GOOGLE_AI_STUDIO_API_KEY",
            "/gridprecis/TAVILY_API_KEY": "TAVILY_API_KEY",
            "/gridprecis/S3_BUCKET_NAME": "S3_BUCKET_NAME",
        }
        for param, attr in mapping.items():
            try:
                resp = ssm.get_parameter(Name=param, WithDecryption=True)
                val = resp["Parameter"]["Value"]
                if val:
                    setattr(settings, attr, val)
            except Exception as e:  # per-param best effort
                log.warning("SSM miss %s: %s", param, e)
    except Exception as e:
        log.warning("SSM overlay skipped: %s", e)
    return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    return _load_ssm_overrides(s)
