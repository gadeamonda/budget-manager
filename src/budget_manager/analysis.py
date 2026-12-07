"""Analysis: turn transactions into a pandas DataFrame and summarize it.

The transactions arrive already validated, from the data file or from a
CSV or JSON file checked by sources.py. transactions_to_frame is the only
place where they become a DataFrame, so every report works the same on
both. Nothing here prints: functions return DataFrames and cli.py shows them.
"""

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

def monthly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """One row per currency and month: income, expenses and balance."""
    table = df.pivot_table(
        index=["currency", "month"], columns="kind",
        values="amount", aggfunc="sum", fill_value=0,
    )
    # A month with no income (or no expenses) still needs both columns.
    table = table.reindex(columns=["income", "expense"], fill_value=0)
    table["balance"] = table["income"] - table["expense"]
    table.columns.name = None
    return table.round(2)


def expenses_by_category(df: pd.DataFrame) -> pd.DataFrame:
    """Expenses per category, one column per currency, largest first."""
    expenses = df[df["kind"] == "expense"]
    table = expenses.pivot_table(
        index="category", columns="currency",
        values="amount", aggfunc="sum", fill_value=0,
    )
    table.columns.name = None
    table = table.sort_values(by=list(table.columns), ascending=False)
    return table.round(2)