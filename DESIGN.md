# Design

## Main decision: JSON storage instead of CSV

Transactions are stored as a JSON list in `data/prod/transactions.json`, although the
course template uses `sample_transactions.csv`. JSON keeps native types (numbers
stay numbers, so `amount` needs no conversion on load), maps directly to the
`Transaction.to_dict()` structure, and leaves room for nested data in later
practices (the API in Practice 2 will speak JSON anyway). The trade-off is
fragility: in CSV a broken line affects one row, while in JSON a single syntax
error (a trailing comma) makes the whole file unreadable. The program handles
this explicitly: a corrupt file is reported as an error and never treated as an
empty list, because saving after that would erase all the data. Writes go to a
temporary file that replaces the original in one step, so an interrupted save
cannot leave a half-written file.

## Practice 2: the two decisions asked for

- **Architectural choice: one gate for files from outside, one adapter to
  pandas.** Every CSV or JSON file goes through `sources.validate_source`, and
  every report is built from `analysis.transactions_to_frame`. The data file
  and an outside file therefore become the same `list[Transaction]` before
  pandas sees them, so `analyze` and `analyze --file` produce exactly the same
  reports (a test compares both outputs; `analyze --file` only adds a first
  line with the file's record counts, valid and invalid, because an outside
  file may have rows that were left out). The alternative allowed by the
  practice, exporting the JSON to a CSV and reading that CSV, was the first
  version and was replaced; see *Data flow*.
- **Cleaning decision: invalid records are reported and left out, never
  corrected.** A record with an impossible date, a non-positive or
  non-numeric amount, an unknown category, kind or currency, or a repeated id
  is listed with the reason and excluded from the analysis; the file is not
  modified. Guessing a correction (for example turning `-45` into `45`, or
  `2026-13-01` into some real date) would put invented numbers into the
  totals. For a repeated id every copy is rejected, because the program
  cannot know which one is right. See *Cleaning files from outside* for the
  details.

## Layers

| Module | Responsibility | Does not |
| --- | --- | --- |
| `models.py` | Transaction schema and allowed values | Read files, print, validate |
| `validation.py` | Turn raw input into clean values or a clear `ValueError` | Fix ambiguous data silently |
| `services.py` | Pure budget logic: ids, adding, importing, filtering, summaries | Touch files, print or ask for input |
| `storage.py` | Load and save the JSON data file, back it up | Contain budget rules, read files from outside |
| `sources.py` | Read CSV (with pandas) and JSON files from outside, check their structure, validate every record | Write anything, fix invalid data |
| `analysis.py` | Turn validated transactions into a DataFrame, filter it, build the reports and export them as CSV | Read files, validate, print |
| `cli.py` | Arguments, prompts, first run, output and exit codes | Calculate anything |

Both interfaces (command mode and interactive mode) call the same validation,
services and storage, so a transaction follows the same rules however it is
entered. Services are pure functions, which makes them testable without files.

## Policy decisions

- **Unknown categories are rejected, not mapped to `other`.** Cleaner data at
  the cost of more friction when entering a transaction; the error message lists
  the allowed categories so the user can correct it.
- **The category must fit the kind.** Income categories are `salary` and
  `other`; expense categories are `food`, `transport`, `housing`,
  `entertainment`, `health` and `other` (`models.INCOME_CATEGORIES`,
  `EXPENSE_CATEGORIES`; `CATEGORIES` is their union). Practice 1 deliberately
  did not cross-check them and listed it as a known limitation, to keep each
  field's rule independent. The most common mistake that allowed was
  `add 2500 --category salary` without `--kind income`: kind defaults to
  `expense`, so a salary silently became an expense and the balance was wrong
  by twice its amount. `validation.validate_category_for_kind` runs after the
  field validators in both wrappers, `parse_record` and
  `services.add_transaction`, so `add`, `interactive`, `import`,
  `analyze --file` and loading the data file all apply it. `other` belongs to
  both lists, for income or expenses that fit no category. (Rule adapted from
  Ritesh's version.)
- **Input is normalized, never corrected.** `" Food "` becomes `food` and `eur`
  becomes `EUR`, because there is only one possible meaning. A negative amount
  or an impossible date is rejected, because any correction would be a guess.
- **Amounts are always positive; `kind` gives the sign.** This avoids two ways
  of writing the same expense (`-18.5` as expense vs `18.5` as expense).
- **Amounts have at most 2 decimal places.** An amount such as `10.999` is
  rejected, not rounded: rounding would change the number the user typed, and
  a third decimal usually means a typing or export mistake. The decimals are
  counted on the text form with `Decimal(...).normalize()`, so a float loaded
  from JSON is checked as it is written, and trailing zeros (`10.50`) do not
  count. (Rule adapted from Ritesh's version; Felipe's has it too.)
- **Invalid records are skipped and reported when loading.** `list` and
  `summary` keep working with the valid records and show a warning for each
  skipped one.
- **Commands that write refuse to run if the file has invalid records.**
  Saving rewrites the whole file from the valid records only, so it would
  silently delete the invalid ones. The user must fix the file first (exit 1).
- **File problems and input problems are different errors.** `StorageError`
  (exit 1) is deliberately not a subclass of `ValueError` (exit 2), because
  `json.JSONDecodeError` is a `ValueError` and a corrupt file would otherwise be
  reported as a user typing mistake.
- **Currencies are summarized separately, never converted.** CAD, CHF, EUR,
  JPY and USD are accepted, but adding them would give a meaningless total, and
  a fixed exchange rate would be a guess that goes stale. `summarize()` always
  groups by currency and returns one summary per currency, so there is no way
  to get a mixed total by accident. `summary` shows one column per currency;
  a category with no expenses in a currency shows `0.00` there.
- **Dates are stored as `YYYY-MM-DD` text, not `datetime.date`.** The model
  matches the JSON file with no conversion, and ISO text sorts and filters by
  month with `startswith`. The cost is that the type itself does not guarantee
  a valid date; only creating transactions through validation does.
- **Ids are generated as the highest existing number + 1**, not the count of
  transactions, so deleting a record can never produce a duplicate id. The
  cost is that deleting the highest id lets the next `add` reuse it, so an id
  in an old export may later name a different transaction; never reusing ids
  would need a stored counter, and was left out.
- **Delete by id, not undo.** The other team versions have an `undo` that
  removes the last record. Undo cannot fix an older mistake, and after an
  import it would remove only one of the imported rows. `delete ID` can fix
  any transaction, and with no edit command it is also how a transaction is
  corrected (delete, then add again). `services.remove_transaction` returns a
  new list, like `add_transaction`. Every delete first copies the data file
  to `backups/deletes/` with `storage.backup` and an explicit destination, so
  a deleted transaction can always be recovered by hand; that folder is
  separate so the rotation of `budget backup` never removes these copies,
  and the name has microseconds so two deletes never collide. If the copy
  fails, nothing is deleted. (Idea from the undo command in Ritesh's, Adam's
  and Shafira's versions.)
- **Validation lives outside the class.** `Transaction` does not validate in
  `__init__`, because `validation.py` imports `models.py` to build transactions
  and the reverse import would be circular. The rule is enforced by design:
  transactions are created only through `parse_record` or `add_transaction`.

## Data flow: one storage, one gate for files from outside

    CSV or JSON file (from outside, optional)
          |
          v
    sources.validate_source ----------> validate: report only, writes nothing
          |                \
          |                 \  analyze --file: valid records only
          | import: only     \
          | if every record   \
          | is valid           \
          v                     v
    transactions.json -------> analysis.transactions_to_frame
          ^       |    analyze          |
          |       |                     v
          |       |            filter_frame (--month, --category)
          |       |                     |
          |       |                     v
          |       |            overview, monthly_summary, category_ranking
          |       |                     |
          |       |                     +--> screen
          |       |                     +--> --export FOLDER: one CSV per report
          |       |
          |       +--> list, summary, backup (read only)
          |
    add / interactive

- **JSON is the only storage.** Every command reads and writes
  `transactions.json`. Most data is expected to be entered with `add` or
  `interactive`, starting from an empty file; `import` is an optional way to
  bring in transactions that already exist elsewhere. Files from outside are
  only read, never modified.
- **One gate for files from outside.** `validate`, `import` and the demo
  first run all call `sources.validate_source`, so a file that passes
  `validate` is exactly a file that `import` accepts. CSV and JSON both become
  a list of dicts and go through `parse_record`, so a rule cannot apply to one
  format and not the other.
- **pandas reads the transactions through an adapter, not a CSV copy.** The
  practice allows either. The first version exported `transactions.csv` on
  every `analyze` and read it back with pandas. It was replaced by
  `analysis.transactions_to_frame`, which builds the DataFrame from the
  validated transactions in memory: the CSV was a second copy written only to
  be read back, and once files from outside had their own validation there
  was no reason to go through a file. Transactions from the data file and from
  a validated file are the same `list[Transaction]`, so this function is the
  only place where data becomes a DataFrame, and every report works the same
  whatever the data came from.
- **Demo and real data live in separate folders** (`data/demo/`,
  `data/prod/`) with the same file names. `--demo` only changes the folder, so
  switching to real data means dropping the flag, not cleaning sample records
  out of the real file.
- **Import is all or nothing.** One invalid row cancels the whole import, for
  the same reason invalid records block saving: a partial import would drop
  data silently. Imported ids are renumbered after the existing ones, because
  the ids in a file only identify rows within that file.
- **The first run never waits for input in command mode.** `add`, `list` or
  `summary` may run from scripts, so they create the file and print a hint;
  only `interactive`, where a person is typing, asks a question.
- **pandas is imported only where it is used**: inside the function that reads
  a CSV and inside `analyze`. It takes a moment to load, and `add`, `list` and
  `summary` do not need it.

## Cleaning files from outside

- **A problem that affects every row rejects the file; a problem in one row
  rejects that row.** A CSV has one header for all its rows, so a missing or
  repeated column is reported once for the whole file instead of once per
  row. In JSON every object carries its own keys, so a missing or unexpected
  field is a problem of that record only, and the other records can still be
  valid.
- **CSV headers are read leniently, JSON records strictly.** Spaces around a
  column name are removed before checking it, and extra columns (a `note`
  column, or the `Unnamed: N` column pandas creates from a trailing comma) are
  dropped with a notice, because spreadsheets add them routinely and the six
  required values are still unambiguous. A repeated column (also after
  removing spaces) rejects the file, because the program cannot know which
  one holds the value; the raw header is read separately for this check,
  because pandas silently renames a repeated `amount` to `amount.1`. JSON
  records stay strict: an extra field means the record was not written by
  this program or was edited by hand, so `parse_record` rejects it. (Header
  spaces adapted from Ritesh's version; ignoring extra columns from Ritesh's,
  Adam's, Isabel's and Shafira's.)
- **Notices are not errors.** `validate_source` returns
  `(transactions, errors, notices)`. A notice describes what was left out of a
  valid file; it is printed on stderr as `notice: ...`, is never counted as an
  invalid record, and never makes `import` refuse the file.
- **pandas reads every CSV value as text** (`dtype=str`, `keep_default_na=False`).
  Otherwise pandas would interpret the values first: an empty amount would
  become `NaN` and `abc` would make the whole column text. Reading text means
  `validation.py` sees exactly what is written and its message can quote it.
- **A row with more values than columns rejects the file.** pandas only warns
  when this happens in the first row and drops the extra values; the warning is
  turned into an error, because there is no way to know which value is the
  extra one. A row with fewer values leaves its last cells empty, and that
  record is reported as invalid.
- **Duplicate ids reject every copy.** If an id is used by more than one
  record, each of them is reported (`duplicate id T002, every copy is rejected
  (records 2, 3)`), not only the later ones. The first version kept the first
  copy, but "first in the file" is not evidence that it is the right one, and
  keeping it silently put one of two conflicting records into the totals.
  Ids are compared as `validate_id` cleans them (spaces removed, case kept),
  and a copy that is invalid for another reason still counts, because its id
  is still taken. The same `storage.parse_records` checks the data file, so a
  hand-edited `transactions.json` with a repeated id makes the write commands
  refuse to save until it is fixed. Because import is all or nothing, a file
  with a duplicate cannot be imported until the user resolves it. (Policy
  adapted from the team's other versions: Ritesh, Adam, Isabel and Shafira.)

## Reports and export

- **Filter first, then build every report.** `filter_frame` runs once, and the
  overview, monthly summary and ranking are all built from the rows that are
  left. The screen and the exported files therefore always show the same
  selection.
- **Currency is always part of the grouping.** `overview` groups by
  `currency`, `monthly_summary` by `currency` and `month`, `category_ranking`
  by `currency` and `category`. There is no code path that adds two currencies.
- **The percentage denominator is the total expenses of the same currency.**
  It is computed with `groupby(level="currency").transform("sum")`, so each
  row is divided by its own currency's total, and `analyze` prints those
  totals above the ranking. Only categories with expenses have a row, so the
  total is never 0 inside the ranking. A currency with no expenses has no rows,
  and `analyze` shows `N/A` for it instead of dividing.
- **Income and expenses are separate columns**, and a group with only one kind
  still gets both (`reindex` with 0). The balance is income minus expenses of
  the same group.
- **Exported files use the DataFrame index as their first columns**
  (`currency`, `month`, `category`, `id`, `record`), so every column has a
  name without renaming anything.
- **The skipped records are exported too, as `invalid_rows.csv`.** The screen
  shows them as warnings, but a warning is gone once the terminal is closed,
  and the exported reports alone do not say that some records were left out.
  `cmd_analyze` passes the same error messages it printed to
  `export_reports`, and `analysis.split_error_message` turns each
  `Record N (ID): reason` into a row, so there is still one source of truth
  for the messages. The file is written even when nothing was skipped
  (header only): an export is always the same five files, and an empty
  `invalid_rows.csv` positively says "nothing was left out". (Adapted from
  Ritesh's version.)
- **The exported `transactions.csv` uses the input format.** It can be checked
  with `validate`, imported, or analyzed again with `--file`; a test exports
  it and validates it back.
- **The analyzed file is never overwritten.** All five target paths are
  compared with the analyzed file (after `resolve()`) before anything is
  written; a match stops the export with exit 2 and writes nothing. Earlier
  reports with the same names are replaced, because they can be generated
  again. The export happens before the tables are printed, so an error is
  shown before any output.

## Backup failure policy

- The data file is copied byte for byte with `shutil.copy2`, not rewritten from
  memory, so the backup is identical to what was on disk.
- Each backup is verified (same bytes, readable JSON) before anything else
  happens. If verification fails, the bad copy is removed and the command
  exits with code 1.
- Without a destination, backup names include the timestamp to the second.
  With a destination (`budget backup backup.json`, as in the course example),
  that exact file is used. In both cases an existing file is never overwritten.
- Only after a successful verification are old backups removed, keeping the
  newest 7 by default (`--keep`). The newest backup is never deleted.
- A missing data file is an error (exit 1), not an empty backup.