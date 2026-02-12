"""Abstract interfaces for dependency inversion (SOLID - DIP)."""

from abc import ABC, abstractmethod
from typing import Optional, List, Dict, Tuple, Set, Any


class IDatabaseRepository(ABC):
    """Abstract interface for database connections."""

    @abstractmethod
    def connect(self, progress_callback=None, force_reload: bool = False) -> bool:
        ...

    @abstractmethod
    def disconnect(self) -> None:
        ...


class ISearchRepository(IDatabaseRepository):
    """Abstract interface for search-oriented database operations."""

    @abstractmethod
    def get_tables(self) -> List[str]:
        ...

    @abstractmethod
    def get_table_columns(self, table_name: str) -> List[Dict[str, Any]]:
        ...

    @abstractmethod
    def get_unique_values(
        self, table_name: str, column_name: str, limit: int = 10000
    ) -> List[str]:
        ...

    @abstractmethod
    def search_records(
        self,
        table_name: str,
        filters: Dict[str, List[str]],
        limit: int = 1000,
        offset: int = 0,
    ) -> List[Tuple]:
        ...

    @abstractmethod
    def count_records(
        self, table_name: str, filters: Dict[str, List[str]]
    ) -> int:
        ...

    @abstractmethod
    def get_table_row_count(self, table_name: str) -> int:
        ...


class IAccessRecordsRepository(ABC):
    """Abstract interface for access records database operations."""

    @abstractmethod
    def add_records(self, records: List[Tuple]) -> Tuple[int, int]:
        ...

    @abstractmethod
    def get_all_dates(self) -> List[str]:
        ...

    @abstractmethod
    def get_all_names(self) -> Set[str]:
        ...

    @abstractmethod
    def file_exists_in_db(self, filename: str) -> bool:
        ...

    @abstractmethod
    def search_records(
        self, names: Set[str], dates: Optional[Set[str]] = None
    ) -> List[Tuple]:
        ...


class IUserResolver(ABC):
    """Abstract interface for resolving user account names to display names."""

    @abstractmethod
    def get_user_fio(self, account_name: str) -> Optional[str]:
        ...

    @abstractmethod
    def is_available(self) -> bool:
        ...

    @abstractmethod
    def disconnect(self) -> None:
        ...


class ICacheStorage(ABC):
    """Abstract interface for key-value cache storage."""

    @abstractmethod
    def get(self, key: str) -> Optional[str]:
        ...

    @abstractmethod
    def save(self, key: str, value: Optional[str]) -> None:
        ...

    @abstractmethod
    def is_cached(self, key: str) -> bool:
        ...

    @abstractmethod
    def get_all(self) -> Dict[str, Optional[str]]:
        ...
