"""Centralized constants for the entire project."""

# --- Logging ---
LOG_FILE_NAME = ".db_search.log"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# --- Config file names ---
CONFIG_FILE_NAME = ".db_search_config.json"
AD_CACHE_FILE_NAME = ".db_search_ad_cache.json"
PROCESSED_FILES_NAME = "processed_files.txt"

# --- Database ---
DB_SEARCH_CACHE_DIR = "db_search_cache"
DB_CONNECT_TIMEOUT = 30.0
DB_COPY_CHUNK_SIZE = 1024 * 1024  # 1 MB
DB_COPY_MAX_RETRIES = 3
DB_COPY_RETRY_DELAY = 1.0
DEFAULT_PAGE_SIZE = 1000
DEFAULT_UNIQUE_VALUES_LIMIT = 10000

# --- Access Records ---
ACCESS_RECORDS_DB_NAME = "access_records.db"
FILE_ENCODINGS = ["utf-8", "cp1251", "windows-1251", "latin-1", "iso-8859-1"]
DATE_FORMAT = "%d.%m.%Y"
TIME_FORMAT = "%H:%M"
DATETIME_EXPORT_FORMAT = "%Y%m%d_%H%M%S"
RECORD_FIELDS_MIN_COUNT = 9

# Time violation intervals (minutes): list of (start_exclusive, end_exclusive) tuples
TIME_VIOLATION_INTERVALS = [
    (9 * 60, 11 * 60),
    (11 * 60 + 15, 13 * 60),
    (14 * 60, 16 * 60),
    (16 * 60 + 15, 18 * 60),
]

# --- LDAP / Active Directory ---
LDAP_ATTRIBUTES = ["name", "cn", "displayName", "givenName", "sn"]
LDAP_ESCAPE_MAP = {
    "(": "\\28",
    ")": "\\29",
    "*": "\\2a",
    "\\": "\\5c",
}

# --- Encryption ---
ENCRYPTION_SALT_SUFFIX = "db_search_ad_key"
ENCRYPTION_ITERATIONS = 100000
PASSWORD_EXPIRY_SECONDS = 3600

# --- UI Defaults ---
DEFAULT_WINDOW_GEOMETRY = "1200x800"
DEFAULT_MIN_SIZE = (1000, 700)

# --- Excel Export ---
EXCEL_HEADER_FILL_COLOR = "366092"
EXCEL_HEADER_FONT_COLOR = "FFFFFF"
EXCEL_HEADER_FONT_SIZE = 12
EXCEL_COLUMN_WIDTH = 20

# --- Obimp ---
OBIMP_TABLE_NAME = "obimp_msgslog"
