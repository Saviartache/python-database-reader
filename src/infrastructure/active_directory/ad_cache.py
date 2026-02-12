"""JSON-file backed cache for Active Directory lookups (implements ICacheStorage)."""

import threading
import json
from pathlib import Path
from typing import Optional, Dict

from ...core.interfaces import ICacheStorage
from ...core.logger import get_logger
from ...config.constants import AD_CACHE_FILE_NAME


class ADCache(ICacheStorage):
    """Thread-safe file-backed cache mapping account names to FIO strings."""

    def __init__(self, cache_file_name: str = AD_CACHE_FILE_NAME):
        self.logger = get_logger("infrastructure.ad_cache")
        self._cache: Dict[str, Optional[str]] = {}
        self._cache_file = Path.home() / cache_file_name
        self._lock = threading.RLock()
        self._load_cache()
        self.logger.info(f"ADCache loaded {len(self._cache)} entries")

    # -- ICacheStorage ---------------------------------------------------------

    def get(self, key: str) -> Optional[str]:
        if not key or not key.strip():
            return None
        return self._cache.get(key.strip())

    def save(self, key: str, value: Optional[str]) -> None:
        with self._lock:
            self._cache[key] = value
            try:
                with open(self._cache_file, "w", encoding="utf-8") as fh:
                    json.dump(self._cache, fh, ensure_ascii=False, indent=2)
            except Exception as exc:
                self.logger.warning(f"Cache write error: {exc}", exc_info=True)

    def is_cached(self, key: str) -> bool:
        if not key or not key.strip():
            return False
        return key.strip() in self._cache

    def get_all(self) -> Dict[str, Optional[str]]:
        with self._lock:
            return self._cache.copy()

    # -- Internal --------------------------------------------------------------

    def _load_cache(self) -> None:
        if not self._cache_file.exists():
            return
        try:
            with open(self._cache_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                if isinstance(data, dict):
                    self._cache.update(data)
        except Exception as exc:
            self.logger.warning(f"Cache load error: {exc}", exc_info=True)
