"""Settings from config.yaml and secrets from .env."""

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, PositiveFloat, SecretStr

ROOT = Path(__file__).resolve().parents[2]


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)  # a typo is an error


class RobotConfig(_Section):
    kind: Literal["coppelia", "fake"] = "coppelia"
    scene: Path = Path("scenes/nao_coach.ttt")
    call_timeout_s: PositiveFloat = 5
    moving_tolerance_deg: PositiveFloat = 20
    settled_tolerance_deg: PositiveFloat = 2
    settle_timeout_s: PositiveFloat = 2


class LoggingConfig(_Section):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    folder: Path = Path("logs")


class Config(_Section):
    robot: RobotConfig = RobotConfig()
    logging: LoggingConfig = LoggingConfig()
    gemini_api_key: SecretStr | None = None  # only from .env; hidden when printed


def load_config(path: Path = ROOT / "config.yaml", env_file: Path = ROOT / ".env") -> Config:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if "gemini_api_key" in data:
        raise ValueError(f"put the Gemini key in .env, not in {path.name}")
    load_dotenv(env_file)
    return Config(**data, gemini_api_key=os.environ.get("GEMINI_API_KEY") or None)
