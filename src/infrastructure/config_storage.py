"""Persistent JSON-based configuration storage (Single Responsibility)."""

from pathlib import Path
import json
import os
import hashlib
import base64
import time
from typing import Optional

from ..core.logger import get_logger
from ..config.constants import (
    CONFIG_FILE_NAME,
    ENCRYPTION_SALT_SUFFIX,
    ENCRYPTION_ITERATIONS,
    PASSWORD_EXPIRY_SECONDS,
)

try:
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    CRYPTOGRAPHY_AVAILABLE = True
except ImportError:
    CRYPTOGRAPHY_AVAILABLE = False


class ConfigManager:
    """Reads/writes application configuration from a JSON file on disk."""

    def __init__(self, config_path: Optional[Path] = None):
        self.logger = get_logger("infrastructure.config_storage")
        if config_path is None:
            config_path = Path.home() / CONFIG_FILE_NAME
        self.config_path = config_path
        self._config = self._load_config()

    # -- Public API ------------------------------------------------------------

    def get_db_path(self) -> Optional[str]:
        return self._config.get("db_path")

    def set_db_path(self, path: str) -> None:
        self._config["db_path"] = path
        self._save_config()

    def get_ad_credentials(self) -> Optional[dict]:
        ad_creds = self._config.get("ad_credentials")
        if not ad_creds:
            return None
        if isinstance(ad_creds, dict):
            result = ad_creds.copy()
            result.pop("password", None)
            return result
        return ad_creds

    def get_ad_username(self) -> Optional[str]:
        ad_creds = self._config.get("ad_credentials")
        if not ad_creds or not isinstance(ad_creds, dict):
            return None
        return ad_creds.get("username")

    def set_ad_username(self, username: str) -> None:
        if "ad_credentials" not in self._config:
            self._config["ad_credentials"] = {}
        self._config["ad_credentials"]["username"] = username
        self._save_config()

    def set_ad_credentials(self, username: str, password: str) -> None:
        if "ad_credentials" not in self._config:
            self._config["ad_credentials"] = {}
        self._config["ad_credentials"]["username"] = username
        self._config["ad_credentials"]["password_timestamp"] = time.time()
        self._save_config()

    def should_request_password(self) -> bool:
        ad_creds = self._config.get("ad_credentials")
        if not ad_creds or not isinstance(ad_creds, dict):
            return True
        timestamp = ad_creds.get("password_timestamp")
        if not timestamp:
            return True
        return (time.time() - timestamp) >= PASSWORD_EXPIRY_SECONDS

    # -- Encryption helpers ----------------------------------------------------

    def _get_encryption_key(self) -> Optional[bytes]:
        if not CRYPTOGRAPHY_AVAILABLE:
            return None
        try:
            username = os.getlogin()
            home_path = str(Path.home())
            salt_source = f"{username}:{home_path}:{ENCRYPTION_SALT_SUFFIX}"
            salt = hashlib.sha256(salt_source.encode()).digest()[:16]
            password = f"{username}:{home_path}".encode()
            kdf = PBKDF2HMAC(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                iterations=ENCRYPTION_ITERATIONS,
            )
            return base64.urlsafe_b64encode(kdf.derive(password))
        except Exception:
            return None

    def _encrypt_password(self, password: str) -> Optional[str]:
        if not CRYPTOGRAPHY_AVAILABLE:
            return password
        key = self._get_encryption_key()
        if not key:
            return password
        try:
            fernet = Fernet(key)
            encrypted = fernet.encrypt(password.encode())
            return base64.urlsafe_b64encode(encrypted).decode()
        except Exception:
            return password

    def _decrypt_password(self, encrypted_password: str) -> Optional[str]:
        if not CRYPTOGRAPHY_AVAILABLE:
            return encrypted_password
        key = self._get_encryption_key()
        if not key:
            return encrypted_password
        try:
            fernet = Fernet(key)
            encrypted_bytes = base64.urlsafe_b64decode(encrypted_password.encode())
            return fernet.decrypt(encrypted_bytes).decode()
        except Exception:
            return encrypted_password

    # -- Persistence -----------------------------------------------------------

    def _load_config(self) -> dict:
        if not self.config_path.exists():
            return {}
        try:
            with open(self.config_path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}

    def _save_config(self) -> None:
        try:
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self._config, fh, ensure_ascii=False, indent=2)
        except Exception:
            pass
