
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    PROJECT_NAME: str = "CropSage"
    API_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"

    GOOGLE_CLIENT_ID: str = ""

    SECRET_KEY: str = "change-this-development-secret-key"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
