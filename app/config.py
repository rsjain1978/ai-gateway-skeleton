from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional

class Settings(BaseSettings):
    LITELLM_URL: str = Field(..., alias="GATEWAY__LITELLM_URL")
    OPA_URL: str = Field(..., alias="GATEWAY__OPA_URL")
    REGISTRY_URL: str = Field(..., alias="GATEWAY__REGISTRY_URL")
    LEGACY_URL: str = Field(..., alias="GATEWAY__LEGACY_URL")
    MCP_MAP_JSON: Optional[str] = Field(default="{}", alias="GATEWAY__MCP_MAP_JSON")
    JWT_ISSUER: str = Field(..., alias="GATEWAY__JWT_ISSUER")
    JWT_AUDIENCE: str = Field(..., alias="GATEWAY__JWT_AUDIENCE")
    OIDC_JWKS_URL: str = Field(..., alias="GATEWAY__OIDC_JWKS_URL")
    BU_GROUP_MAP_JSON: Optional[str] = Field(default="{}", alias="GATEWAY__BU_GROUP_MAP_JSON")
    OTEL_EXPORTER_OTLP_ENDPOINT: Optional[str] = Field(default=None, alias="GATEWAY__OTEL_EXPORTER_OTLP_ENDPOINT")
    SERVICE_NAME: str = Field(default="ai-gateway", alias="GATEWAY__SERVICE_NAME")
    REDIS_URL: Optional[str] = Field(default=None, alias="GATEWAY__REDIS_URL")
    DAILY_TOKEN_CAP: int = Field(default=5000000, alias="GATEWAY__DAILY_TOKEN_CAP")
    DAILY_COST_CAP_USD: float = Field(default=100.0, alias="GATEWAY__DAILY_COST_CAP_USD")

    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()
