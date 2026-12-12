"""Command-line interface: arguments, prompts, output and exit codes.

This is the only module that talks to the user. It reads input
(argparse or input()), calls services and storage, prints results,
and turns errors into exit codes:
    0 = success, 1 = data file or backup problem, 2 = invalid input.
"""

import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

from budget_manager.models import DEFAULT_CURRENCY
from budget_manager.services import (
    add_transaction,
    filter_by_month,
    import_transactions,
    remove_transaction,
    summarize,
)
from budget_manager.storage import (
    StorageError,
    backup,
    load_transactions,
    save_transactions,
)
from budget_manager.sources import validate_source
from budget_manager.validation import validate_category, validate_id, validate_month

# Absolute paths computed from this file, so the program works from any folder
# (cli.py -> budget_manager -> src -> project root).
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEMO_DIR = PROJECT_ROOT / "data" / "demo"
PROD_DIR = PROJECT_ROOT / "data" / "prod"
DATA_FILE = "transactions.json"
DEMO_SEED = DEMO_DIR / "sample_transactions.csv"
DEFAULT_BACKUPS = PROJECT_ROOT / "backups"

# Commands that save the file. They refuse to run if the file has invalid
# records, because saving would silently drop them.
WRITE_COMMANDS = {"add", "import", "interactive", "delete"}

# Commands that must not create the data file on a first run: import creates
# it with its own data, and backup must not copy an empty file.
NO_FIRST_RUN = {"import", "backup"}


def build_parser() -> argparse.ArgumentParser:
    """Define the commands and options the program accepts."""
    parser = argparse.ArgumentParser(
        prog="budget",
        description="Record income and expenses, summarize them, and back up the data.",
    )
    parser.add_argument(
        "--demo", action="store_true",
        help="use the sample data in data/demo/ instead of your real data",
    )
    parser.add_argument(
        "--data", type=Path, default=None,
        help="path to a transactions JSON file (default: data/prod/transactions.json)",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    add = commands.add_parser("add", help="add one transaction")
    add.add_argument("amount", help="positive amount, e.g. 18.5")
    add.add_argument("--category", required=True, help="e.g. food, transport, salary")
    add.add_argument("--kind", default="expense", help="expense (default) or income")
    add.add_argument("--date", default=None, help="YYYY-MM-DD (default: today)")
    add.add_argument("--currency", default=DEFAULT_CURRENCY, help="default: EUR")

    list_cmd = commands.add_parser("list", help="show transactions")
    list_cmd.add_argument("--month", help="only this month, YYYY-MM")

    summary = commands.add_parser("summary", help="totals and expenses by category")
    summary.add_argument("--month", help="only this month, YYYY-MM")

    backup_cmd = commands.add_parser("backup", help="copy the data file to backups/")
    backup_cmd.add_argument(
        "destination", nargs="?", type=Path, default=None,
        help="optional file to copy to (default: backups/<name>-<timestamp>.json)",
    )
    backup_cmd.add_argument("--keep", type=int, default=7, help="backups to keep (default: 7)")
    backup_cmd.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUPS)

    commands.add_parser("interactive", help="enter several transactions in a session")

    delete = commands.add_parser(
        "delete", help="delete one transaction by id (a backup is made first)"
    )
    delete.add_argument("id", help="id of the transaction, e.g. T028")
    delete.add_argument(
        "--yes", action="store_true", help="do not ask for confirmation (for scripts)"
    )

    analyze = commands.add_parser(
        "analyze", help="overview, monthly summary and expense ranking (pandas)"
    )
    analyze.add_argument(
        "--file", type=Path, default=None,
        help="analyze this CSV or JSON file instead of your data (invalid records are skipped)",
    )
    analyze.add_argument("--month", help="only this year-month, YYYY-MM")
    analyze.add_argument("--category", help="only this category, e.g. food")
    analyze.add_argument(
        "--export", type=Path, default=None, metavar="FOLDER",
        help="also write the reports as CSV files in this folder",
    )

    import_cmd = commands.add_parser("import", help="add transactions from a CSV or JSON file")
    import_cmd.add_argument(
        "file", type=Path,
        help="CSV or JSON file with the fields id, date, kind, category, amount, currency",
    )

    validate_cmd = commands.add_parser("validate", help="check a CSV or JSON file without importing it"
    )

    validate_cmd.add_argument("file", type=Path, help="CSV or JSON file to check")
    return parser


def print_error(message: str) -> None:
    """Errors and warnings go to stderr, so normal output stays clean."""
    print(f"error: {message}", file=sys.stderr)


def format_transaction(t) -> str:
    """One line for the list command, with the sign coming from kind."""
    return f"{t.id}  {t.date}  {t.kind:<7}  {t.category:<13}  {t.signed_amount:>+10.2f} {t.currency}"


def cmd_add(args, transactions) -> int:
    transactions = add_transaction(
        transactions, args.amount, args.category,
        kind=args.kind, date_text=args.date, currency=args.currency,
    )
    save_transactions(args.data, transactions)
    print(f"Saved {format_transaction(transactions[-1])}")
    return 0


def cmd_delete(args, transactions) -> int:
    """Delete one transaction by id, after a confirmation and a backup."""
    transaction_id = validate_id(args.id)
    remaining = remove_transaction(transactions, transaction_id)  # ValueError if missing
    target = next(t for t in transactions if t.id == transaction_id)

    if not args.yes:
        line = (
            f"{target.id}  {target.date}  {target.kind}  {target.category}  "
            f"{target.signed_amount:+.2f} {target.currency}"
        )
        answer = ask(f"Delete {line}? [y/N] ")
        if answer is None or answer.lower() not in {"y", "yes"}:
            print("Nothing was deleted.")
            return 0

    # Backup first, in its own folder so the rotation of `budget backup` never
    # removes it. Microseconds in the name: two deletes in the same second do
    # not collide. If the backup fails, StorageError stops here: nothing deleted.
    deletes_dir = DEFAULT_BACKUPS / "deletes"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    destination = deletes_dir / f"{args.data.stem}-{stamp}{args.data.suffix}"
    copy = backup(args.data, deletes_dir, destination=destination)

    save_transactions(args.data, remaining)
    print(f"Deleted {transaction_id} (backup: {os.path.relpath(copy)})")
    return 0


def cmd_list(args, transactions) -> int:
    if args.month:
        transactions = filter_by_month(transactions, args.month)
    if not transactions:
        print("No transactions.")
        return 0
    for t in sorted(transactions, key=lambda t: (t.date, t.id)):
        print(format_transaction(t))
    return 0


LABEL_WIDTH = 18
COLUMN_WIDTH = 12


def print_row(label, values, signed=False) -> None:
    """Print a label followed by one right-aligned amount per currency."""
    sign = "+" if signed else ""
    cells = "".join(f"{value:>{sign}{COLUMN_WIDTH}.2f}" for value in values)
    print(f"  {label:<{LABEL_WIDTH}}{cells}")


def cmd_summary(args, transactions) -> int:
    if args.month:
        transactions = filter_by_month(transactions, args.month)
    title = f"Summary for {args.month}" if args.month else "Summary (all transactions)"
    print(title)

    summaries = summarize(transactions)
    if not summaries:
        print("  No transactions.")
        return 0

    currencies = list(summaries)  # already sorted alphabetically: CAD, CHF, EUR...
    header = "".join(f"{currency:>{COLUMN_WIDTH}}" for currency in currencies)
    print(f"  {'':<{LABEL_WIDTH}}{header}")

    print_row("Income", [summaries[c]["income"] for c in currencies])
    print_row("Expenses", [summaries[c]["expenses"] for c in currencies])
    print_row("Balance", [summaries[c]["balance"] for c in currencies], signed=True)

    # Every category that has expenses in at least one currency.
    categories = sorted(
        {category for s in summaries.values() for category in s["expenses_by_category"]}
    )
    if categories:
        print("  Expenses by category:")
        for category in categories:
            print_row(
                f"  {category}",
                [summaries[c]["expenses_by_category"].get(category, 0) for c in currencies],
            )
    return 0


def cmd_import(args, transactions) -> int:
    imported, errors, notices = validate_source(args.file)
    print_notices(notices)
    if errors:
        for message in errors:
            print_error(message)
        print_error(f"{args.file} has {len(errors)} invalid record(s); nothing was imported.")
        return 1
    if not imported:
        print(f"{args.file} has no transactions; nothing was imported.")
        return 0

    updated = import_transactions(transactions, imported)
    save_transactions(args.data, updated)
    print(f"Imported {len(imported)} transaction(s) into {args.data} ({len(updated)} in total).")
    return 0

def print_table(title, table) -> None:
    """Print a title and a pandas table, amounts with 2 decimals."""
    print(title)
    print(table.to_string(float_format="{:.2f}".format))
    print()


def cmd_analyze(args, transactions, errors) -> int:
    """Print the reports. errors are the records skipped while loading
    the data (from the file with --file, or from the data file): --export
    writes them to invalid_rows.csv."""
    # Imported here, not at the top: pandas takes a moment to load, and only
    # this command needs it, so add, list and summary stay fast.
    from budget_manager.analysis import (
        category_ranking,
        export_reports,
        filter_frame,
        monthly_summary,
        overview,
        transactions_to_frame,
    )

    # Same rules as everywhere else: a wrong month or category is invalid input.
    month = validate_month(args.month) if args.month else None
    category = validate_category(args.category) if args.category else None

    selection = []
    if month:
        selection.append(f"month {month}")
    if category:
        selection.append(f"category {category}")
    # Path relative to the current folder: shorter, and the same on every computer.
    analyzed_file = args.file if args.file is not None else args.data
    source = os.path.relpath(analyzed_file)
    print(f"Analysis of {source} ({', '.join(selection) or 'all transactions'})")
    print()

    df = filter_frame(transactions_to_frame(transactions), month, category)
    if df.empty:
        print("No transactions to analyze.")
        if args.export is not None:
            print("Nothing was exported.")
        return 0

    # Export first: if the folder is wrong, the error comes before any table.
    if args.export is not None:
        try:
            paths = export_reports(df, args.export, analyzed_file, errors)
        except OSError as error:
            raise StorageError(f"cannot export to {args.export}: {error}") from None
        
    totals = overview(df)
    print_table("Overview", totals)
    print_table("Monthly summary", monthly_summary(df))

    # The denominator of share_pct is each currency's total expenses. With no
    # expenses in a currency there is nothing to divide: show N/A instead.
    denominators = [
        f"{currency} {total:.2f}" if total > 0 else f"{currency} 0.00, share N/A"
        for currency, total in totals["expenses"].items()
    ]
    print("Expense ranking")
    print(
        "share_pct = category expenses / total expenses of the same currency "
        f"({'; '.join(denominators)})"
    )
    ranking = category_ranking(df)
    if ranking.empty:
        print("No expenses.")
    else:
        print(ranking.to_string(float_format="{:.2f}".format))

    if args.export is not None:
        print()
        print(f"Reports exported to {args.export}: {', '.join(p.name for p in paths)}")
    return 0


def cmd_analyze_file(args) -> int:
    """analyze --file: the same analysis, on the valid records of a CSV or JSON file."""
    transactions, errors, notices = validate_source(args.file)
    total = len(transactions) + len(errors)
    print(f"{args.file}: {total} record(s), {len(transactions)} valid, {len(errors)} invalid")
    print_notices(notices)
    for message in errors:
        print(f"warning: skipped {message}", file=sys.stderr)
    if errors:
        print_notice(
            f"{len(errors)} invalid record(s) left out of the analysis; "
            f"{args.file} was not modified."
        )
    return cmd_analyze(args, transactions, errors)


def cmd_validate(args) -> int:
    """Report on a CSV or JSON file. Reads it only: nothing is written."""
    transactions, errors, notices = validate_source(args.file)
    print_notices(notices)
    total = len(transactions) + len(errors)
    print(f"{args.file}: {total} record(s), {len(transactions)} valid, {len(errors)} invalid.")
    for message in errors:
        print(f"  {message}")
    if errors:
        print("import accepts only files with no invalid records.")
        return 1
    return 0


def cmd_backup(args) -> int:
    destination = backup(
        args.data, args.backup_dir, keep=args.keep, destination=args.destination
    )
    print(f"Backup created: {destination}")
    return 0


def ask(prompt: str) -> str | None:
    """input() that returns None when the user presses Ctrl+D or Ctrl+C."""
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return None


def run_interactive(args, transactions) -> int:
    """Loop: ask for transactions until the user leaves the amount empty."""
    print("Enter transactions. Leave the amount empty to finish.")
    while True:
        amount = ask("Amount: ")
        if not amount:
            break
        category = ask("Category: ")
        if category is None:
            break
        kind = ask("Kind (expense/income) [expense]: ")
        if kind is None:
            break
        date_text = ask("Date YYYY-MM-DD [today]: ")
        if date_text is None:
            break

        try:
            transactions = add_transaction(
                transactions, amount, category,
                kind=kind or "expense",
                date_text=date_text or None,
            )
        except ValueError as error:
            print_error(f"{error}. Nothing saved, try again.")
            continue

        save_transactions(args.data, transactions)
        print(f"Saved {format_transaction(transactions[-1])}")

    print("Bye.")
    return 0


def print_notice(message: str) -> None:
    """Notices go to stderr, like errors, so the command's output stays clean."""
    print(message, file=sys.stderr)


def print_notices(notices: list[str]) -> None:
    """Notices from reading a file: what was left out. They are never errors."""
    for message in notices:
        print_notice(f"notice: {message}")


def ask_initial_import() -> list:
    """Interactive first run: offer to import a file. Return the starting transactions."""
    while True:
        answer = ask("No data yet. Import a CSV or JSON file? Path, or Enter to start empty: ")
        if not answer:
            return []
        try:
            imported, errors, notices = validate_source(Path(answer).expanduser())
        except StorageError as error:
            print_error(f"{error}. Try again.")
            continue
        print_notices(notices)
        if errors:
            for message in errors:
                print_error(message)
            print_error(f"{len(errors)} invalid record(s); nothing was imported. Try again.")
            continue
        print(f"Imported {len(imported)} transaction(s).")
        return import_transactions([], imported)


def prepare_first_run(args) -> None:
    """Create the data file the first time a mode is used.

    demo: filled from data/demo/sample_transactions.csv.
    prod: interactive mode offers an import; other commands create an empty
    file and print a hint once (they must never wait for an answer).
    """
    if args.demo:
        imported, errors, notices = validate_source(DEMO_SEED)
        print_notices(notices)
        if errors:
            raise StorageError(f"{DEMO_SEED} has invalid records: {errors[0]}")
        save_transactions(args.data, import_transactions([], imported))
        print_notice(f"Demo data created from {DEMO_SEED.name} ({len(imported)} transactions).")
    elif args.command == "interactive":
        save_transactions(args.data, ask_initial_import())
    else:
        save_transactions(args.data, [])
        print_notice(
            f"No data yet: created an empty {args.data}.\n"
            "To bring in existing transactions, run: budget import FILE.csv (or FILE.json)"
        )


def main(argv: list[str] | None = None) -> int:
    """Entry point. argv=None reads the real command line; tests pass a list."""
    args = build_parser().parse_args(argv)

    # --data wins if given; otherwise the mode decides the folder.
    default_file = args.data is None
    if default_file:
        folder = DEMO_DIR if args.demo else PROD_DIR
        args.data = folder / DATA_FILE

    try:
        # validate and analyze --file only read the given file:
        # no data file, no first run.
        if args.command == "validate":
            return cmd_validate(args)
        if args.command == "analyze" and args.file is not None:
            return cmd_analyze_file(args)

        # First run of a mode: only for the default files, never for --data.
        if default_file and not args.data.exists() and args.command not in NO_FIRST_RUN:
            prepare_first_run(args)

        # backup copies the file as it is, without loading it.
        if args.command == "backup":
            return cmd_backup(args)

        transactions, errors = load_transactions(args.data)
        for message in errors:
            print(f"warning: skipped {message}", file=sys.stderr)
        if errors and args.command in WRITE_COMMANDS:
            print_error(
                f"{args.data} has {len(errors)} invalid record(s); "
                "fix them before saving, or they would be lost."
            )
            return 1

        if args.command == "add":
            return cmd_add(args, transactions)
        elif args.command == "list":
            return cmd_list(args, transactions)
        elif args.command == "summary":
            return cmd_summary(args, transactions)
        elif args.command == "analyze":
            return cmd_analyze(args, transactions, errors)
        elif args.command == "import":
            return cmd_import(args, transactions)
        elif args.command == "interactive":
            return run_interactive(args, transactions)
        elif args.command == "delete":
            return cmd_delete(args, transactions)

    except StorageError as error:
        print_error(str(error))
        return 1
    except ValueError as error:
        print_error(str(error))
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())