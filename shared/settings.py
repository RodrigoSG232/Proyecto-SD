from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore", hide_input_in_errors=True)
    database_url: SecretStr = SecretStr("postgresql://chaski:chaski_local_change_me@localhost:5432/chaski_food")
    grpc_target: str = "127.0.0.1:50051"
    grpc_bind: str = "127.0.0.1:50051"
    grpc_timeout_seconds: float = Field(default=3, gt=0, le=30)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    shopify_mode: Literal["simulator", "shopify"] = "simulator"
    simulator_url: str = "http://127.0.0.1:9000"
    shopify_shop: str = ""
    shopify_admin_access_token: SecretStr = SecretStr("")
    shopify_api_version: str = Field(default="2026-10", pattern=r"^20\d{2}-(01|04|07|10)$")
    shopify_timeout_seconds: float = Field(default=3, gt=0, le=30)
    sync_poll_seconds: float = Field(default=1, gt=0, le=60)
    sync_retry_seconds: float = Field(default=2, gt=0, le=300)
    sync_max_attempts: int = Field(default=5, ge=1, le=20)

    @model_validator(mode="after")
    def validate_destination(self):
        import re
        from urllib.parse import urlsplit

        if self.shopify_mode == "shopify":
            if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.myshopify\.com", self.shopify_shop):
                raise ValueError("SHOPIFY_SHOP debe ser un dominio *.myshopify.com sin https://")
            if not self.shopify_admin_access_token.get_secret_value():
                raise ValueError("Falta SHOPIFY_ADMIN_ACCESS_TOKEN")
        else:
            url = urlsplit(self.simulator_url)
            if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "simulator"}:
                raise ValueError("SIMULATOR_URL debe apuntar al simulador local")
            if url.username or url.password or url.query or url.fragment:
                raise ValueError("SIMULATOR_URL inválida")
        return self
