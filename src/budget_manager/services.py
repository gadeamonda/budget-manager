"""Budget logic: pure functions over a list of transactions.

Nothing here reads files, prints, or asks for input. Every function
receives data and returns a result, so it can be tested directly.
"""

from datetime import date

from budget_manager.models import DEFAULT_CURRENCY, Transaction
from budget_manager.validation import (
    validate_amount,
    validate_category,
    validate_category_for_kind,
    validate_currency,
    validate_date,
    validate_kind,
    validate_month,
)


def next_id(transactions: list[Transaction]) -> str:
    """Return the next free id: "T001" for an empty list, else highest + 1."""
    if not transactions:
        return "T001"
    highest = max(int(t.id[1:]) for t in transactions)
    return f"T{highest + 1:03d}"


def add_transaction(
    transactions: list[Transaction],
    amount,
    category,
    kind="expense",
    date_text=None,
    currency=DEFAULT_CURRENCY,
) -> list[Transaction]:
    """Validate the raw values and return a NEW list with the transaction added.

    The original list is not modified. date_text defaults to today.
    Raises ValueError (from validation) if any value is invalid.
    """
    if date_text is None:
        date_text = date.today().isoformat()

    new = Transaction(
        id=next_id(transactions),
        date=validate_date(date_text),
        kind=validate_kind(kind),
        category=validate_category(category),
        amount=validate_amount(amount),
        currency=validate_currency(currency),
    )
    validate_category_for_kind(new.category, new.kind)
    return transactions + [new]

def remove_transaction(transactions: list[Transaction], id: str) -> list[Transaction]:
    """Return a NEW list without the transaction with this id.

    The original list is not modified. Raises ValueError if no transaction
    has that id. id must already be clean (validation.validate_id).
    """
    remaining = [t for t in transactions if t.id != id]
    if len(remaining) == len(transactions):
        raise ValueError(f"no transaction with id {id}; nothing was deleted")
    return remaining


def import_transactions(
    existing: list[Transaction], imported: list[Transaction]
) -> list[Transaction]:
    """Return a NEW list: existing + imported, with imported ids renumbered.

    The ids in an imported file belong to that file, so each imported
    transaction gets the next free id instead. The original lists are not modified.
    """
    result = list(existing)
    for t in imported:
        result.append(
            Transaction(next_id(result), t.date, t.kind, t.category, t.amount, t.currency)
        )
    return result


def filter_by_month(transactions: list[Transaction], month: str) -> list[Transaction]:
    """Return only the transactions of month "YYYY-MM"."""
    month = validate_month(month)
    return [t for t in transactions if t.date.startswith(month)]


def summarize(transactions: list[Transaction]) -> dict:
    """Return one summary per currency: {"EUR": {...}, "USD": {...}}.

    Amounts in different currencies are never added together.
    """
    result = {}
    for currency in sorted({t.currency for t in transactions}):
        group = [t for t in transactions if t.currency == currency]
        income = sum(t.amount for t in group if t.kind == "income")
        expenses = sum(t.amount for t in group if t.kind == "expense")

        by_category = {}
        for t in group:
            if t.kind == "expense":
                by_category[t.category] = by_category.get(t.category, 0) + t.amount

        result[currency] = {
            "income": round(income, 2),
            "expenses": round(expenses, 2),
            "balance": round(income - expenses, 2),
            "expenses_by_category": {
                category: round(total, 2)
                for category, total in sorted(by_category.items())
            },
        }
    return result