"""Settings for sharing, passports and the lender desk. The owner sets them; nothing here is ever logged."""
import base64
import binascii
from enum import StrEnum
import json
from typing import Annotated
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEMO_LENDER_ID = uuid5(NAMESPACE_URL, "agrogami-synthetic:lender:demo-a")


class DeskRole(StrEnum):
    field_officer = "field_officer"
    branch_manager = "branch_manager"
    auditor = "auditor"


class DeskUser(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    role: DeskRole
    name: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    lender_id: UUID = DEMO_LENDER_ID


class LendingSettings(BaseSettings):
    # hide_input_in_errors: a mistyped key or access code must not appear in the startup error.
    model_config = SettingsConfigDict(env_prefix="AGROGAMI_LENDING_", env_file=".env", extra="ignore",
                                      hide_input_in_errors=True)
    # Ed25519 private key: 32 bytes, base64url. Create one with: python -m agrogami.lending passport-key
    passport_key: SecretStr | None = Field(default=None, repr=False)
    # Access code -> desk role. The code must also exist in AGROGAMI_DEMO_TOKENS, which authenticates it.
    desk_users: Annotated[dict[str, DeskUser], NoDecode] = Field(default_factory=dict, repr=False)

    @field_validator("passport_key", mode="before")
    @classmethod
    def blank_is_unset(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("desk_users", mode="before")
    @classmethod
    def read_json(cls, value: object) -> object:
        """Decoded here because an empty value means "no desk users", which JSON does not allow."""
        if not isinstance(value, str):
            return value
        try:
            return json.loads(value) if value.strip() else {}
        except json.JSONDecodeError:
            raise ValueError("desk users must be JSON") from None

    @field_validator("passport_key")
    @classmethod
    def valid_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            try:
                size = len(base64.b64decode(value.get_secret_value(), altchars=b"-_", validate=True))
            except (binascii.Error, ValueError):
                size = 0
            if size != 32:
                raise ValueError("passport key must be 32 bytes in base64url")
        return value
