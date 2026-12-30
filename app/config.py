from functools import lru_cache
from pathlib import Path

import boto3
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    GOOGLE_AI_STUDIO_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash"
    JOLPICA_BASE_URL: str = "https://api.jolpi.ca/ergast/f1"
    TAVILY_API_KEY: str = ""
    AWS_REGION: str = "ap-south-1"
    S3_BUCKET_NAME: str = ""
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    USE_SSM: bool = False
    LOG_DIR: Path = Path(__file__).resolve().parents[1] / "logs"

@lru_cache(maxsize=1)
def get_settings():
    settings = Settings()
    if not settings.USE_SSM:
        return settings

    #don't switch to local files if Parameter Store is down
    ssm = boto3.client("ssm", region_name=settings.AWS_REGION)
    for key in ("S3_BUCKET_NAME", "GOOGLE_AI_STUDIO_API_KEY", "TAVILY_API_KEY"):
        try:
            param = ssm.get_parameter(Name=f"/gridprecis/{key}", WithDecryption=True)
            setattr(settings, key, param["Parameter"]["Value"].strip())
        except ssm.exceptions.ParameterNotFound:
            if key == "S3_BUCKET_NAME":
                raise

    if not settings.S3_BUCKET_NAME:
        raise ValueError("S3_BUCKET_NAME is empty in Parameter Store")
    return settings
