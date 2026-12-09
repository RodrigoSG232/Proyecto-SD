from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://chaski:chaski_local_change_me@localhost:5432/chaski_food"
    grpc_target: str = "localhost:50051"
    grpc_bind: str = "127.0.0.1:50051"
    grpc_timeout_seconds: float = Field(default=5, gt=0, le=30)
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    catalog_mode: Literal["demo", "shopify"] = "demo"
    shopify_shop: str = ""
    shopify_admin_access_token: SecretStr = SecretStr("")
    shopify_api_version: str = Field(default="2026-10", pattern=r"^20\d{2}-(01|04|07|10)$")

    @model_validator(mode="after")
    def validate_shopify(self):
        if self.catalog_mode == "shopify":
            import re

            if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.myshopify\.com", self.shopify_shop):
                raise ValueError("SHOPIFY_SHOP debe ser una tienda *.myshopify.com, sin https://")
            if not self.shopify_admin_access_token.get_secret_value():
                raise ValueError("Falta SHOPIFY_ADMIN_ACCESS_TOKEN")
        return self
