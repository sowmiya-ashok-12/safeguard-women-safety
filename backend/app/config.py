from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_ENV: str = "development"  # development, staging, production

    MONGODB_URI: str = "mongodb://localhost:27017"
    DATABASE_NAME: str = "women_safety"
    DATABASE_MAX_POOL_SIZE: int = 50
    DATABASE_MIN_POOL_SIZE: int = 10

    JWT_SECRET: str = "HftwFuCsUPX7HSBbroP29l2bzBqIQ-wihMreyXCzJ_g1l_PybnEp1OOrkB35uWh3GampirL_pIYB00ysHK9p2A"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # Twilio WhatsApp Sandbox
    TWILIO_ACCOUNT_SID: str | None = None
    TWILIO_AUTH_TOKEN: str | None = None
    TWILIO_FROM_NUMBER: str | None = None
    TWILIO_CONTENT_SID: str | None = None

    BASE_URL: str = "http://127.0.0.1:8000"
    PUBLIC_BASE_URL: str | None = None

    # CORS configuration: Comma-separated domains or wildcard
    CORS_ORIGINS: str = "*"

    # Rate limiting configuration (requests per minute)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_AUTH: int = 20
    RATE_LIMIT_SOS_ACTIVATE: int = 15
    RATE_LIMIT_LOCATION_UPDATE: int = 120  # High limit so emergency tracking is never throttled
    RATE_LIMIT_UPLOAD: int = 20
    RATE_LIMIT_TRACKING: int = 60

    @property
    def allowed_origins_list(self) -> List[str]:
        if not self.CORS_ORIGINS or self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )


settings = Settings()

