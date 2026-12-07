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


def test_analyze_rebuilds_the_csv(monkeypatch, tmp_path, capsys):
    use_tmp_folders(monkeypatch, tmp_path)
    assert cli.main(["--demo", "analyze"]) == 0
    csv_path = tmp_path / "demo" / "transactions.csv"
    assert csv_path.exists()
    output = capsys.readouterr().out
    assert "Monthly totals" in output
    assert "Expenses by category" in output