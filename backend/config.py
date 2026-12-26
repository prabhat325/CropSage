
from pydantic import Field, AliasChoices
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    PROJECT_NAME: str = "CropSage"
    API_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"

    GOOGLE_CLIENT_ID: str = ""

    SECRET_KEY: str = Field(
        default="change-this-development-secret-key",
        validation_alias=AliasChoices("SECRET_KEY", "SESSION_SECRET"),
    )

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
