import threading

import pytest

from nao_coach.config import ROOT, load_config
from nao_coach.core.events import Command, CommandGiven, EventBus


def test_stop_overtakes_waiting_events():
    bus, seen = EventBus(), []
    bus.subscribe(CommandGiven, lambda event: seen.append(event.command))
    for command in (Command.BEGIN, Command.NEXT, Command.STOP):
        bus.publish(CommandGiven(command))
    bus.dispatch()
    assert seen == [Command.STOP, Command.BEGIN, Command.NEXT]


def test_handlers_run_in_the_dispatching_thread():
    bus, threads = EventBus(), []
    bus.subscribe(CommandGiven, lambda event: threads.append(threading.current_thread()))
    publisher = threading.Thread(target=bus.publish, args=(CommandGiven(Command.NEXT),))
    publisher.start()
    publisher.join()
    assert bus.dispatch() == 1
    assert threads == [threading.current_thread()]


def write(tmp_path, text):
    path = tmp_path / "config.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_project_config_is_valid(tmp_path):
    config = load_config(env_file=tmp_path / "missing.env")
    assert (ROOT / config.robot.scene).name == "nao_coach.ttt"


@pytest.mark.parametrize("text", [
    "robot: {knid: fake}", "robot: {kind: real}", "robot: {call_timeout_s: 0}",
])
def test_mistakes_in_the_config_are_errors(tmp_path, text):
    with pytest.raises(ValueError):
        load_config(write(tmp_path, text), tmp_path / "missing.env")


def test_the_key_comes_from_env_and_is_never_printed(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "placeholder-value")
    config = load_config(write(tmp_path, ""), tmp_path / "missing.env")
    assert config.gemini_api_key.get_secret_value() == "placeholder-value"
    assert "placeholder-value" not in repr(config)
    with pytest.raises(ValueError, match=".env"):
        load_config(write(tmp_path, "gemini_api_key: x"), tmp_path / "missing.env")
