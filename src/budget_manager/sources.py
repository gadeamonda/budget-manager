"""Sources: read a CSV or JSON file from outside and validate it.

Every external file goes through here, whatever it is used for: validate
reports on it, import adds it to the data file only if it is all valid, and
the demo mode loads its sample with it. The file is never modified.

Two levels of checks:
- The whole file (StorageError): it exists, it is .csv or .json, it can be
  read, and a CSV has exactly the six columns.
- Each record (error messages): the same rules as the data file
  (validation.parse_record) plus duplicate ids. Invalid records are
  reported, never fixed.
"""

import warnings
from pathlib import Path

from budget_manager.models import FIELDS, Transaction
from budget_manager.storage import StorageError, parse_records, read_json_list


def read_csv_records(path: Path) -> list[dict]:
    """Read a CSV with pandas and return its rows as dicts of text.

    Every value is read as text (dtype=str) and empty cells stay "" instead
    of becoming NaN, so validation sees exactly what the file says.
    The header must have the six columns, in any order, and no others.
    """
    # Imported here, not at the top: pandas takes a moment to load, and
    # add, list and summary do not need it.
    import pandas as pd

    try:
        with warnings.catch_warnings():
            # With too many values in a row, pandas sometimes only warns and
            # drops the extra values. Turn that warning into an error.
            warnings.simplefilter("error", pd.errors.ParserWarning)
            df = pd.read_csv(
                path, dtype=str, keep_default_na=False,
                index_col=False, encoding="utf-8-sig",
            )
    except pd.errors.EmptyDataError:
        raise StorageError(
            f"{path} is empty: expected a header line with {', '.join(FIELDS)}"
        ) from None
    except (pd.errors.ParserWarning, pd.errors.ParserError) as error:
        raise StorageError(
            f"{path} has a row with more values than columns ({error})"
        ) from None
    except (OSError, UnicodeDecodeError) as error:
        raise StorageError(f"cannot read {path}: {error}") from None

    missing = [column for column in FIELDS if column not in df.columns]
    if missing:
        raise StorageError(
            f"{path} is missing column(s): {', '.join(missing)}. "
            f"Required columns: {', '.join(FIELDS)}"
        )
    unexpected = [column for column in df.columns if column not in FIELDS]
    if unexpected:
        raise StorageError(
            f"{path} has unexpected column(s): {', '.join(unexpected)}. "
            f"Required columns: {', '.join(FIELDS)}"
        )

    # A row with fewer values than columns leaves NaN in its last cells.
    return df.fillna("").to_dict("records")


def read_source(path: Path) -> list:
    """Return the raw records of a .csv or .json file, or raise StorageError."""
    path = Path(path)
    if not path.exists():
        raise StorageError(f"{path} does not exist")

    suffix = path.suffix.lower()
    if suffix == ".csv":
        return read_csv_records(path)
    if suffix == ".json":
        return read_json_list(path)
    raise StorageError(f"{path} must be a .csv or .json file")


def validate_source(path: Path) -> tuple[list[Transaction], list[str]]:
    """Read a CSV or JSON file and validate every record.

    Returns (valid transactions, error messages): one entry per record,
    in one list or the other.
    """
    return parse_records(read_source(path))