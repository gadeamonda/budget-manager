"""Sources: read a CSV or JSON file from outside and validate it.

Every external file goes through here, whatever it is used for: validate
reports on it, import adds it to the data file only if it is all valid, and
the demo mode loads its sample with it. The file is never modified.

Two levels of checks:
- The whole file (StorageError): it exists, it is .csv or .json, it can be
  read, and a CSV has the six columns, each only once.
- Each record (error messages): the same rules as the data file
  (validation.parse_record) plus duplicate ids. Invalid records are
  reported, never fixed.

Notices are not errors: they say what was left out of a valid file (extra
CSV columns), and never make a command refuse it.
"""

import warnings
from pathlib import Path

from budget_manager.models import FIELDS, Transaction
from budget_manager.storage import StorageError, parse_records, read_json_list


def read_csv_records(path: Path) -> tuple[list[dict], list[str]]:
    """Read a CSV with pandas. Return (rows as dicts of text, notices).

    Every value is read as text (dtype=str) and empty cells stay "" instead
    of becoming NaN, so validation sees exactly what the file says.
    Column names are compared without spaces around them (" amount" is
    amount). The header must have the six columns, in any order, each only
    once. Other columns, including the "Unnamed: N" ones a trailing comma
    creates, are dropped and reported in a notice.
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
            # The header as written: pandas renames a repeated column
            # ("amount" twice becomes "amount", "amount.1"), which would hide it.
            header = pd.read_csv(
                path, dtype=str, keep_default_na=False, header=None,
                nrows=1, encoding="utf-8-sig",
            ).iloc[0]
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

    names = [str(name).strip() for name in header]
    repeated = sorted({name for name in names if name and names.count(name) > 1})
    if repeated:
        raise StorageError(
            f"{path} has column(s) more than once: {', '.join(repeated)} "
            "(spaces around column names are ignored)"
        )
    df.columns = [str(column).strip() for column in df.columns]

    missing = [column for column in FIELDS if column not in df.columns]
    if missing:
        raise StorageError(
            f"{path} is missing column(s): {', '.join(missing)}. "
            f"Required columns: {', '.join(FIELDS)}"
        )
    notices = []
    ignored = [column for column in df.columns if column not in FIELDS]
    if ignored:
        notices.append(f"ignored column(s): {', '.join(ignored)}")

    # A row with fewer values than columns leaves NaN in its last cells.
    records = df[list(FIELDS)].fillna("").to_dict("records")
    return records, notices


def read_source(path: Path) -> tuple[list, list[str]]:
    """Return (raw records, notices) of a .csv or .json file, or raise StorageError.

    JSON has no notices: each record is checked strictly by parse_record,
    so an extra field makes that record invalid.
    """
    path = Path(path)
    if not path.exists():
        raise StorageError(f"{path} does not exist")

    suffix = path.suffix.lower()
    if suffix == ".csv":
        return read_csv_records(path)
    if suffix == ".json":
        return read_json_list(path), []
    raise StorageError(f"{path} must be a .csv or .json file")


def validate_source(path: Path) -> tuple[list[Transaction], list[str], list[str]]:
    """Read a CSV or JSON file and validate every record.

    Returns (valid transactions, error messages, notices). Every record is
    in one of the first two lists. Notices are about the file, not about a
    record, and are never errors.
    """
    records, notices = read_source(path)
    transactions, errors = parse_records(records)
    return transactions, errors, notices