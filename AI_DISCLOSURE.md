# AI Disclosure

I acknowledge the use of Claude (Anthropic, https://claude.ai) to plan, write,
explain and test this project. Most of the code was written by the AI; I made
the design decisions, wrote part of the validation layer, ran and checked every
module, and rejected or changed suggestions that did not fit the course.

## How AI was used, file by file

| File | Who wrote it | My part |
| --- | --- | --- |
| `models.py` | AI | Rejected the first version (it used `@dataclass`, not covered in class) and asked for a hand-written class; chose to keep `date` as text |
| `validation.py` | Mixed | I wrote `validate_kind` and `validate_category` following the pattern of `validate_amount`; the AI reviewed them and found a bug in my first `validate_kind` (non-text input crashed with `UnboundLocalError` instead of a clear `ValueError`). The AI wrote `validate_amount`, `validate_currency`, `validate_date`, `validate_id`, `validate_month` and `parse_record`, explaining each step |
| `services.py` | AI | Asked how income is recorded and decided not to cross-check category and kind |
| `storage.py` | AI | Reviewed the safe-write and backup logic against the File I/O session notebook |
| `cli.py`, `__main__.py` | AI | Asked for an interactive mode after we noticed the syllabus requires entering several transactions without restarting the program |
| `tests/` | AI | Ran all tests; the AI also broke the code on purpose to show each test can fail |
| `README.md`, `DESIGN.md` | AI, from my decisions | Checked that they describe the code as it is |
| Project setup (uv, WSL, Git) | Me, guided by AI | Fixed the missing `[project.scripts]` entry with the AI's help |

## Decisions that were mine

- JSON instead of CSV for storage (the AI recommended CSV).
- No `@dataclass`, because we have not covered it in class.
- Two interfaces: command mode and interactive mode.
- Not checking that a category matches its kind (accepted as a known limitation).
- Not committing the real data file.
- One data source: JSON stays the storage (the AI first suggested reading the
  course CSV directly). pandas first read a CSV rebuilt on every `analyze`;
  I later replaced it with an adapter when I separated validation from
  analysis.
- Files from outside are always validated before they are imported, with the
  same check that `validate` runs on its own.
- Supporting USD with one summary function that always returns every currency,
  shown as one column per currency.
- Separate `data/demo/` and `data/prod/` folders, and the first-run behaviour:
  import a CSV or JSON file, or start from an empty file.

## Prompts used (summarized)

- "Let's continue the budget-manager project" / "let's do models, validation,
  services, storage, cli" (one module at a time).
- "Let's do validate_amount first so I can see how it is and extrapolate to the
  others", then I wrote the next validators and asked for a review.
- Concept questions: why the class has no `self` parameters with `@dataclass`,
  what `{value!r}` does, whether `1` or `0` would be rejected, where `argparse`
  and `input()` act, where the data is stored, what happens with income.
- "Let's clarify what the project is about for the README", "complete the
  README", "give me the design document".

## How I checked the output

- Ran each module in the terminal before committing it (`uv run python -c ...`
  and the `budget` commands with a test data file).
- Ran the full test suite with `uv run pytest`.
- Compared the requirements with the syllabus (Session 10) and the course
  slides; this is how the missing interactive loop was detected.
- Asked for explanations of every part I did not understand, so I can explain
  each design decision myself.

## What I would not trust without checking

The AI produced working code quickly, but its first proposals did not always
fit the course: it used tools we have not seen (`@dataclass`) and its first
plan only had command mode, which did not meet the "multiple entries without
restarting" requirement. AI output needed to be checked against the course
requirements, not just against whether it runs.

## Practice 2: import, two currencies and pandas analysis

Branches `feature/analysis-pandas` (merged in PR #3) and
`feature/pandas-reports`. This part was done as practice for working with Git
and GitHub: one branch per stage, small commits, each one checked before the
next step.

### How the work was split

| Part | Who wrote it | My part |
| --- | --- | --- |
| Two currencies (`models.py`, `services.summarize`, `summary` columns) | AI, step by step | Asked how a mixed EUR/USD summary would work, chose one function over two, asked for one column per currency; typed each change and ran the tests |
| `import` (`storage.read_import_file`, later replaced by `sources.py`; `services.import_transactions`) | AI | Decided that import must accept both CSV and JSON and end in the same JSON file |
| Demo and prod folders, first run (`cli.py`) | AI, from my idea | Proposed `data/demo` and `data/prod`, and that a real first run should offer an import or start empty |
| `export_csv`, `analysis.py`, `analyze` | AI | Chose to rebuild the analysis CSV on every run instead of keeping a second copy (later removed, see below) |
| `sources.py`, `validate` command, `import` using the same check | AI | Defined the pipeline: the app's data file on one side, CSV or JSON files from outside on the other, one tool to validate a file and one to analyze it. Asked what happens when a JSON file has the wrong structure, as with a CSV with missing columns |
| `analysis.transactions_to_frame` (replaces `export_csv`) | AI, from my decision | Realised that converting the JSON to CSV again was no longer needed once validation and analysis were separate; typed the change in four commits and checked that the tests passed after each one |
| Reports in `analysis.py`: `filter_frame`, `overview`, `monthly_summary`, `category_ranking` | AI | Compared the practice requirements with the program and asked for what was missing (count of transactions, ranking per currency, percentage with N/A, filters); typed the code in three commits |
| `analyze --month`, `--category`, `--file` (`cli.py`) | AI, from my requirement | Required that a file from outside could be analyzed with the same capability as my own data file |
| `analysis.export_reports`, `analyze --export` | AI, from my requirement | Required that any report could be exported, not only the two the practice asks for; typed the code in two commits |
| Tests (`test_sources.py`, `test_cli.py`, `test_analysis.py`, new tests in the others) | AI | Ran them after every step; fixed my own mistakes when they failed |
| `examples/` | AI ran the two `--export` commands shown in the README | Checked the files |
| `README.md`, `DESIGN.md`, interpretation of the sample data | AI, from my decisions | Corrected the data flow: the first draft implied data always comes from an import, but most data is entered from scratch with `add`. Reviewed the rest |
| Git (branch, staging, commits, push) | Me, guided by AI | Learned to stage files before committing and to keep one change per commit |

### Problems found while checking

- The AI's checks found two bugs in existing code: amounts such as `inf` and
  `nan` were accepted as valid (found by running the course's invalid CSV), and
  `pyproject.toml` did not match `uv.lock`.
- Reading a CSV with pandas, a row with one value too many was not an error:
  pandas only printed a warning and dropped the extra value, or took the first
  column as the index so every column shifted and the error messages were
  wrong. The fix turns that warning into an error that rejects the file, and
  two tests cover the extra value in the first row and in a later row.
- Checking the output of `analyze` in the terminal showed two display
  problems in the AI's first version of the reports: a column with only zeros
  was shown as `0` instead of `0.00`, and the header showed the full absolute
  path of the file. Both were fixed before I typed the code.
- My own mistakes, found by running the tests or reading the output: a test
  pasted into `validation.py` instead of the test file, parts of the `import`
  command missing in `cli.py`, a Markdown list item indented by mistake, a
  typo in a test (`"Expenses ranking"` instead of `"Expense ranking"`), and,
  while adding `analyze --file`, deleting the first-run lines of `main` by
  accident, which made 8 tests fail until I put them back.

### Prompts used (summarized, translated from Spanish)

- "Guide me step by step to practise working with GitHub: check the state and
  open a branch."
- "Where is the path to the JSON file defined? Should it point to the CSV?",
  then "I feel it should all work with one source".
- "How do I fix the implications of having two currencies?", "what if each
  currency is a column?"
- "I'm thinking of data/demo and data/prod; on a real first run it should
  offer to import a JSON or CSV, or create the JSON."
- "Give me the step by step" for each part, and "check that it is right" after
  each commit.
- "One thing is the database the app works with, the transactions JSON. Another
  thing is the CSV or JSON files I can feed it with. Then there are two tools:
  one that validates that feed, and one that analyzes content, either the
  outside file or the app's database."
- "Before an import there must be a validation, I should be able to analyze a
  file on its own with the same capability as my own database, and I should be
  able to export any report."
- "What would happen if the structure of the JSON were wrong?"
- "I still have doubts whether my program meets the practice requirements",
  which led to a point-by-point comparison with the assignment.
- "Let's go to the analysis with pandas", "give me the step by step of step 3",
  "start with examples and the documentation".

### Two AI outputs I checked

**1. Infinite amounts were accepted**

- Input: Row T009 with 'inf' in amount from the invalid transactions csv.
- Expected: Rejected, like it happened with 'abc' or -45.
- What happened: It was accepted as a valid transaction. It would have broken the aggregation functions.
- Who wrote it: `validate_amount` was written by the AI in Practice 1.
- How it was found: T009 did not appear in the errors.
- Correction: `math.isfinite` in `validate_amount`, with the message `amount must be a finite number, got 'inf'`.
- How it was verified: with the test `test_amount_rejects_infinity_and_nan`, and by running `budget validate` on the invalid CSV again.

**2. The data flow in the documentation**

- Input: the README and DESIGN draft to recreate the data flow in demo/prod
- Expected: the data flow, where data is written through 'add' or 'interactive', but 'import' from a file is optional as a way to write data.
- Actual: the diagram explained that data always come from an import, when it should have explained this step was optional.
- Correction: I pointed it out and the AI rewrote the section: most data is entered with `add` or `interactive` from an empty file, and `import` is optional. I checked it against the program: a real first run creates an empty file.

### In my own words

**Monthly grouping**
First, the date string is converted with `pd.to_datetime`, and a new column `month` is derived with `dt.strftime("%Y-%m")`.
Using `pivot_table`, the rows (the index) are the combination of `currency` and `month`, and `kind` goes in the columns to have `expense` and `income`; `values="amount"` with `aggfunc="sum"` puts the sum of the amounts in each cell.
A month with only one kind still gets both columns (with 0), and the balance is income minus expenses. The currency is part of the rows so that EUR and USD are never added together.

**Category percentage**
The code keeps only expenses (kind == "expense"), then groups by currency and category and sums each group.
Within each currency, categories are sorted from largest to smallest and ranked with cumcount() + 1, and transform("sum") puts the currency's total on every row, so share_pct = category / total × 100.
Currencies are never mixed: housing is 2,550 / 3,248.95 EUR = 78.49 %, and transport is 120 / 184 USD = 65.22 %. The total covers only the filtered selection.
It never divides by zero: a currency with no expenses shows EUR 0.00, share N/A instead.

**Invalid-row handling**

- **One validation for every entry point.** `validation.py` is the key to
handle invalid rows in all the entry points: `add`/`interactive`, an external
file (Practice 2) and the `transactions.json` itself if it were edited by
hand. With `add`, the program does not store a row with errors: nothing is
saved. In interactive mode, the program asks to try the entry again.

- **Validation comes before the analysis.** The program can analyze either an
external file or the data file. The analysis for both relies on the same
conversion to a DataFrame, so the validation comes before the analysis: the
DataFrame only ever contains valid rows. As a rule, the data file is already
consistent, but if it was corrupted by hand, the invalid records are skipped
with a warning, and `add`, `interactive` and `import` refuse to save until it
is fixed. An external file, however, can come with errors, and they are
treated differently according to their nature:

- **The whole file**, like a missing column: nothing is analyzed, because
  the problem affects every row.
- **One row**: the row is left out and reported with its number, id and
  reason, for example `Record 6 (T005): amount must be > 0, got -45.0`.
- **A duplicate id**: the first record is kept and the later one is reported
  as `duplicate id`, because the program cannot know which one is right.

**Each command uses this differently.** With
`tests/fixtures/invalid_transactions.csv` (3 valid rows, 13 invalid):
`validate` only reports the 13 errors (exit 1); `import` imports nothing, not
even the 3 valid rows (all or nothing); `analyze --file` analyzes the 3 valid
rows and warns about the 13 left out. In every case the program never
corrects a value and never modifies the original file, because a correction
(turning `-45` into `45`, for example) would be a guess.

## After the submission: team final version (Claude Code)

After Practice 2 was submitted (tag `practice-2`, not moved), the team's
final version combined this code with the best rules from teammates'
versions. Claude Code (Claude Opus 5.5) implemented the eight changes below
from my written specification. Each change was one branch and one pull
request, with tests and README/DESIGN updates, and I reviewed every PR
before it was merged.

| PR | Change | Source of the idea |
| --- | --- | --- |
| #5 | A duplicated id rejects every copy, not only the later ones | Ritesh, Adam, Isabel, Shafira |
| #6 | Amounts have at most 2 decimal places | Ritesh (also Felipe) |
| #7 | The category must fit the kind (`salary` only income, `food` only expense, `other` both) | Ritesh |
| #8 | CSV column names with spaces are accepted; extra columns are ignored with a notice | Ritesh; Ritesh, Adam, Isabel, Shafira |
| #9 | `analyze --export` also writes `invalid_rows.csv` with the skipped records | Ritesh |
| #10 | `analyze --file` starts with the record counts | Ritesh, Adam, Shafira |
| #11 | `delete ID` with confirmation and an automatic backup | the `undo` command of Ritesh, Adam, Shafira |
| #14 | JPY, CHF and CAD are accepted as currencies, besides EUR and USD | Ritesh |

Tests went from 126 to 196, all passing on `main` after the last merge.
The earlier sections describe the submitted version; some numbers in them
(for example 3 valid and 13 invalid rows in `invalid_transactions.csv`) are
now 2 and 14, because of the duplicate-id change.
