"""The Telegram bot against an invented Telegram server. No network, no real bot, no real SMS."""
import json
import logging

import httpx
import pytest

from agrogami.channels import samples
from agrogami.channels.settings import ChannelsSettings
from agrogami.channels.telegram import AGREE, ASK, REFUSED, SAMPLE, STOPPED, Bot
from scripts import run_telegram

TOKEN = "123:SYNTHETIC-TOKEN"


def talk(*texts, chat_type="private"):
    """Send these texts from one chat and return what the bot answered to each."""
    updates = [{"update_id": 7 + n, "message": {"chat": {"id": 42, "type": chat_type}, **({"text": t} if t else {})}}
               for n, t in enumerate(texts)]
    sent, offsets = [], []

    def telegram(request):
        payload = json.loads(request.content)
        if request.url.path.endswith("/getUpdates"):
            offsets.append(payload["offset"])
            return httpx.Response(200, json={"ok": True, "result": [u for u in updates if u["update_id"] >= payload["offset"]]})
        sent.append(payload)
        return httpx.Response(200, json={"ok": True, "result": {}})
    bot = Bot(TOKEN, httpx.MockTransport(telegram))
    bot.poll()
    bot.poll()
    assert offsets == [0, 7 + len(texts)]  # nothing is answered twice
    return [message["text"] for message in sent]


def test_consent_comes_first_and_can_be_withdrawn():
    assert talk(SAMPLE, "/start") == [ASK, ASK]
    answers = talk("/start", AGREE, SAMPLE, "/stop", SAMPLE)
    assert answers[0] == ASK and answers[2] == SAMPLE
    assert answers[3].startswith("হিসাব মেলে / The numbers add up") and "+Tk 5,000.00" in answers[3]
    assert answers[4:] == [STOPPED, ASK]


def test_only_made_up_sms_is_read():
    changed = SAMPLE.replace("4,163.00", "9,163.00")
    answers = talk(AGREE, samples.BKASH[0], f"{SAMPLE}\n{samples.BKASH[0]}", None, changed, "SYNTHETIC: something else")
    assert answers[2:5] == [REFUSED, REFUSED, REFUSED]
    assert "do not add up" in answers[5] and "balance does not follow" in answers[5]
    assert "could not be read" in answers[6]
    assert talk(AGREE, SAMPLE, chat_type="group") == []


@pytest.mark.parametrize("failure", [httpx.Response(500), httpx.Response(200, text="not json"), httpx.ConnectError("down")])
def test_a_failure_is_retried_and_never_logs_the_token_or_message(failure, caplog):
    caplog.set_level(logging.DEBUG)
    waits = []

    def telegram(request):
        if waits:
            return httpx.Response(401)
        if isinstance(failure, Exception):
            raise failure
        return failure
    with pytest.raises(SystemExit) as stopped:
        Bot(TOKEN, httpx.MockTransport(telegram)).run(wait=waits.append)
    assert waits == [5] and TOKEN not in caplog.text and TOKEN not in str(stopped.value)


def test_off_without_a_token(monkeypatch, capsys):
    monkeypatch.setitem(ChannelsSettings.model_config, "env_file", None)
    monkeypatch.setenv("AGROGAMI_CHANNELS_TELEGRAM_TOKEN", "")
    run_telegram.main()
    assert "is off" in capsys.readouterr().out
    monkeypatch.setenv("AGROGAMI_CHANNELS_TELEGRAM_TOKEN", TOKEN)
    assert TOKEN not in repr(ChannelsSettings())
