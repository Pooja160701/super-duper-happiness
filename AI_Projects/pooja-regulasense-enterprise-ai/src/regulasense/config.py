from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, model_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_name: str = "Pooja RegulaSense"
    app_env: str = "local"
    log_level: str = "INFO"
    database_url: str = (
        "postgresql+asyncpg://regulasense:regulasense_local_only@localhost:5432/regulasense"
    )
    redis_url: str = "redis://localhost:6379/0"
    oidc_issuer_url: str = ""
    oidc_audience: str = ""
    oidc_jwks_url: str = ""
    dev_auth_enabled: bool = True
    dev_auth_token: str = "local-dev-token-change-me"
    openai_api_key: str = ""
    openai_model: str = "gpt-4.1-mini"
    openai_embedding_model: str = "text-embedding-3-small"
    embedding_enabled: bool = True
    reranker_enabled: bool = True
    reranker_model: str = "ms-marco-MiniLM-L-12-v2"
    reranker_cache_dir: str = "./.cache/flashrank"
    reranker_max_length: int = Field(default=256, ge=64, le=512)
    reranker_candidate_limit: int = Field(default=12, ge=4, le=50)
    retrieval_candidate_multiplier: int = Field(default=2, ge=2, le=10)
    openai_max_output_tokens: int = Field(default=1200, ge=100, le=4000)
    ai_request_budget_usd: float = Field(default=0.05, gt=0, le=5)
    upload_max_bytes: int = Field(default=25_000_000, ge=1024, le=100_000_000)
    object_storage_endpoint: str = "http://localhost:9000"
    object_storage_bucket: str = "regulasense"
    object_storage_access_key: str = "minioadmin"
    object_storage_secret_key: str = "minioadmin"
    object_storage_use_ssl: bool = False

    @model_validator(mode="after")
    def production_guardrails(self):
        if self.app_env not in ("local", "test"):
            if self.dev_auth_enabled:
                raise ValueError("DEV_AUTH_ENABLED must be false in production")
            if not (self.oidc_issuer_url and self.oidc_audience and self.oidc_jwks_url):
                raise ValueError("OIDC issuer, audience and JWKS URL are required in production")
            if self.dev_auth_token == "local-dev-token-change-me":
                raise ValueError("Replace the development token before production")
        return self


settings = Settings()
