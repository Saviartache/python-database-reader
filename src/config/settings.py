"""Application settings loaded from environment variables via python-dotenv."""

import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv


def _find_and_load_env() -> None:
    current = Path(__file__).resolve().parent.parent.parent
    env_path = current / ".env"
    if env_path.exists():
        load_dotenv(env_path)


_find_and_load_env()


class Settings:
    """Centralized access to environment-based settings."""

    @staticmethod
    def get_access_passwords() -> List[str]:
        raw = os.getenv("APP_ACCESS_PASSWORDS", "")
        return [p.strip() for p in raw.split(",") if p.strip()]

    @staticmethod
    def get_restricted_access_password() -> str:
        return os.getenv("RESTRICTED_ACCESS_PASSWORD", "")

    @staticmethod
    def get_restricted_account_id() -> str:
        return os.getenv("RESTRICTED_ACCOUNT_ID", "")

    @staticmethod
    def get_ad_username() -> str:
        return os.getenv("AD_USERNAME", "")

    @staticmethod
    def get_ad_password() -> str:
        return os.getenv("AD_PASSWORD", "")
