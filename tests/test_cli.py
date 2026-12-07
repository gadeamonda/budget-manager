"""Tests for the first run in cli.py: what happens when a mode has no data file yet.

monkeypatch points PROD_DIR and DEMO_DIR to a temporary folder, so the tests
never touch data/prod/ or data/demo/. capsys captures what the program prints.
"""

import json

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
    assert "Monthly totals" in output
    assert "Expenses by category" in output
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
    assert "16 record(s), 3 valid, 13 invalid" in output
    assert "Record 3 (T002): duplicate id" in output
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
    assert path.read_bytes() == before  # all or nothing: not even the 3 valid rows