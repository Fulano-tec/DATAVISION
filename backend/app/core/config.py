"""Configurações da aplicação (variáveis de ambiente / arquivo .env)."""
from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger("datavision")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_name: str = "DATAVISION"
    environment: str = "development"  # development | production
    database_url: str = "postgresql+psycopg://datavision:datavision@localhost:5432/datavision"
    secret_key: str = ""
    access_token_expire_minutes: int = 60
    cors_origins: str = "http://localhost:5173"
    storage_dir: str = "./storage"

    max_upload_mb: int = 20
    max_rows: int = 200_000
    max_columns: int = 200
    preview_rows: int = 50

    ai_provider: str = ""
    ai_api_key: str = ""
    ai_base_url: str = ""
    ai_model: str = ""
    ai_timeout: int = 30
    ai_send_samples: bool = False

    @model_validator(mode="after")
    def _check_secret(self):
        weak = (not self.secret_key) or len(self.secret_key) < 32 or self.secret_key.lower().startswith(("change", "troque"))
        if weak:
            if self.environment == "production":
                raise ValueError("SECRET_KEY ausente ou fraca (mínimo 32 caracteres) em produção.")
            self.secret_key = secrets.token_urlsafe(48)
            log.warning("SECRET_KEY não definida: usando chave temporária (tokens invalidam ao reiniciar).")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def storage_path(self) -> Path:
        return Path(self.storage_dir).resolve()

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
