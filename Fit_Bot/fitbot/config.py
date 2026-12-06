from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


@dataclass(frozen=True)
class Config:
    token: str
    guild_id: int
    fits_channel_id: int
    leaderboard_channel_id: int
    data_dir: Path
    tz: ZoneInfo
    post_hour: int

    @property
    def db_path(self) -> Path:
        return self.data_dir / "fitbot.db"

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required setting {name}. Copy .env.example to .env and fill it in.")
    return value


def load_config() -> Config:
    load_dotenv()
    fits_channel_id = int(_required("FITS_CHANNEL_ID"))
    post_hour = int(os.getenv("POST_HOUR", "9") or 9)
    if not 0 <= post_hour <= 23:
        raise SystemExit("POST_HOUR must be between 0 and 23.")
    return Config(
        token=_required("DISCORD_TOKEN"),
        guild_id=int(_required("GUILD_ID")),
        fits_channel_id=fits_channel_id,
        leaderboard_channel_id=int(os.getenv("LEADERBOARD_CHANNEL_ID", "").strip() or fits_channel_id),
        data_dir=Path(os.getenv("DATA_DIR", "data") or "data").resolve(),
        tz=ZoneInfo(os.getenv("TIMEZONE", "America/Chicago") or "America/Chicago"),
        post_hour=post_hour,
    )
