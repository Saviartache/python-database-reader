"""Business logic for access records — file processing, deduplication, violations."""

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Optional, Set, List, Tuple

from ...core.interfaces import IAccessRecordsRepository
from ...config.constants import (
    FILE_ENCODINGS,
    DATE_FORMAT,
    TIME_FORMAT,
    TIME_VIOLATION_INTERVALS,
    RECORD_FIELDS_MIN_COUNT,
    PROCESSED_FILES_NAME,
)


class AccessRecordsService:
    """Pure business logic — no UI, no framework dependencies."""

    def __init__(self, repository: IAccessRecordsRepository, data_dir: Path):
        self._repo = repository
        self._data_dir = data_dir
        self._processed_files_path = data_dir / PROCESSED_FILES_NAME

    # -- File processing -------------------------------------------------------

    def process_new_files(self) -> Tuple[int, int, int]:
        processed_count = total_records = skipped_records = 0
        for file_path in self._data_dir.glob("*.txt"):
            if file_path.name == PROCESSED_FILES_NAME:
                continue
            inserted, skipped = self.process_file(file_path)
            if inserted > 0 or skipped > 0:
                processed_count += 1
                total_records += inserted
                skipped_records += skipped
        return processed_count, total_records, skipped_records

    def process_file(self, file_path: Path) -> Tuple[int, int]:
        if self._repo.file_exists_in_db(file_path.name):
            return 0, 0

        lines = self._read_file_lines(file_path)
        if lines is None:
            return 0, 0

        records: List[Tuple] = []
        first_data_line_found = False

        try:
            for line in lines:
                stripped = line.strip()
                if not stripped:
                    continue
                if not first_data_line_found:
                    if self.extract_date_from_line(line) is None:
                        continue
                    first_data_line_found = True

                parts = stripped.split("\t")
                if len(parts) < RECORD_FIELDS_MIN_COUNT:
                    continue

                record_date = self.extract_date_from_line(line)
                if record_date is None:
                    continue

                records.append((
                    parts[0] if len(parts) > 0 else "",   # host
                    parts[1] if len(parts) > 1 else "",   # date_time
                    parts[2] if len(parts) > 2 else "",   # event
                    parts[3] if len(parts) > 3 else "",   # zone
                    parts[4] if len(parts) > 4 else "",   # device
                    parts[5] if len(parts) > 5 else "",   # details
                    parts[6] if len(parts) > 6 else "",   # device_id
                    parts[8].strip() if len(parts) > 8 else "",  # name
                    file_path.name,
                    record_date,
                ))

            if records:
                inserted, skipped = self._repo.add_records(records)
                if inserted > 0 or skipped > 0:
                    try:
                        file_path.unlink()
                    except Exception:
                        pass
                return inserted, skipped
        except Exception:
            return 0, 0
        return 0, 0

    # -- Data extraction -------------------------------------------------------

    @staticmethod
    def extract_date_from_line(line: str) -> Optional[str]:
        parts = line.strip().split("\t")
        if len(parts) >= 2:
            date_time_str = parts[1].strip()
            date_part = date_time_str.split(" ")[0] if " " in date_time_str else date_time_str
            try:
                dt = datetime.strptime(date_part, DATE_FORMAT)
                return dt.strftime(DATE_FORMAT)
            except ValueError:
                pass
        return None

    @staticmethod
    def extract_access_type(details: str) -> str:
        if not details:
            return ""
        lower = details.lower()
        if "вход" in lower:
            return "Вход"
        if "выход" in lower:
            return "Выход"
        return ""

    @staticmethod
    def normalize_time_for_grouping(time_str: str) -> str:
        try:
            if ":" in time_str:
                parts = time_str.split(":")
                if len(parts) >= 2:
                    return f"{parts[0]}:{parts[1]}"
            return time_str
        except Exception:
            return time_str

    # -- Deduplication ---------------------------------------------------------

    def deduplicate_results(self, results: List[Tuple]) -> List[Tuple]:
        grouped = {}
        for row in results:
            record_date, date_time, event, name, device, details = row
            time_part = date_time.split(" ", 1)[1] if " " in date_time else date_time
            normalized = self.normalize_time_for_grouping(time_part)
            access_type = self.extract_access_type(details)
            key = (record_date or "", normalized, name, device, access_type)
            if key not in grouped:
                grouped[key] = row
        return list(grouped.values())

    # -- Violation detection ---------------------------------------------------

    @staticmethod
    def is_time_violation(time_str: str) -> bool:
        try:
            normalized = AccessRecordsService.normalize_time_for_grouping(time_str)
            time_obj = datetime.strptime(normalized, TIME_FORMAT).time()
            total_minutes = time_obj.hour * 60 + time_obj.minute
            for start_excl, end_excl in TIME_VIOLATION_INTERVALS:
                if start_excl < total_minutes < end_excl:
                    return True
            return False
        except (ValueError, AttributeError):
            return False

    # -- Helpers ---------------------------------------------------------------

    @staticmethod
    def get_file_hash(file_path: Path) -> str:
        with open(file_path, "rb") as fh:
            return hashlib.md5(fh.read()).hexdigest()

    def get_processed_files(self) -> Set[str]:
        if not self._processed_files_path.exists():
            return set()
        try:
            with open(self._processed_files_path, "r", encoding="utf-8") as fh:
                return {line.strip() for line in fh if line.strip()}
        except Exception:
            return set()

    def add_processed_file(self, file_hash: str) -> None:
        processed = self.get_processed_files()
        processed.add(file_hash)
        with open(self._processed_files_path, "w", encoding="utf-8") as fh:
            for h in processed:
                fh.write(f"{h}\n")

    @staticmethod
    def _read_file_lines(file_path: Path) -> Optional[List[str]]:
        for encoding in FILE_ENCODINGS:
            try:
                with open(file_path, "r", encoding=encoding) as fh:
                    return fh.readlines()
            except (UnicodeDecodeError, Exception):
                continue
        return None
