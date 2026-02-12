"""Generic SQLite database search repository (implements ISearchRepository)."""

from __future__ import annotations

import sqlite3
import threading
import time
import hashlib
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Tuple, Any

from ...core.interfaces import ISearchRepository, IUserResolver, ICacheStorage
from ...core.logger import get_logger
from ...config.constants import (
    DB_CONNECT_TIMEOUT,
    DB_COPY_CHUNK_SIZE,
    DB_COPY_MAX_RETRIES,
    DB_COPY_RETRY_DELAY,
    DB_SEARCH_CACHE_DIR,
    DEFAULT_UNIQUE_VALUES_LIMIT,
    OBIMP_TABLE_NAME,
)
from ...config.settings import Settings


class SearchDatabaseRepository(ISearchRepository):
    """Connects to local or remote SQLite databases and provides search capabilities."""

    def __init__(
        self,
        db_path: str,
        user_resolver: IUserResolver,
        cache: ICacheStorage,
        access_password: str = "",
    ):
        self.original_db_path = db_path
        self.local_db_path: Optional[str] = None
        self.connection: Optional[sqlite3.Connection] = None
        self._lock = threading.RLock()
        self.logger = get_logger("domain.db_search.repository")
        self._unique_values_cache: Dict[Tuple[str, str], List[str]] = {}
        self._user_resolver = user_resolver
        self._cache = cache
        self.access_password = access_password

        restricted_pw = Settings.get_restricted_access_password()
        self._is_restricted = (
            access_password == restricted_pw if restricted_pw else False
        )
        self._restricted_account = Settings.get_restricted_account_id()

        self.logger.info(f"SearchDatabaseRepository init: {db_path}")

    # -- ISearchRepository / IDatabaseRepository -------------------------------

    def connect(
        self, progress_callback=None, force_reload: bool = False
    ) -> bool:
        self.logger.info("connect: start")
        try:
            if progress_callback:
                progress_callback(10, "Подключение к базе данных...")

            db_path_to_use = self.original_db_path

            if self._is_remote_path(self.original_db_path):
                self.local_db_path = self._get_local_db_path(self.original_db_path)
                local_obj = Path(self.local_db_path)

                if force_reload and local_obj.exists():
                    try:
                        local_obj.unlink()
                    except Exception:
                        pass

                if not force_reload and local_obj.exists():
                    if progress_callback:
                        progress_callback(50, "Используется кэшированная копия", is_copying=False)
                    db_path_to_use = self.local_db_path
                else:
                    if progress_callback:
                        progress_callback(20, "Копирование базы данных...", is_copying=True)
                    try:
                        if self._copy_file_with_retry(
                            self.original_db_path,
                            self.local_db_path,
                            progress_callback=progress_callback,
                        ):
                            if progress_callback:
                                progress_callback(50, "Копирование завершено", is_copying=False)
                        else:
                            raise Exception("Copy failed after all retries")
                    except Exception as exc:
                        self.logger.error(f"DB copy error: {exc}", exc_info=True)
                        if progress_callback:
                            progress_callback(100, f"Ошибка копирования: {exc}")
                        return False
                    db_path_to_use = self.local_db_path

                if not Path(db_path_to_use).exists():
                    if progress_callback:
                        progress_callback(100, f"Файл БД не найден: {db_path_to_use}")
                    return False
                if Path(db_path_to_use).stat().st_size == 0:
                    if progress_callback:
                        progress_callback(100, "Файл БД пуст")
                    return False

            if progress_callback:
                progress_callback(60, "Открытие базы данных...")

            try:
                self.connection = sqlite3.connect(
                    db_path_to_use, timeout=DB_CONNECT_TIMEOUT, check_same_thread=False
                )
                self.connection.row_factory = sqlite3.Row
                cursor = self.connection.cursor()
                cursor.execute("PRAGMA integrity_check;")
                integrity = cursor.fetchone()
                if integrity and integrity[0] != "ok":
                    self.logger.warning(f"Integrity check: {integrity[0]}")

                if self._is_remote_path(self.original_db_path):
                    cursor.execute("PRAGMA journal_mode=DELETE;")
                else:
                    cursor.execute("PRAGMA journal_mode=WAL;")
                cursor.execute("SELECT 1")
                cursor.fetchone()
            except sqlite3.Error as db_err:
                self.logger.error(f"DB connect error: {db_err}", exc_info=True)
                if progress_callback:
                    progress_callback(100, f"Ошибка подключения: {db_err}")
                return False

            if progress_callback:
                progress_callback(80, "Проверка структуры...")
            time.sleep(0.1)
            if progress_callback:
                progress_callback(100, "Подключение успешно")
            time.sleep(0.2)
            self.logger.info("connect: success")
            return True
        except Exception as exc:
            self.logger.error(f"connect error: {exc}", exc_info=True)
            if progress_callback:
                progress_callback(100, f"Ошибка подключения: {exc}")
            return False

    def disconnect(self) -> None:
        if self.connection:
            try:
                self.connection.close()
            except Exception:
                pass
            self.connection = None
        self._user_resolver.disconnect()

    def get_tables(self) -> List[str]:
        if not self.connection:
            return []
        try:
            cursor = self.connection.cursor()
            cursor.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
            return [row[0] for row in cursor.fetchall()]
        except Exception:
            return []

    def get_table_columns(self, table_name: str) -> List[Dict[str, Any]]:
        if not self.connection:
            return []
        try:
            with self._lock:
                cursor = self.connection.cursor()
                escaped = table_name.replace('"', '""')
                cursor.execute(f'PRAGMA table_info("{escaped}")')
                rows = cursor.fetchall()
                columns = []
                for row in rows:
                    if len(row) >= 6:
                        columns.append({
                            "name": row[1] or "",
                            "type": row[2] or "",
                            "notnull": row[3] or 0,
                            "default": row[4],
                            "pk": row[5] or 0,
                        })
                return columns
        except Exception:
            return []

    def get_unique_values(
        self, table_name: str, column_name: str, limit: int = DEFAULT_UNIQUE_VALUES_LIMIT
    ) -> List[str]:
        cache_key = (table_name, column_name)
        if cache_key in self._unique_values_cache:
            return self._unique_values_cache[cache_key]
        if not self.connection:
            return []
        try:
            with self._lock:
                cursor = self.connection.cursor()
                col_esc = column_name.replace('"', '""')
                tbl_esc = table_name.replace('"', '""')
                is_obimp = table_name.lower() == OBIMP_TABLE_NAME

                where = [
                    f'"{col_esc}" IS NOT NULL',
                    f'"{col_esc}" != \'\'',
                ]
                params: list = []

                if is_obimp and self._is_restricted and self._restricted_account:
                    where.append('("sndr_account" != ? AND "rcvr_account" != ?)')
                    params.extend([self._restricted_account, self._restricted_account])
                    if column_name in ("sndr_account", "rcvr_account"):
                        where.append(f'"{col_esc}" != ?')
                        params.append(self._restricted_account)

                params.append(limit)
                query = (
                    f'SELECT DISTINCT "{col_esc}" FROM "{tbl_esc}" '
                    f'WHERE {" AND ".join(where)} '
                    f'ORDER BY "{col_esc}" LIMIT ?'
                )
                cursor.execute(query, tuple(params))
                values = [str(r[0]) for r in cursor.fetchall()]
                self._unique_values_cache[cache_key] = values
                return values
        except Exception:
            return []

    def search_records(
        self,
        table_name: str,
        filters: Dict[str, List[str]],
        limit: int = 1000,
        offset: int = 0,
    ) -> List[Tuple]:
        if not self.connection:
            return []
        try:
            with self._lock:
                cursor = self.connection.cursor()
                tbl_esc = table_name.replace('"', '""')
                is_obimp = table_name.lower() == OBIMP_TABLE_NAME

                where, params = self._build_where_clauses(
                    filters, table_name, is_obimp
                )

                order_by = self._determine_order_by(table_name)
                query = f'SELECT * FROM "{tbl_esc}"'
                if where:
                    query += " WHERE " + " AND ".join(where)
                query += f" {order_by} LIMIT ? OFFSET ?"
                params.extend([limit, offset])

                try:
                    cursor.execute(query, params)
                    rows = cursor.fetchall()
                except sqlite3.DatabaseError as db_err:
                    rows = self._handle_db_error(
                        cursor, db_err, query, params, tbl_esc, limit, offset
                    )

                return self._process_result_rows(rows, table_name, is_obimp)
        except Exception as exc:
            self.logger.error(f"search_records error: {exc}", exc_info=True)
            return []

    def count_records(
        self, table_name: str, filters: Dict[str, List[str]]
    ) -> int:
        if not self.connection:
            return 0
        try:
            with self._lock:
                cursor = self.connection.cursor()
                tbl_esc = table_name.replace('"', '""')
                is_obimp = table_name.lower() == OBIMP_TABLE_NAME

                where, params = self._build_where_clauses(
                    filters, table_name, is_obimp
                )
                query = f'SELECT COUNT(*) FROM "{tbl_esc}"'
                if where:
                    query += " WHERE " + " AND ".join(where)
                cursor.execute(query, params)
                return cursor.fetchone()[0]
        except Exception:
            return 0

    def get_table_row_count(self, table_name: str) -> int:
        if not self.connection:
            return 0
        try:
            cursor = self.connection.cursor()
            cursor.execute(f'SELECT COUNT(*) FROM "{table_name}"')
            return cursor.fetchone()[0]
        except Exception:
            return 0

    # -- AD / user resolution convenience methods ------------------------------

    def set_ad_credentials(self, username: str, password: str) -> None:
        if hasattr(self._user_resolver, "set_credentials"):
            self._user_resolver.set_credentials(username, password)

    def resolve_user_fio(self, account_name: str) -> Optional[str]:
        fio = self._user_resolver.get_user_fio(account_name)
        self._cache.save(account_name, fio)
        return fio

    def get_cached_user_fio(self, account_name: str) -> Optional[str]:
        return self._cache.get(account_name)

    def is_user_cached(self, account_name: str) -> bool:
        return self._cache.is_cached(account_name)

    # -- Internal helpers ------------------------------------------------------

    @staticmethod
    def _is_remote_path(path: str) -> bool:
        return path.startswith("\\\\") or path.startswith("//")

    @staticmethod
    def _get_local_db_path(original_path: str) -> str:
        path_hash = hashlib.md5(original_path.encode("utf-8")).hexdigest()
        db_name = Path(original_path).name
        temp_dir = Path(tempfile.gettempdir()) / DB_SEARCH_CACHE_DIR
        temp_dir.mkdir(parents=True, exist_ok=True)
        return str(temp_dir / f"{path_hash}_{db_name}")

    def _copy_file_with_retry(
        self,
        src: str,
        dst: str,
        max_retries: int = DB_COPY_MAX_RETRIES,
        retry_delay: float = DB_COPY_RETRY_DELAY,
        progress_callback=None,
    ) -> bool:
        dst_path = Path(dst)
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        if dst_path.exists():
            try:
                dst_path.unlink()
            except Exception:
                pass

        for attempt in range(max_retries):
            try:
                src_size = Path(src).stat().st_size
                copied = 0
                with open(src, "rb") as sf, open(dst, "wb") as df:
                    while True:
                        chunk = sf.read(DB_COPY_CHUNK_SIZE)
                        if not chunk:
                            break
                        df.write(chunk)
                        copied += len(chunk)
                        if copied % (10 * 1024 * 1024) == 0 and progress_callback:
                            pct = int((copied / src_size) * 100) if src_size else 0
                            mb_c = copied / (1024 * 1024)
                            mb_t = src_size / (1024 * 1024)
                            progress_callback(
                                pct, f"Скопировано {mb_c:.1f} МБ из {mb_t:.1f} МБ"
                            )

                if dst_path.stat().st_size != src_size:
                    if attempt < max_retries - 1:
                        time.sleep(retry_delay)
                        if dst_path.exists():
                            dst_path.unlink()
                        continue
                    raise Exception("Size mismatch after copy")
                return True
            except PermissionError:
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                    if dst_path.exists():
                        try:
                            dst_path.unlink()
                        except Exception:
                            pass
                else:
                    raise
            except Exception:
                if dst_path.exists():
                    try:
                        dst_path.unlink()
                    except Exception:
                        pass
                if attempt < max_retries - 1:
                    time.sleep(retry_delay)
                else:
                    raise
        return False

    def _build_where_clauses(
        self,
        filters: Dict[str, List[str]],
        table_name: str,
        is_obimp: bool,
    ) -> Tuple[List[str], list]:
        where: List[str] = []
        params: list = []

        sndr_vals = filters.get("sndr_account", [])
        rcvr_vals = filters.get("rcvr_account", [])

        is_conversation = False
        account1 = account2 = None

        if is_obimp:
            if len(sndr_vals) == 2 and len(rcvr_vals) == 2:
                s_set, r_set = set(sndr_vals), set(rcvr_vals)
                if s_set == r_set and len(s_set) == 2:
                    is_conversation = True
                    account1, account2 = list(s_set)
            elif len(sndr_vals) == 1 and len(rcvr_vals) == 1:
                if sndr_vals[0] != rcvr_vals[0]:
                    is_conversation = True
                    account1, account2 = sndr_vals[0], rcvr_vals[0]

        if is_conversation:
            where.append(
                '(("sndr_account"=? AND "rcvr_account"=?) '
                'OR ("sndr_account"=? AND "rcvr_account"=?))'
            )
            params.extend([account1, account2, account2, account1])
        else:
            for column, values in filters.items():
                if not values:
                    continue
                col_esc = column.replace('"', '""')
                if is_obimp and column in ("msg_text", "msg_dt"):
                    for v in values:
                        if column == "msg_dt":
                            v_clean = v.strip()
                            if v_clean:
                                where.append(
                                    f'strftime("%Y-%m-%d %H:%M:%S",'
                                    f'datetime("{col_esc}","unixepoch")) LIKE ?'
                                )
                                params.append(f"%{v_clean}%")
                        else:
                            where.append(f'"{col_esc}" LIKE ?')
                            params.append(f"%{v}%")
                elif is_obimp and column == "rcvr_account":
                    ph = ",".join("?" * len(values))
                    where.append(f'"{col_esc}" IN ({ph})')
                    params.extend(values)
                    if not sndr_vals:
                        where.append(f'"sndr_account" IN ({ph})')
                        params.extend(values)
                elif is_obimp and column == "sndr_account":
                    ph = ",".join("?" * len(values))
                    where.append(f'"{col_esc}" IN ({ph})')
                    params.extend(values)
                else:
                    ph = ",".join("?" * len(values))
                    where.append(f'"{col_esc}" IN ({ph})')
                    params.extend(values)

        if is_obimp and self._is_restricted and self._restricted_account:
            where.append('("sndr_account" != ? AND "rcvr_account" != ?)')
            params.extend([self._restricted_account, self._restricted_account])

        return where, params

    def _determine_order_by(self, table_name: str) -> str:
        columns = self.get_table_columns(table_name)
        for col in columns:
            cn = col["name"].lower()
            if cn in ("msg_dt", "date", "datetime", "timestamp", "created_at", "updated_at", "id"):
                ct = col["type"].upper()
                if ct in ("BIGINT", "INTEGER", "INT", "TIMESTAMP", "DATETIME"):
                    col_esc = col["name"].replace('"', '""')
                    return f'ORDER BY "{col_esc}" DESC'
        return "ORDER BY ROWID DESC"

    def _handle_db_error(
        self, cursor, db_err, query, params, tbl_esc, limit, offset
    ) -> list:
        error_msg = str(db_err).lower()
        if "malformed" not in error_msg:
            raise db_err
        self.logger.warning("Malformed DB detected, attempting recovery")
        try:
            self.connection.rollback()
            cursor.execute("PRAGMA quick_check;")
            cursor.fetchone()
            cursor.execute("PRAGMA integrity_check;")
            cursor.fetchone()
            self.connection.rollback()
            time.sleep(0.2)
            try:
                cursor.execute(query, params)
                return cursor.fetchall()
            except sqlite3.DatabaseError:
                simple = f'SELECT * FROM "{tbl_esc}" LIMIT ? OFFSET ?'
                cursor.execute(simple, [limit, offset])
                return cursor.fetchall()
        except Exception:
            try:
                simple = f'SELECT * FROM "{tbl_esc}" LIMIT ? OFFSET ?'
                cursor.execute(simple, [limit, offset])
                return cursor.fetchall()
            except Exception:
                return []

    def _process_result_rows(
        self, rows: list, table_name: str, is_obimp: bool
    ) -> List[Tuple]:
        result = []
        seen_messages: set = set()
        for row in rows:
            row_list = list(row)
            row_dict = {key: row[key] for key in row.keys()}
            if is_obimp:
                if "msg_dt" in row_dict and row_dict["msg_dt"] is not None:
                    try:
                        val = row_dict["msg_dt"]
                        ts = int(float(val)) if isinstance(val, str) else int(val)
                        formatted = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
                        for i, key in enumerate(row.keys()):
                            if key == "msg_dt":
                                row_list[i] = formatted
                                break
                    except (ValueError, OSError, OverflowError, TypeError):
                        pass

                mult_msg = row_dict.get("mult_msg")
                msg_text = row_dict.get("msg_text", "")
                if mult_msg in (1, "1", True) or (
                    isinstance(mult_msg, str) and mult_msg.lower() == "true"
                ):
                    msg_key = str(msg_text).strip() if msg_text is not None else ""
                    if msg_key and msg_key in seen_messages:
                        continue
                    if msg_key:
                        seen_messages.add(msg_key)

            result.append(tuple(row_list))
        return result
