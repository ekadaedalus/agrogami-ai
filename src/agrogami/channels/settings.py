"""Settings for this package. An empty value means "not set"."""
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ChannelsSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AGROGAMI_CHANNELS_", env_file=".env", extra="ignore",
                                      env_ignore_empty=True, hide_input_in_errors=True)
    # From Telegram's @BotFather. Without it the bot does not start.
    telegram_token: SecretStr | None = Field(default=None, repr=False)
