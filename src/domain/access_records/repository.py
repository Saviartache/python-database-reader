"""SQLite repository for access records (implements IAccessRecordsRepository)."""

import sqlite3
from pathlib import Path
from typing import Optional, Set, List, Tuple

from ...core.interfaces import IAccessRecordsRepository


class AccessRecordsRepository(IAccessRecordsRepository):
    """Manages the local access_records.db SQLite database."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_database()

    # -- IAccessRecordsRepository ----------------------------------------------

    def add_records(self, records: List[Tuple]) -> Tuple[int, int]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        inserted = skipped = 0
        for record in records:
            try:
                cursor.execute(
                    """INSERT INTO records
                       (host, date_time, event, zone, device, details,
                        device_id, name, source_file, record_date)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    record,
                )
                inserted += 1
            except sqlite3.IntegrityError:
                skipped += 1
        conn.commit()
        conn.close()
        return inserted, skipped

    def get_all_dates(self) -> List[str]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT record_date
            FROM records
            WHERE record_date IS NOT NULL
            ORDER BY substr(record_date,7,4)||'-'||substr(record_date,4,2)||'-'||substr(record_date,1,2) DESC
        """)
        dates = [row[0] for row in cursor.fetchall()]
        conn.close()
        return dates

    def get_all_names(self) -> Set[str]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT DISTINCT name FROM records "
            "WHERE name IS NOT NULL AND name != '' AND name != '-'"
        )
        names = {row[0] for row in cursor.fetchall()}
        conn.close()
        return names

    def file_exists_in_db(self, filename: str) -> bool:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM records WHERE source_file = ?", (filename,)
        )
        count = cursor.fetchone()[0]
        conn.close()
        return count > 0

    def search_records(
        self, names: Set[str], dates: Optional[Set[str]] = None
    ) -> List[Tuple]:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        date_sort = (
            "substr(record_date,7,4)||'-'||"
            "substr(record_date,4,2)||'-'||"
            "substr(record_date,1,2)"
        )
        time_sort = """
            CASE
                WHEN instr(date_time,' ')>0 THEN
                    (CAST(CASE WHEN instr(substr(date_time,instr(date_time,' ')+1),':')>0
                        THEN substr(substr(date_time,instr(date_time,' ')+1),1,
                             instr(substr(date_time,instr(date_time,' ')+1),':')-1)
                        ELSE substr(date_time,instr(date_time,' ')+1) END AS INTEGER)*3600+
                     CAST(CASE WHEN instr(substr(date_time,instr(date_time,' ')+1),':')>0
                        AND instr(substr(substr(date_time,instr(date_time,' ')+1),
                            instr(substr(date_time,instr(date_time,' ')+1),':')+1),':')>0
                        THEN substr(substr(date_time,instr(date_time,' ')+1),
                             instr(substr(date_time,instr(date_time,' ')+1),':')+1,
                             instr(substr(substr(date_time,instr(date_time,' ')+1),
                                 instr(substr(date_time,instr(date_time,' ')+1),':')+1),':')-1)
                        WHEN instr(substr(date_time,instr(date_time,' ')+1),':')>0
                        THEN substr(substr(date_time,instr(date_time,' ')+1),
                             instr(substr(date_time,instr(date_time,' ')+1),':')+1)
                        ELSE '0' END AS INTEGER)*60+
                     CAST(CASE WHEN instr(substr(date_time,instr(date_time,' ')+1),':')>0
                        AND instr(substr(substr(date_time,instr(date_time,' ')+1),
                            instr(substr(date_time,instr(date_time,' ')+1),':')+1),':')>0
                        THEN substr(substr(date_time,instr(date_time,' ')+1),
                             instr(substr(date_time,instr(date_time,' ')+1),':')+
                             instr(substr(substr(date_time,instr(date_time,' ')+1),
                                 instr(substr(date_time,instr(date_time,' ')+1),':')+1),':')+1)
                        ELSE '0' END AS INTEGER))
                ELSE 0
            END
        """

        if dates:
            ph_names = ",".join("?" * len(names))
            ph_dates = ",".join("?" * len(dates))
            query = (
                f"SELECT record_date, date_time, event, name, device, details "
                f"FROM records "
                f"WHERE name IN ({ph_names}) AND record_date IN ({ph_dates}) "
                f"ORDER BY {date_sort} DESC, {time_sort} DESC"
            )
            params = list(names) + list(dates)
        else:
            ph_names = ",".join("?" * len(names))
            query = (
                f"SELECT record_date, date_time, event, name, device, details "
                f"FROM records "
                f"WHERE name IN ({ph_names}) "
                f"ORDER BY {date_sort} DESC, {time_sort} DESC"
            )
            params = list(names)

        cursor.execute(query, params)
        results = cursor.fetchall()
        conn.close()
        return results

    # -- Internal --------------------------------------------------------------

    def _init_database(self) -> None:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                host TEXT, date_time TEXT, event TEXT, zone TEXT,
                device TEXT, details TEXT, device_id TEXT, name TEXT,
                source_file TEXT, record_date TEXT,
                UNIQUE(host,date_time,event,zone,device,details,device_id,name,source_file,record_date)
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_name ON records(name)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_record_date ON records(record_date)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_source_file ON records(source_file)")
        conn.commit()
        conn.close()
