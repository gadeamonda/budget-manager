"""Tests for the first run in cli.py: what happens when a mode has no data file yet.

monkeypatch points PROD_DIR and DEMO_DIR to a temporary folder, so the tests
never touch data/prod/ or data/demo/. capsys captures what the program prints.
"""

import json

import pytest

from budget_manager import cli


def use_tmp_folders(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "PROD_DIR", tmp_path / "prod")
    monkeypatch.setattr(cli, "DEMO_DIR", tmp_path / "demo")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_prod_first_run_creates_empty_file_and_hints(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["list"]) == 0
    assert read_json(tmp_path / "prod" / "transactions.json") == []
    assert "budget import" in capsys.readouterr().err


def test_prod_hint_is_shown_only_once(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    cli.main(["list"])
    capsys.readouterr()  # discard the first run's output
    cli.main(["list"])
    assert "budget import" not in capsys.readouterr().err


def test_demo_first_run_loads_the_sample(monkeypatch, tmp_path):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["--demo", "list"]) == 0
    assert len(read_json(tmp_path / "demo" / "transactions.json")) == 27


def test_explicit_data_file_has_no_first_run(tmp_path):
    path = tmp_path / "mine.json"
    assert cli.main(["--data", str(path), "list"]) == 0
    assert not path.exists()


def test_interactive_first_run_can_import(monkeypatch, tmp_path):
    use_tmp_folders(monkeypatch, tmp_path)
    answers = iter([str(cli.DEMO_SEED), ""])  # the file to import, then an empty amount
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    assert cli.main(["interactive"]) == 0
    assert len(read_json(tmp_path / "prod" / "transactions.json")) == 27


def test_analyze_reads_the_data_file_directly(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["--demo", "analyze"]) == 0
    output = capsys.readouterr().out
    assert "Monthly summary" in output
    assert "Expense ranking" in output
    assert not (tmp_path / "demo" / "transactions.csv").exists()  # no CSV copy any more



# ---------- validate and import: the same check, before anything is saved ----------

FIXTURES = cli.PROJECT_ROOT / "tests" / "fixtures"


def test_validate_valid_file(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["validate", str(cli.DEMO_SEED)]) == 0
    assert "27 record(s), 27 valid, 0 invalid" in capsys.readouterr().out


def test_validate_invalid_file_writes_nothing(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["validate", str(FIXTURES / "invalid_transactions.csv")]) == 1
    output = capsys.readouterr().out
    assert "16 record(s), 2 valid, 14 invalid" in output
    assert "Record 2 (T002): duplicate id T002, every copy is rejected (records 2, 3)" in output
    assert "Record 3 (T002): duplicate id T002, every copy is rejected (records 2, 3)" in output
    assert not (tmp_path / "prod").exists()  # no data file was created


def test_validate_missing_file(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["validate", str(tmp_path / "nope.csv")]) == 1
    assert "does not exist" in capsys.readouterr().err


def test_import_valid_file(tmp_path):
    path = tmp_path / "mine.json"
    assert cli.main(["--data", str(path), "import", str(cli.DEMO_SEED)]) == 0
    assert len(read_json(path)) == 27


def test_import_invalid_file_imports_nothing(tmp_path):
    path = tmp_path / "mine.json"
    cli.main(["--data", str(path), "import", str(cli.DEMO_SEED)])
    before = path.read_bytes()
    assert cli.main(["--data", str(path), "import",
                     str(FIXTURES / "invalid_transactions.csv")]) == 1
    assert path.read_bytes() == before  # all or nothing: not even the 2 valid rows


def test_import_file_with_an_extra_column(tmp_path, capsys):
    source = tmp_path / "notes.csv"
    source.write_text("id,date,kind,category,amount,currency,note\n"
                      "T001,2026-09-01,expense,food,5,EUR,lunch\n"
                      "T002,2026-09-02,expense,transport,3,EUR,bus\n", encoding="utf-8")
    path = tmp_path / "mine.json"

    assert cli.main(["--data", str(path), "import", str(source)]) == 0

    captured = capsys.readouterr()
    assert "notice: ignored column(s): note" in captured.err
    assert "error" not in captured.err  # a notice is not an error
    assert "Imported 2 transaction(s)" in captured.out
    assert read_json(path) == [
        {"id": "T001", "date": "2026-09-01", "kind": "expense",
         "category": "food", "amount": 5.0, "currency": "EUR"},
        {"id": "T002", "date": "2026-09-02", "kind": "expense",
         "category": "transport", "amount": 3.0, "currency": "EUR"},
    ]


def test_validate_counts_no_invalid_record_for_an_extra_column(tmp_path, capsys):
    source = tmp_path / "notes.csv"
    source.write_text("id,date,kind,category,amount,currency,note\n"
                      "T001,2026-09-01,expense,food,5,EUR,lunch\n", encoding="utf-8")
    assert cli.main(["validate", str(source)]) == 0
    captured = capsys.readouterr()
    assert "1 record(s), 1 valid, 0 invalid" in captured.out
    assert "notice: ignored column(s): note" in captured.err


def test_add_salary_without_kind_income_is_rejected(tmp_path, capsys):
    path = tmp_path / "mine.json"
    assert cli.main(["--data", str(path), "add", "2500", "--category", "salary"]) == 2
    assert "category 'salary' is not an expense category" in capsys.readouterr().err
    assert not path.exists()  # nothing was saved


def test_add_refuses_when_the_data_file_has_a_duplicate_id(tmp_path, capsys):
    path = tmp_path / "mine.json"
    record = {"id": "T001", "date": "2026-09-01", "kind": "expense",
              "category": "food", "amount": 5.0, "currency": "EUR"}
    path.write_text(json.dumps([record, {**record, "amount": 6.0}]), encoding="utf-8")
    before = path.read_bytes()

    assert cli.main(["--data", str(path), "add", "10", "--category", "food"]) == 1

    err = capsys.readouterr().err
    assert "Record 1 (T001): duplicate id T001, every copy is rejected (records 1, 2)" in err
    assert "has 2 invalid record(s)" in err
    assert path.read_bytes() == before  # saving would have dropped both copies




# ---------- analyze: the same reports for the data file and for any file ----------

def test_analyze_demo_data(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["--demo", "analyze"]) == 0
    output = capsys.readouterr().out
    assert "Overview" in output
    assert "Monthly summary" in output
    assert "(EUR 3248.95; USD 184.00)" in output  # the denominators of share_pct
    assert "housing           1   2550.00      78.49" in output


def test_analyze_with_filters(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["--demo", "analyze", "--month", "2026-10", "--category", "food"]) == 0
    output = capsys.readouterr().out
    assert "(month 2026-10, category food)" in output
    assert "(EUR 117.50; USD 64.00)" in output


def test_analyze_shows_na_when_there_are_no_expenses(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["--demo", "analyze", "--category", "salary"]) == 0
    output = capsys.readouterr().out
    assert "EUR 0.00, share N/A" in output
    assert "No expenses." in output


def test_analyze_filter_without_matches(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["--demo", "analyze", "--month", "2025-01"]) == 0
    assert "No transactions to analyze." in capsys.readouterr().out


def test_analyze_rejects_an_invalid_filter(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["--demo", "analyze", "--month", "2026-13"]) == 2
    assert cli.main(["--demo", "analyze", "--category", "pizza"]) == 2




def test_analyze_file_skips_invalid_records(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    path = FIXTURES / "invalid_transactions.csv"
    before = path.read_bytes()
    assert cli.main(["analyze", "--file", str(path)]) == 0
    captured = capsys.readouterr()
    assert "14 invalid record(s) left out of the analysis" in captured.err
    assert "EUR                  2 2500.00    850.00  1650.00" in captured.out
    assert path.read_bytes() == before
    assert not (tmp_path / "prod").exists()  # the data file was not involved


def test_analyze_file_starts_with_the_record_counts(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    path = FIXTURES / "invalid_transactions.csv"
    assert cli.main(["analyze", "--file", str(path)]) == 0
    captured = capsys.readouterr()
    assert captured.out.splitlines()[0] == f"{path}: 16 record(s), 2 valid, 14 invalid"
    # The existing line is still there.
    assert f"14 invalid record(s) left out of the analysis; {path} was not modified." in captured.err


def test_analyze_file_counts_a_file_with_no_invalid_records(monkeypatch, tmp_path, capsys):
    # Boundary: 0 invalid, and no "left out of the analysis" line.
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["analyze", "--file", str(cli.DEMO_SEED)]) == 0
    captured = capsys.readouterr()
    assert captured.out.splitlines()[0] == f"{cli.DEMO_SEED}: 27 record(s), 27 valid, 0 invalid"
    assert "left out of the analysis" not in captured.err


def test_analyze_file_and_data_give_the_same_report(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    cli.main(["--demo", "analyze"])
    from_data = capsys.readouterr().out.split("\n", 1)[1]  # without the "Analysis of" line
    cli.main(["analyze", "--file", str(cli.DEMO_SEED)])
    # without the count line and the "Analysis of" line
    from_file = capsys.readouterr().out.split("\n", 2)[2]
    assert from_file == from_data


def test_analyze_missing_file(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["analyze", "--file", str(tmp_path / "nope.csv")]) == 1
    assert "does not exist" in capsys.readouterr().err



# ---------- analyze --export ----------

def test_analyze_exports_the_filtered_reports(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    out = tmp_path / "reports"
    assert cli.main(["--demo", "analyze", "--month", "2026-10", "--export", str(out)]) == 0
    assert "Reports exported to" in capsys.readouterr().out
    monthly = (out / "monthly_summary.csv").read_text(encoding="utf-8").splitlines()
    assert monthly == [
        "currency,month,income,expenses,balance",
        "EUR,2026-10,2500.00,1087.50,1412.50",
        "USD,2026-10,300.00,184.00,116.00",
    ]


def test_analyze_file_exports_the_skipped_records(tmp_path):
    out = tmp_path / "reports"
    path = FIXTURES / "invalid_transactions.csv"
    assert cli.main(["analyze", "--file", str(path), "--export", str(out)]) == 0
    lines = (out / "invalid_rows.csv").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "record,id,reason"
    assert len(lines) == 1 + 14
    assert lines[1] == '2,T002,"duplicate id T002, every copy is rejected (records 2, 3)"'
    assert lines[6] == '7,T006,"amount must be > 0, got 0.0"'


def test_analyze_data_file_exports_its_skipped_records(tmp_path):
    data = tmp_path / "mine.json"
    good = {"id": "T001", "date": "2026-09-01", "kind": "expense",
            "category": "food", "amount": 5.0, "currency": "EUR"}
    bad = {**good, "id": "T002", "amount": -1.0}
    data.write_text(json.dumps([good, bad]), encoding="utf-8")
    out = tmp_path / "reports"

    assert cli.main(["--data", str(data), "analyze", "--export", str(out)]) == 0

    assert (out / "invalid_rows.csv").read_text(encoding="utf-8").splitlines() == [
        "record,id,reason",
        '2,T002,"amount must be > 0, got -1.0"',  # quoted: the reason has a comma
    ]


def test_analyze_export_refuses_to_overwrite_the_analyzed_file(tmp_path, capsys):
    analyzed = tmp_path / "transactions.csv"
    analyzed.write_bytes(cli.DEMO_SEED.read_bytes())
    before = analyzed.read_bytes()
    assert cli.main(["analyze", "--file", str(analyzed), "--export", str(tmp_path)]) == 2
    assert "would overwrite" in capsys.readouterr().err
    assert analyzed.read_bytes() == before


def test_analyze_export_with_nothing_to_analyze(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    out = tmp_path / "reports"
    assert cli.main(["--demo", "analyze", "--month", "2025-01", "--export", str(out)]) == 0
    assert "Nothing was exported." in capsys.readouterr().out
    assert not out.exists()


# ---------- delete ----------

def store_with_three(tmp_path):
    """A data file with T001-T003 and an empty backups folder in tmp_path."""
    path = tmp_path / "mine.json"
    for amount in ["10", "20", "30"]:
        cli.main(["--data", str(path), "add", amount, "--category", "food",
                  "--date", "2026-12-11"])
    return path


def use_tmp_backups(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "DEFAULT_BACKUPS", tmp_path / "backups")
    return tmp_path / "backups" / "deletes"


def test_delete_with_yes_removes_the_transaction(monkeypatch, tmp_path, capsys):
    deletes = use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    capsys.readouterr()

    assert cli.main(["--data", str(path), "delete", "T002", "--yes"]) == 0

    assert [r["id"] for r in read_json(path)] == ["T001", "T003"]
    out = capsys.readouterr().out
    assert out.startswith("Deleted T002 (backup: ")
    assert len(list(deletes.iterdir())) == 1


def test_delete_keeps_a_backup_with_the_deleted_transaction(monkeypatch, tmp_path):
    deletes = use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    before = path.read_bytes()

    cli.main(["--data", str(path), "delete", "T002", "--yes"])

    [copy] = list(deletes.iterdir())
    assert copy.name.startswith("mine-") and copy.suffix == ".json"
    assert copy.read_bytes() == before  # the file as it was before the delete
    assert {"id": "T002", "date": "2026-12-11", "kind": "expense", "category": "food",
            "amount": 20.0, "currency": "EUR"} in read_json(copy)


def test_two_deletes_in_a_row_get_two_backups(monkeypatch, tmp_path):
    deletes = use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    cli.main(["--data", str(path), "delete", "T001", "--yes"])
    cli.main(["--data", str(path), "delete", "T002", "--yes"])
    assert len(list(deletes.iterdir())) == 2


def test_delete_missing_id_exits_2_and_keeps_the_store(monkeypatch, tmp_path, capsys):
    deletes = use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    before = path.read_bytes()
    capsys.readouterr()

    assert cli.main(["--data", str(path), "delete", "T999", "--yes"]) == 2

    assert "no transaction with id T999; nothing was deleted" in capsys.readouterr().err
    assert path.read_bytes() == before
    assert not deletes.exists()  # no backup either


def test_delete_invalid_id_format_exits_2(monkeypatch, tmp_path, capsys):
    use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    before = path.read_bytes()
    capsys.readouterr()

    assert cli.main(["--data", str(path), "delete", "t002", "--yes"]) == 2

    assert "id must be 'T' followed by digits" in capsys.readouterr().err
    assert path.read_bytes() == before


def test_delete_asks_and_yes_deletes(monkeypatch, tmp_path, capsys):
    use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    prompts = []

    def answer(prompt):
        prompts.append(prompt)
        return "YES"  # any case

    monkeypatch.setattr("builtins.input", answer)
    assert cli.main(["--data", str(path), "delete", "T003"]) == 0
    assert prompts == ["Delete T003  2026-12-11  expense  food  -30.00 EUR? [y/N] "]
    assert [r["id"] for r in read_json(path)] == ["T001", "T002"]


@pytest.mark.parametrize("reply", ["n", "", "no", "yess"])
def test_delete_cancelled_by_any_other_answer(monkeypatch, tmp_path, capsys, reply):
    deletes = use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    before = path.read_bytes()
    capsys.readouterr()
    monkeypatch.setattr("builtins.input", lambda prompt: reply)

    assert cli.main(["--data", str(path), "delete", "T002"]) == 0

    assert "Nothing was deleted." in capsys.readouterr().out
    assert path.read_bytes() == before
    assert not deletes.exists()


@pytest.mark.parametrize("key", [EOFError, KeyboardInterrupt])
def test_delete_cancelled_by_ctrl_d_or_ctrl_c(monkeypatch, tmp_path, capsys, key):
    use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    before = path.read_bytes()

    def press(prompt):
        raise key

    monkeypatch.setattr("builtins.input", press)
    assert cli.main(["--data", str(path), "delete", "T002"]) == 0
    assert "Nothing was deleted." in capsys.readouterr().out
    assert path.read_bytes() == before


def test_delete_refuses_when_the_store_has_invalid_records(monkeypatch, tmp_path, capsys):
    deletes = use_tmp_backups(monkeypatch, tmp_path)
    path = tmp_path / "mine.json"
    good = {"id": "T001", "date": "2026-09-01", "kind": "expense",
            "category": "food", "amount": 5.0, "currency": "EUR"}
    path.write_text(json.dumps([good, {**good, "id": "T002", "amount": -1.0}]),
                    encoding="utf-8")
    before = path.read_bytes()

    assert cli.main(["--data", str(path), "delete", "T001", "--yes"]) == 1

    assert "has 1 invalid record(s)" in capsys.readouterr().err
    assert path.read_bytes() == before
    assert not deletes.exists()


def test_failed_backup_deletes_nothing(monkeypatch, tmp_path, capsys):
    use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    before = path.read_bytes()

    def broken_backup(*args, **kwargs):
        raise cli.StorageError("cannot create backup (simulated)")

    monkeypatch.setattr(cli, "backup", broken_backup)
    assert cli.main(["--data", str(path), "delete", "T002", "--yes"]) == 1
    assert "cannot create backup (simulated)" in capsys.readouterr().err
    assert path.read_bytes() == before


def test_add_after_deleting_the_highest_reuses_its_id(monkeypatch, tmp_path, capsys):
    use_tmp_backups(monkeypatch, tmp_path)
    path = store_with_three(tmp_path)
    cli.main(["--data", str(path), "delete", "T003", "--yes"])
    capsys.readouterr()

    cli.main(["--data", str(path), "add", "5", "--category", "health", "--date", "2026-12-12"])

    assert "Saved T003" in capsys.readouterr().out  # documented: next_id is highest + 1


def test_add_accepts_a_currency_from_the_team_list(monkeypatch, tmp_path):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["add", "1500", "--category", "food", "--currency", "jpy"]) == 0
    saved = read_json(tmp_path / "prod" / "transactions.json")
    assert saved[-1]["currency"] == "JPY"
