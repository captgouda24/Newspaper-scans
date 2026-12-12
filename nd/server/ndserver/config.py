"""Settings from the environment. Read on each call so tests can change them."""
import os
from pathlib import Path


def data_dir() -> Path:
    return Path(os.environ.get("ND_DATA", "./data")).resolve()


def admin_token() -> str | None:
    return os.environ.get("ND_ADMIN_TOKEN") or None


def lease_seconds() -> int:
    return int(os.environ.get("ND_LEASE_SECONDS", "3600"))


def verify_rate() -> float:
    return float(os.environ.get("ND_VERIFY_RATE", "0.05"))


def stretch_tasks() -> int:
    return int(os.environ.get("ND_STRETCH_TASKS", "5"))


def worker_version_min() -> str:
    return os.environ.get("ND_WORKER_VERSION_MIN", "0.1.0")


PIECES = 2
PER_TASK = 2
MAX_FAILURES = 3
WAIT_SECONDS = 300
MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
MAX_UNPACKED_BYTES = 300 * 1024 * 1024
MAX_FILES = 400

# The project's rows.csv header (scripts/dun/build_rows.py). A submitted rows.csv must start with these columns.
ROWS_HEADER = ("edition_date,loc_id,image,side,column,segment,line,state,town,county,town_population_if_given,"
               "banking_note,margin_trade_symbol,firm_name,line_of_trade,capital_rating_code,credit_rating_code,"
               "divided_liability_d,worth_low_usd,worth_high_usd,credit_grade,notes,check_flag,key_id").split(",")
