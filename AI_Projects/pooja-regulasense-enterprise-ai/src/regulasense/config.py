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
    openai_embedding_dimensions: int = Field(default=1536, ge=1536, le=1536)
    embedding_batch_size: int = Field(default=64, ge=1, le=256)
    embedding_max_attempts: int = Field(default=3, ge=1, le=5)
    embedding_enabled: bool = True
    reranker_enabled: bool = True
    reranker_model: str = "ms-marco-MiniLM-L-12-v2"
    reranker_cache_dir: str = "./.cache/flashrank"
    reranker_max_length: int = Field(default=256, ge=64, le=512)
    reranker_candidate_limit: int = Field(default=12, ge=4, le=50)
    retrieval_candidate_multiplier: int = Field(default=2, ge=2, le=10)
    retrieval_similarity_threshold: float | None = Field(
        default=None,
        ge=0.0,
        le=2.0,
    )
    retrieval_hnsw_ef_search: int = Field(
        default=100,
        ge=1,
        le=1000,
    )
    retrieval_vector_enabled: bool = True
    retrieval_candidate_limit: int = Field(default=100, ge=20, le=500)
    retrieval_lexical_weight: float = Field(default=1.0, gt=0, le=5)
    retrieval_vector_weight: float = Field(default=1.0, gt=0, le=5)
    retrieval_rrf_k: int = Field(default=60, ge=1, le=200)
    retrieval_rrf_facet_normalization: bool = True
    retrieval_evaluation_enabled: bool = True
    retrieval_document_diversity: bool = True
    retrieval_max_chunks_per_document: int = Field(default=3, ge=1, le=20)
    retrieval_duplicate_similarity: float = Field(default=0.92, ge=0.5, le=1.0)
    openai_max_output_tokens: int = Field(default=1200, ge=100, le=4000)
    ai_request_budget_usd: float = Field(default=0.05, gt=0, le=5)
    upload_max_bytes: int = Field(default=25_000_000, ge=1024, le=100_000_000)
    object_storage_endpoint: str = "http://localhost:9000"
    object_storage_bucket: str = "regulasense"
    object_storage_access_key: str = "minioadmin"
    object_storage_secret_key: str = "minioadmin"
    object_storage_use_ssl: bool = False

    @model_validator(mode="after")
    def validate_production_security(self):
        if self.app_env.strip().lower() == "production":
            if self.dev_auth_enabled:
                raise ValueError(
                    "Development authentication must be disabled in production"
                )

            if not self.oidc_issuer_url.strip():
                raise ValueError(
                    "OIDC_ISSUER_URL is required in production"
                )

            if not self.oidc_audience.strip():
                raise ValueError(
                    "OIDC_AUDIENCE is required in production"
                )

            if not self.oidc_jwks_url.strip():
                raise ValueError(
                    "OIDC_JWKS_URL is required in production"
                )

        if self.retrieval_candidate_limit < self.reranker_candidate_limit:
            raise ValueError(
                "RETRIEVAL_CANDIDATE_LIMIT must be at least "
                "RERANKER_CANDIDATE_LIMIT"
            )
        
        return self

settings = Settings()