# Budget Manager

A command-line personal budget manager. Record income and expenses by category,
store them in a local JSON file, get summary reports (total expenses, remaining
balance and a breakdown by category), check and import existing data from CSV
or JSON, and analyze it month by month with pandas.

Every input is validated before it is saved: amounts must be positive with at
most 2 decimals, categories and currencies must come from an allowed list, and
dates must be real ISO dates.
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
uv run budget delete T028
uv run budget --help
uv run budget validate data/demo/sample_transactions.csv
uv run budget import data/demo/sample_transactions.csv
uv run budget analyze
uv run budget analyze --month 2026-10 --category food
uv run budget analyze --file data/demo/sample_transactions.csv --export examples/all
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
| `delete ID` | Deletes one transaction by id, after asking for confirmation and making a backup in `backups/deletes/` | `--yes` (do not ask, for scripts) |
| `validate FILE` | Checks a CSV or JSON file and lists every invalid record. Writes nothing | |
| `import FILE` | Validates a CSV or JSON file and adds its transactions (all or nothing) | |
| `analyze` | Overview, monthly summary and expense ranking with percentages, per currency (pandas) | `--file FILE`, `--month YYYY-MM`, `--category C`, `--export FOLDER` |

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
| 2 | Invalid input | Negative amount, unknown category, impossible date, an `--export` folder that would overwrite the analyzed file, `delete` of an id that does not exist |

Errors and warnings are printed to stderr, so normal output can be redirected
cleanly.

## Validation rules

| Field | Rule | Normalized |
| --- | --- | --- |
| `amount` | Number greater than 0, with at most 2 decimal places (`10.999` is rejected; `10.50` and `10.500` are fine, trailing zeros do not count). The sign comes from `kind`. | Text such as `"18.5"` becomes `18.5` |
| `kind` | `expense` or `income` | Lowercase, spaces removed |
| `category` | Must fit the `kind`. Income: `salary`, `other`. Expense: `food`, `transport`, `housing`, `entertainment`, `health`, `other` | Lowercase, spaces removed |
| `currency` | `CAD`, `CHF`, `EUR`, `JPY`, `USD` | Uppercase, spaces removed |
| `date` | A real date in exactly `YYYY-MM-DD` format | Spaces removed |
| `id` | `T` followed by digits, generated automatically | Not changed |

Input is normalized, never corrected: `" Food "` is accepted as `food`, but a
negative amount or `2026-13-01` is rejected with a message explaining why.

The category is checked against the kind, so `kind` is not optional for income:

```bash
uv run budget add 2500 --category salary
```

```text
error: category 'salary' is not an expense category; use one of: entertainment, food, health, housing, other, transport
```

`uv run budget add 2500 --category salary --kind income` is accepted. `other`
fits both kinds.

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
  skipped with a warning. `list` and `summary` keep working; `add`,
  `interactive`, `import` and `delete` refuse to save until the file is fixed,
  because saving would drop the invalid records.
- **Invalid JSON** (for example a trailing comma) stops every command with
  exit 1 and the line and column of the problem. The file is never modified.


## Deleting a transaction

```bash
uv run budget delete T028
```

```text
Delete T028  2026-12-11  expense  food  -18.50 EUR? [y/N] y
Deleted T028 (backup: backups/deletes/transactions-20261211-153012-123456.json)
```

- Only `y` or `yes` (any case) deletes. Any other answer, Enter, Ctrl+C or
  Ctrl+D prints `Nothing was deleted.` and exits with 0. `--yes` skips the
  question.
- Before saving, the data file is copied to `backups/deletes/`, with the
  timestamp to the microsecond in the name. These copies are kept apart from
  `budget backup`, so its `--keep` rotation never removes them. If the copy
  fails, nothing is deleted (exit 1).
- An id with the wrong format, or one that no transaction has, is invalid
  input (exit 2); the data file is not touched.
- Like the other commands that save, `delete` refuses to run while the data
  file has invalid records.

## Checking and importing files

**Validate.** `budget validate FILE` checks a `.csv` or `.json` file with the
fields `id, date, kind, category, amount, currency` and reports on it. It
never modifies the file and never touches your data. Problems are found at two
levels:

- **The whole file** is rejected, with one message, when it does not exist, is
  not `.csv` or `.json`, is empty, is not valid JSON or not a JSON list, or
  when a CSV header is missing one of the six columns or has a column twice.
  A CSV row with more values than columns also rejects the file, because
  there is no way to know which value is the extra one.
- **CSV columns:** the six columns can be in any order, and spaces around a
  column name are ignored (` amount` is `amount`). Any other column, such as
  `note` or the unnamed column a trailing comma creates, is dropped with a
  notice on stderr, for example `notice: ignored column(s): note`. A notice is
  not an error: the file is still valid, and `import` accepts it. JSON stays
  strict: a record with an extra field is an invalid record.
- **Each record** is checked with the same rules as the data file (see
  *Validation rules*). An invalid record is listed with its number, its id and
  the reason; it is never corrected. `Record 1` is the first row after the
  header.
- **Duplicate ids:** if an id appears in more than one record, **every copy**
  is rejected, not only the later ones, and each message lists all the records
  that share it. The program cannot know which one is right, so it does not
  choose. Ids are compared after removing spaces around them, so `T002` and
  ` T002 ` are the same id.

`tests/fixtures/invalid_transactions.csv` is the sample of invalid cases: a
duplicate id, impossible dates, negative, zero, empty, `abc` and `inf` amounts,
an unknown category, kind and currency, and a wrong id.

```bash
uv run budget validate tests/fixtures/invalid_transactions.csv
```

```text
tests/fixtures/invalid_transactions.csv: 16 record(s), 2 valid, 14 invalid.
  Record 2 (T002): duplicate id T002, every copy is rejected (records 2, 3)
  Record 3 (T002): duplicate id T002, every copy is rejected (records 2, 3)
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

## Analyzing with pandas

`budget analyze` gives the same reports whatever the data comes from:

| Source | Command | Records used |
| --- | --- | --- |
| Your data file | `budget analyze` (or `budget --demo analyze`) | Valid records of `transactions.json` |
| Any CSV or JSON file | `budget analyze --file FILE` | Valid records of FILE. Invalid ones are listed as warnings and left out; the file is not modified |

Both go through `analysis.transactions_to_frame`, which turns the validated
transactions into a pandas DataFrame in memory; no intermediate file is
written.

| Option | Effect |
| --- | --- |
| `--month YYYY-MM` | Only that year-month |
| `--category C` | Only that category |
| `--export FOLDER` | Also writes every report as a CSV file in FOLDER |

The filters can be combined and apply to every report, including the
exported files. A wrong month or category is invalid input (exit 2).

### Reports

Every amount and percentage is calculated **separately for each currency**:
different currencies are never added together.

| Report | Content |
| --- | --- |
| Overview | Per currency: number of transactions, income, expenses, balance |
| Monthly summary | Per currency and year-month: income, expenses, balance |
| Expense ranking | Per currency: expenses by category, highest first, with `rank` and `share_pct` |

`share_pct` is the category's share of the **total expenses of the same
currency**. The program prints that denominator above the ranking. If a
currency has no expenses in the selection, there is nothing to divide by, and
its share is shown as `N/A`.

### Analysing a supplied file

```bash
uv run budget analyze --file data/demo/sample_transactions.csv
```

```text
data/demo/sample_transactions.csv: 27 record(s), 27 valid, 0 invalid
Analysis of data/demo/sample_transactions.csv (all transactions)

Overview
          transactions  income  expenses  balance
currency
EUR                 24 7620.00   3248.95  4371.05
USD                  3  300.00    184.00   116.00

Monthly summary
                  income  expenses  balance
currency month
EUR      2026-09 2620.00   1076.55  1543.45
         2026-10 2500.00   1087.50  1412.50
         2026-11 2500.00   1084.90  1415.10
USD      2026-10  300.00    184.00   116.00

Expense ranking
share_pct = category expenses / total expenses of the same currency (EUR 3248.95; USD 184.00)
                        rank  expenses  share_pct
currency category
EUR      housing           1   2550.00      78.49
         food              2    317.45       9.77
         transport         3    135.00       4.16
         entertainment     4    116.50       3.59
         health            5    115.00       3.54
         other             6     15.00       0.46
USD      transport         1    120.00      65.22
         food              2     64.00      34.78
```

A file with invalid records is still analyzed, using only its valid ones:

```bash
uv run budget analyze --file tests/fixtures/invalid_transactions.csv
```

It starts with the counts, the same ones `validate` gives:

```text
tests/fixtures/invalid_transactions.csv: 16 record(s), 2 valid, 14 invalid
```

Then it prints 14 `warning: skipped ...` lines and `14 invalid record(s) left
out of the analysis; tests/fixtures/invalid_transactions.csv was not
modified.` on stderr, and the reports for the 2 valid records. The counts are
for the whole file, before `--month` or `--category` are applied.

### Filtering transactions

```bash
uv run budget analyze --file data/demo/sample_transactions.csv --month 2026-10
uv run budget analyze --file data/demo/sample_transactions.csv --category food
uv run budget analyze --file data/demo/sample_transactions.csv --month 2026-10 --category food
```

```text
data/demo/sample_transactions.csv: 27 record(s), 27 valid, 0 invalid
Analysis of data/demo/sample_transactions.csv (month 2026-10, category food)

Overview
          transactions  income  expenses  balance
currency
EUR                  3    0.00    117.50  -117.50
USD                  1    0.00     64.00   -64.00
...
```

With a category filter, the balance is that category's income minus its
expenses, so it is negative for an expense category. A filter on a category
with no expenses shows the `N/A` case:

```bash
uv run budget analyze --file data/demo/sample_transactions.csv --category salary
```

```text
...
Expense ranking
share_pct = category expenses / total expenses of the same currency (EUR 0.00, share N/A)
No expenses.
```

### Exporting the reports

```bash
uv run budget analyze --file data/demo/sample_transactions.csv --export examples/all
uv run budget analyze --file data/demo/sample_transactions.csv --month 2026-10 --category food --export examples/2026-10-food
```

Each export writes five CSV files. The first columns are the groups
(`currency`, `month`, `category`) and every column has a name:

| File | Columns |
| --- | --- |
| `overview.csv` | `currency, transactions, income, expenses, balance` |
| `monthly_summary.csv` | `currency, month, income, expenses, balance` |
| `category_ranking.csv` | `currency, category, rank, expenses, share_pct` |
| `transactions.csv` | `id, date, kind, category, amount, currency`: the transactions behind the reports |
| `invalid_rows.csv` | `record, id, reason`: the records skipped in this run |

`transactions.csv` has the same format as an input file, so it can be checked
again with `validate`, imported, or analyzed with `--file`.

`invalid_rows.csv` lists every record left out of the analysis: from the file
with `--file`, or from the data file without it. It is the same list as the
`warning: skipped ...` lines, one row per record, for example
`2,T002,"duplicate id T002, every copy is rejected (records 2, 3)"`. It is
written every time, with only the header when nothing was skipped, so an
export always has the same five files. The skipped records are not filtered
by `--month` or `--category`: an invalid record may not have a valid date or
category to filter by. When the selection has no transactions at all,
nothing is exported, as before.

```bash
uv run budget analyze --file tests/fixtures/invalid_transactions.csv --export reports/invalid
```

```text
record,id,reason
2,T002,"duplicate id T002, every copy is rejected (records 2, 3)"
3,T002,"duplicate id T002, every copy is rejected (records 2, 3)"
4,T003,"date must be a real date in YYYY-MM-DD format, got '2026-13-01'"
...
```

The export **never overwrites the analyzed file**: if one of the five names
would replace it, nothing is written and the command stops with exit 2.
Reports already in the folder with the same names are replaced, since they
can always be generated again.

The two commands above produced the files in [`examples/`](examples/).

## Interpretation of the sample data

From `uv run budget analyze --file data/demo/sample_transactions.csv`:

- **Housing is 78.49% of EUR spending** (2550.00 of 3248.95 EUR). The next
  category, food, is only 9.77%, so housing dominates the budget: reducing any
  other category would change the total very little.
- **57.4% of EUR income was kept** (balance 4371.05 of 7620.00 EUR income), and
  monthly EUR expenses are very stable: 1076.55, 1087.50 and 1084.90, a range
  of less than 11 EUR across the three months.

**Limitation:** the sample covers only three months (September to November
2026) of sample data, not real spending, and USD has only three transactions, all in October.
The USD figures (65.22% transport) describe three records, not a spending
pattern, and since currencies are never converted, EUR and USD cannot be
compared or combined.


## Running the tests

```bash
uv run pytest -v
```

Tests use temporary folders and never touch `data/prod/` or `data/demo/`. They
cover validation rules, budget logic, safe saving (including a simulated disk
failure in the middle of a write), backups, checking CSV and JSON files
(missing, repeated and extra columns, column names with spaces, rows with
too many or too few values, invalid
records, duplicate ids, missing and empty files), `validate` and `import`,
`delete` (confirmation, backup, refusals), the
first run of each mode, and the pandas analysis.

The analysis tests use five transactions whose results can be checked by
hand, and cover the cases the practice asks for:

| Case | Example tests |
| --- | --- |
| Normal summary | `test_overview_per_currency`, `test_monthly_summary_per_currency_and_month`, `test_category_share_uses_the_total_of_its_own_currency` |
| Filter | `test_filter_by_month_and_category`, `test_analyze_with_filters` |
| Boundary | `test_only_income_has_zero_expenses_and_no_ranking`, `test_analyze_shows_na_when_there_are_no_expenses`, `test_analyze_filter_without_matches` |
| Invalid data | `test_invalid_csv_reports_every_bad_row`, `test_missing_column_rejects_the_file`, `test_analyze_file_skips_invalid_records` |
| Export and read back | `test_exported_reports_read_back_with_the_same_values`, `test_exported_transactions_are_a_valid_source_again`, `test_export_never_overwrites_the_analyzed_file` |

The invalid files used by the tests are in `tests/fixtures/`.

## Known limitations

- **Amounts use `float`, not `Decimal`.** Totals are rounded to 2 decimals,
  which is enough for a personal budget but not for accounting.
- **Only the first error of each record is reported.** A record with two
  problems shows the second one after the first is fixed.
- **Future dates are accepted**, so planned transactions can be recorded.
- **No edit command.** Delete the transaction and add it again, or edit the
  JSON file by hand: the next command re-validates it and refuses to write
  while it has invalid records.
- **Deleting the highest id lets the next `add` reuse it**, because `next_id`
  is the highest id + 1. An id in an old export may therefore later name a
  different transaction.
- **Five currencies (CAD, CHF, EUR, JPY, USD)**, shown in separate columns; no
  exchange rates. Every currency, JPY included, accepts up to 2 decimals.
- **Importing the same file twice duplicates its transactions.** Ids are
  renumbered on import, so the program cannot tell a repeated import from new
  transactions.
- **Extra CSV columns are dropped, not imported.** A `note` column is
  reported in a notice and its values are lost; the data file has only the
  six fields.
- **A CSV row with too many values rejects the whole file**, and the message
  shows pandas' own description of the line. A row with too few values is
  reported as an invalid record instead.
- **`summary` and `analyze` overlap.** `summary` (Practice 1, plain Python)
  shows totals per currency; `analyze` (pandas) adds the transaction count,
  the monthly summary, the ranking with percentages and the category filter.
- **Exported reports replace earlier ones with the same names** in the chosen
  folder. Use a different folder to keep several exports.

## Project structure

```text
budget-manager/
├── src/budget_manager/
│   ├── models.py       # Transaction schema and allowed values
│   ├── validation.py   # Input rules and error messages
│   ├── services.py     # Budget logic (pure functions)
│   ├── storage.py      # JSON load/save of the data file, backups
│   ├── sources.py      # Read and validate CSV (pandas) and JSON files from outside
│   ├── analysis.py     # Transactions to DataFrame, pandas reports, CSV export
│   ├── cli.py          # Commands, interactive mode, first run, exit codes
│   └── __main__.py     # Allows `python -m budget_manager`
├── tests/
│   ├── fixtures/       # Invalid CSV and JSON files used by the tests
│   └── test_*.py
├── data/
│   ├── demo/
│   │   └── sample_transactions.csv   # Seed for --demo (tracked by Git)
│   └── prod/                         # Your real data (created on first run, not tracked)
├── examples/           # Reports exported from the sample data (see "Exporting the reports")
│   ├── all/
│   └── 2026-10-food/
├── DESIGN.md           # Design decisions and trade-offs
├── AI_DISCLOSURE.md    # How AI assistance was used
└── pyproject.toml
```

## Submission (Practice 2)

Version to assess: commit
[`5556434`](https://github.com/gadeamonda/budget-manager/commit/55564344fd2085fbef792c53000858c5e1074906)
on `main` (merge of pull request #4), also tagged `practice-2`.
The tag `practice-2` marks the assessed version; later commits on `main` are
post-submission changes for the team's final version (see AI_DISCLOSURE.md).

Checked before submitting in a fresh clone of that commit: `uv sync`,
`uv run pytest` (126 passed), and every `validate` and `analyze` command in
this README.

## Final version (team presentation)

The version the team presents is tagged `final-version`
(commit [`0b7cdbf`](https://github.com/gadeamonda/budget-manager/commit/0b7cdbfe02ed0eec7459bef0028e5a4fd4538056)).
It keeps this project as the base and adds rules taken from the other team
members' versions, one pull request each (#5 to #11, and #14): every copy of a
duplicated id is rejected, amounts have at most 2 decimals, the category must
fit the kind, CSV headers with spaces are read and extra columns are ignored
with a notice, `--export` also writes `invalid_rows.csv`, `analyze --file`
starts with the record counts, and `delete ID` removes a transaction after
confirmation and a backup, and JPY, CHF and CAD are accepted as currencies.
`uv run pytest`: 196 passed.