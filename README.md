# Budget Manager

A command-line personal budget manager. Record income and expenses by category,
store them in a local JSON file, get summary reports (total expenses, remaining
balance and a breakdown by category), check and import existing data from CSV
or JSON, and analyze it month by month with pandas.

Every input is validated before it is saved: amounts must be positive, categories
and currencies must come from an allowed list, and dates must be real ISO dates.
Invalid records are reported with a clear message instead of being silently
accepted or "fixed". A corrupted data file stops the program without touching
your data.

## Installation

Requires [uv](https://docs.astral.sh/uv/). From the project folder:

```bash
uv sync
```

This creates the virtual environment, installs the project and registers the
`budget` command. uv downloads the required Python version if needed.

## Two ways to use it

**Interactive mode.** Start a session and enter as many transactions as you
want without restarting the program. Each entry is validated as you type it;
if something is wrong you get the reason and can try again.

```bash
uv run budget interactive
```

```text
Enter transactions. Leave the amount empty to finish.
Amount: 18.5
Category: food
Kind (expense/income) [expense]:
Date YYYY-MM-DD [today]:
Saved T001  2026-11-23  expense  food               -18.50 EUR
Amount:
Bye.
```

Values in brackets are defaults: press Enter to use them. Leave the amount
empty (or press Ctrl+C) to finish.

**Command mode.** One command per run. This mode suits quick entries, scripts
and scheduled tasks, and it returns an exit code (see below).

```bash
uv run budget add 18.5 --category food
uv run budget add 2500 --category salary --kind income --date 2026-11-01
uv run budget list
uv run budget list --month 2026-11
uv run budget summary
uv run budget summary --month 2026-11
uv run budget backup
uv run budget backup backup.json
uv run budget --help
uv run budget validate data/demo/sample_transactions.csv
uv run budget import data/demo/sample_transactions.csv
uv run budget analyze
```

Both modes share the same validation, logic and storage, so a transaction
entered either way follows exactly the same rules.

### Commands

| Command | What it does | Options |
| --- | --- | --- |
| `add AMOUNT --category C` | Adds one transaction | `--kind` (default `expense`), `--date` (default today), `--currency` (default `EUR`) |
| `list` | Shows transactions sorted by date | `--month YYYY-MM` |
| `summary` | Income, expenses, balance and expenses by category | `--month YYYY-MM` |
| `backup [FILE]` | Copies the data file to FILE, or to `backups/` with a timestamp | `--keep N` (default 7, timestamped backups only), `--backup-dir` |
| `interactive` | Enters several transactions in one session | |
| `validate FILE` | Checks a CSV or JSON file and lists every invalid record. Writes nothing | |
| `import FILE` | Validates a CSV or JSON file and adds its transactions (all or nothing) | |
| `analyze` | Shows monthly totals and expenses by category (pandas) | |

### Demo and real data

The program keeps two separate data folders, so sample data never mixes with
your own:

| Mode | Data file | First run |
| --- | --- | --- |
| Real (default) | `data/prod/transactions.json` | Created empty, with a hint about `import`. `interactive` asks whether to import a file first. |
| Demo (`--demo`) | `data/demo/transactions.json` | Filled from `data/demo/sample_transactions.csv` (27 transactions, EUR and USD) |

```bash
uv run budget --demo summary     # try the program with sample data
uv run budget --demo analyze
rm data/demo/transactions.json   # reset the demo: it is rebuilt on the next run
```

To start using it for real, just drop `--demo`. Nothing needs to be moved or
deleted.

`--data PATH` (before the command name) uses any other file instead; the
first-run steps above are skipped for it:

```bash
uv run budget --data /tmp/test.json add 10 --category food
```

### Exit codes

| Code | Meaning | Example |
| --- | --- | --- |
| 0 | Success | Transaction saved, list shown |
| 1 | Data file or backup problem | Corrupt JSON, missing columns, invalid records found by `validate` or `import`, nothing to back up |
| 2 | Invalid input | Negative amount, unknown category, impossible date |

Errors and warnings are printed to stderr, so normal output can be redirected
cleanly.

## Validation rules

| Field | Rule | Normalized |
| --- | --- | --- |
| `amount` | Number greater than 0. The sign comes from `kind`. | Text such as `"18.5"` becomes `18.5` |
| `kind` | `expense` or `income` | Lowercase, spaces removed |
| `category` | `salary`, `food`, `transport`, `housing`, `entertainment`, `health`, `other` | Lowercase, spaces removed |
| `currency` | `EUR` and `USD` | Uppercase, spaces removed |
| `date` | A real date in exactly `YYYY-MM-DD` format | Spaces removed |
| `id` | `T` followed by digits, generated automatically | Not changed |

Input is normalized, never corrected: `" Food "` is accepted as `food`, but a
negative amount or `2026-13-01` is rejected with a message explaining why.

## Data format

Transactions are stored as a JSON list in `data/prod/transactions.json` (or
`data/demo/transactions.json` with `--demo`). Data files are not tracked by
Git because they hold personal data. JSON is the only storage; CSV and JSON
files from outside are only read, by `validate` and `import`. See `DESIGN.md`
for why.

```json
[
  {
    "id": "T001",
    "date": "2026-09-04",
    "kind": "expense",
    "category": "food",
    "amount": 18.5,
    "currency": "EUR"
  }
]
```

`tests/fixtures/invalid_transactions.json` contains valid and invalid examples.
Loading it shows how invalid records are handled:

```bash
uv run budget --data tests/fixtures/invalid_transactions.json list
```

Three transactions are listed, and three warnings explain which records were
skipped and why.

**When the data file has problems:**

- **Invalid records** (negative amount, unknown category, duplicate id...) are
  skipped with a warning. `list` and `summary` keep working; `add` and
  `interactive` refuse to save until the file is fixed, because saving would
  drop the invalid records.
- **Invalid JSON** (for example a trailing comma) stops every command with
  exit 1 and the line and column of the problem. The file is never modified.


## Checking, importing and analyzing

**Validate.** `budget validate FILE` checks a `.csv` or `.json` file with the
fields `id, date, kind, category, amount, currency` and reports on it. It
never modifies the file and never touches your data. Problems are found at two
levels:

- **The whole file** is rejected, with one message, when it does not exist, is
  not `.csv` or `.json`, is empty, is not valid JSON or not a JSON list, or
  when a CSV header does not have exactly the six columns (in any order). A
  CSV row with more values than columns also rejects the file, because there
  is no way to know which value is the extra one.
- **Each record** is checked with the same rules as the data file (see
  *Validation rules*). An invalid record is listed with its number, its id and
  the reason; it is never corrected. `Record 1` is the first row after the
  header.
- **Duplicate ids:** the first record with an id is kept and every later one is
  reported as `duplicate id`. The program cannot know which one is right, so
  it does not choose.

`tests/fixtures/invalid_transactions.csv` is the sample of invalid cases: a
duplicate id, impossible dates, negative, zero, empty, `abc` and `inf` amounts,
an unknown category, kind and currency, and a wrong id.

```bash
uv run budget validate tests/fixtures/invalid_transactions.csv
```

```text
tests/fixtures/invalid_transactions.csv: 16 record(s), 3 valid, 13 invalid.
  Record 3 (T002): duplicate id
  Record 4 (T003): date must be a real date in YYYY-MM-DD format, got '2026-13-01'
  Record 5 (T004): date must be a real date in YYYY-MM-DD format, got '2026-02-30'
  Record 6 (T005): amount must be > 0, got -45.0
  ...
import accepts only files with no invalid records.
```

```bash
uv run budget validate tests/fixtures/invalid_missing_column.csv
```

```text
error: tests/fixtures/invalid_missing_column.csv is missing column(s): currency. Required columns: id, date, kind, category, amount, currency
```

**Import.** `budget import FILE` runs exactly the same check first, then adds
the transactions:

- **All or nothing:** if any record is invalid, nothing is imported and every
  error is listed (exit 1). Run `validate` first to see the problems without
  trying to import.
- The file's ids are replaced by the next free ids, so they never clash with
  the ones already in use.

**Analyze.** `budget analyze` reads the data file and turns its transactions
into a pandas DataFrame directly; no intermediate CSV file is written.

```text
Monthly totals
                  income  expense  balance
currency month
EUR      2026-09 2620.00  1076.55  1543.45
         2026-10 2500.00  1087.50  1412.50
         2026-11 2500.00  1084.90  1415.10
USD      2026-10  300.00   184.00   116.00

Expenses by category
                  EUR    USD
category
housing       2550.00   0.00
food           317.45  64.00
transport      135.00 120.00
...
```


## Running the tests

```bash
uv run pytest -v
```

Tests use temporary folders and never touch `data/prod/` or `data/demo/`. They
cover validation rules, budget logic, safe saving (including a simulated disk
failure in the middle of a write), backups, checking CSV and JSON files
(missing or unexpected columns, rows with too many or too few values, invalid
records, duplicate ids, missing and empty files), `validate` and `import`, the
first run of each mode, and the pandas analysis. The invalid files used by the
tests are in `tests/fixtures/`.

## Known limitations

- **Amounts use `float`, not `Decimal`.** Totals are rounded to 2 decimals,
  which is enough for a personal budget but not for accounting.
- **Only the first error of each record is reported.** A record with two
  problems shows the second one after the first is fixed.
- **Category and kind are not cross-checked.** `salary` recorded as an
  expense is accepted; remember `--kind income` for income.
- **Future dates are accepted**, so planned transactions can be recorded.
- **No edit or delete command.** Corrections are made by editing the JSON file;
  invalid edits are caught on the next load.
- **Two currencies (EUR, USD)**, shown in separate columns; no exchange rates.
- **Importing the same file twice duplicates its transactions.** Ids are
  renumbered on import, so the program cannot tell a repeated import from new
  transactions.
- **A CSV must have exactly the six columns.** An extra column such as `notes`
  rejects the file; remove it before importing.
- **A CSV row with too many values rejects the whole file**, and the message
  shows pandas' own description of the line. A row with too few values is
  reported as an invalid record instead.

## Project structure

```text
budget-manager/
├── src/budget_manager/
│   ├── models.py       # Transaction schema and allowed values
│   ├── validation.py   # Input rules and error messages
│   ├── services.py     # Budget logic (pure functions)
│   ├── storage.py      # JSON load/save of the data file, backups
│   ├── sources.py      # Read and validate CSV (pandas) and JSON files from outside
│   ├── analysis.py     # Transactions to DataFrame, pandas tables
│   ├── cli.py          # Commands, interactive mode, first run, exit codes
│   └── __main__.py     # Allows `python -m budget_manager`
├── tests/
│   ├── fixtures/       # Invalid CSV and JSON files used by the tests
│   └── test_*.py
├── data/
│   ├── demo/
│   │   └── sample_transactions.csv   # Seed for --demo (tracked by Git)
│   └── prod/                         # Your real data (created on first run, not tracked)
├── DESIGN.md           # Design decisions and trade-offs
├── AI_DISCLOSURE.md    # How AI assistance was used
└── pyproject.toml
```