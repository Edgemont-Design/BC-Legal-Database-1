from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "bc_legal"
    postgres_user: str = "bc_legal_user"
    postgres_password: str = "changeme"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Embeddings
    embedding_provider: str = "openai"
    openai_api_key: str = ""
    cohere_api_key: str = ""

    # CanLII
    canlii_api_key: str = ""

    # API
    api_secret_key: str = "changeme"
    api_cors_origins: str = "http://localhost:3000"
    api_rate_limit_per_minute: int = 60

    # Admin panel
    admin_password: str = "changeme-set-a-strong-password"
    admin_token_expire_hours: int = 24

    log_level: str = "INFO"
    environment: str = "development"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.api_cors_origins.split(",")]


settings = Settings()
