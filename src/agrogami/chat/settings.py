"""Settings for the officer chat. The key is never logged or returned."""
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODEL = "gemini-3.5-flash-lite"  # stable and on Google's free tier, checked 2026-12-24


class ChatSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGROGAMI_CHAT_", env_file=".env", extra="ignore",
                                      hide_input_in_errors=True)
    api_key: SecretStr | None = Field(default=None, repr=False)
    provider: str | None = None
    model: str | None = None

    @field_validator("*", mode="before")
    @classmethod
    def blank_is_unset(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value

    @property
    def ready(self) -> bool:
        return self.api_key is not None and (self.provider or "gemini").strip().lower() in {"gemini", "google"}

    @property
    def model_name(self) -> str:
        return (self.model or DEFAULT_MODEL).strip().removeprefix("models/")
