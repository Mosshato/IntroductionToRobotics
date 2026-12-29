"""Settings from config.yaml and secrets from .env."""

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import (
    BaseModel, ConfigDict, Field, NonNegativeInt, PositiveFloat, PositiveInt, SecretStr,
)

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


class CameraConfig(_Section):
    index: NonNegativeInt = 0
    width: PositiveInt = 640
    height: PositiveInt = 480
    mirror_preview: bool = True
    input_is_mirrored: bool = False


class VisionConfig(_Section):
    model: Path = Path("models/pose_landmarker_full.task")
    visible_from: float = Field(0.65, gt=0, lt=1)
    hidden_below: float = Field(0.45, gt=0, lt=1)
    smoothing_hz: PositiveFloat = 1.5
    smoothing_speed: PositiveFloat = 0.05


class CoachingConfig(_Section):
    mistake_frames: PositiveInt = 8
    unsure_frames: PositiveInt = 5
    cooldown_s: PositiveFloat = 4
    positioned_s: PositiveFloat = 1


class SessionConfig(_Section):
    exercise: str = "lateral_raise"
    sets: PositiveInt = 2
    reps: PositiveInt = 8
    rest_s: PositiveInt = 20


class SpeechConfig(_Section):
    enabled: bool = True
    rate: int = Field(0, ge=-10, le=10)


class LoggingConfig(_Section):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    folder: Path = Path("logs")


class Config(_Section):
    robot: RobotConfig = RobotConfig()
    camera: CameraConfig = CameraConfig()
    vision: VisionConfig = VisionConfig()
    coaching: CoachingConfig = CoachingConfig()
    session: SessionConfig = SessionConfig()
    speech: SpeechConfig = SpeechConfig()
    logging: LoggingConfig = LoggingConfig()
    gemini_api_key: SecretStr | None = None  # only from .env; hidden when printed


def load_config(path: Path = ROOT / "config.yaml", env_file: Path = ROOT / ".env") -> Config:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if "gemini_api_key" in data:
        raise ValueError(f"put the Gemini key in .env, not in {path.name}")
    load_dotenv(env_file)
    return Config(**data, gemini_api_key=os.environ.get("GEMINI_API_KEY") or None)
