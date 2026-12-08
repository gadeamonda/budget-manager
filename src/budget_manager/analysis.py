"""Analysis: turn transactions into a pandas DataFrame and summarize it.

The transactions arrive already validated, from the data file or from a
CSV or JSON file checked by sources.py. transactions_to_frame is the only
place where they become a DataFrame, so every report works the same on
both. Nothing here prints: functions return DataFrames and cli.py shows them.
"""

from pathlib import Path
import pandas as pd

from budget_manager.models import FIELDS, Transaction


def transactions_to_frame(transactions: list[Transaction]) -> pd.DataFrame:
    """One row per transaction, with real types and a "month" column.

    amount is a number, date is a date, and month ("YYYY-MM") is the key
    to group by month.
    """
    df = pd.DataFrame([t.to_dict() for t in transactions], columns=list(FIELDS))
    df["amount"] = df["amount"].astype(float)
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    df["month"] = df["date"].dt.strftime("%Y-%m")
    return df


def filter_frame(
    df: pd.DataFrame, month: str | None = None, category: str | None = None
) -> pd.DataFrame:
    """Keep only the rows of one year-month and/or one category.

    None means "no filter". Every report is then built from the rows that
    are left, so the filter applies to all of them in the same way.
    """
    if month is not None:
        df = df[df["month"] == month]
    if category is not None:
        df = df[df["category"] == category]
    return df


def _income_expenses(df: pd.DataFrame, by) -> pd.DataFrame:
    """Income, expenses and balance for each group in `by` (always per currency)."""
    table = df.pivot_table(
        index=by, columns="kind", values="amount", aggfunc="sum", fill_value=0,
    )
    # A group with no income (or no expenses) still needs both columns,
    # as amounts (0.0), not as whole numbers.
    table = table.reindex(columns=["income", "expense"], fill_value=0).astype(float)
    table = table.rename(columns={"expense": "expenses"})
    table["balance"] = table["income"] - table["expenses"]
    table.columns.name = None
    return table


def overview(df: pd.DataFrame) -> pd.DataFrame:
    """One row per currency: number of transactions, income, expenses, balance."""
    table = _income_expenses(df, "currency")
    table.insert(0, "transactions", df.groupby("currency").size())
    return table.round(2)


def monthly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per currency and year-month: income, expenses and balance."""
    return _income_expenses(df, ["currency", "month"]).round(2)


def category_ranking(df: pd.DataFrame) -> pd.DataFrame:
    """Expenses per category within each currency, highest first.

    share_pct is the category's percentage of the total expenses of the same
    currency (the denominator), so each currency adds up to 100. Only
    categories with expenses have a row, so that total is never 0 here; a
    currency with no expenses has no rows, and analyze shows N/A for it.
    """
    expenses = df[df["kind"] == "expense"]
    table = expenses.groupby(["currency", "category"])["amount"].sum().to_frame("expenses")
    # Highest first within each currency; equal totals in alphabetical order.
    table = table.sort_values(
        by=["currency", "expenses", "category"], ascending=[True, False, True]
    )
    per_currency = table.groupby(level="currency")["expenses"]
    table.insert(0, "rank", per_currency.cumcount() + 1)
    table["share_pct"] = table["expenses"] / per_currency.transform("sum") * 100
    return table.round(2)


def selected_transactions(df: pd.DataFrame) -> pd.DataFrame:
    """The transactions behind the reports, in the six-field format of a source file.

    Indexed by id, with the date back as YYYY-MM-DD text: exported as CSV,
    it can be checked again with validate, imported or analyzed with --file.
    """
    table = df[list(FIELDS)].copy()
    table["date"] = table["date"].dt.strftime("%Y-%m-%d")
    return table.set_index("id")


def export_reports(df: pd.DataFrame, folder: Path, analyzed_file: Path) -> list[Path]:
    """Write every report as a CSV file in folder and return the paths.

    The index levels (currency, month, category, id) become the first
    columns, so every file has a name for each column. analyzed_file is the
    file the data came from: it is never overwritten (ValueError instead).
    Existing reports with the same names are replaced.
    """
    reports = {
        "overview.csv": overview(df),
        "monthly_summary.csv": monthly_summary(df),
        "category_ranking.csv": category_ranking(df),
        "transactions.csv": selected_transactions(df),
    }
    folder = Path(folder)
    paths = [folder / name for name in reports]

    # Check every path before writing anything.
    for path in paths:
        if path.resolve() == Path(analyzed_file).resolve():
            raise ValueError(
                f"exporting to {folder} would overwrite {analyzed_file}, the file "
                "being analyzed; choose another folder"
            )

    folder.mkdir(parents=True, exist_ok=True)
    for path, table in zip(paths, reports.values()):
        table.to_csv(path, float_format="%.2f")
    return paths