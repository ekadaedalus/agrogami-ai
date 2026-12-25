"""Run the Telegram demo bot: .\\.venv\\Scripts\\python.exe -m scripts.run_telegram

It stays off unless AGROGAMI_CHANNELS_TELEGRAM_TOKEN is set. Made-up SMS only.
"""
import logging

from agrogami.channels.settings import ChannelsSettings
from agrogami.channels.telegram import Bot


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    token = ChannelsSettings().telegram_token
    if token is None:
        print("The Telegram bot is off: AGROGAMI_CHANNELS_TELEGRAM_TOKEN is not set.")
        return
    print("The Telegram bot is running. Press Ctrl+C to stop.")
    try:
        Bot(token.get_secret_value()).run()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
