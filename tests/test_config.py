"""Settings from the environment."""

import importlib
from pathlib import Path

from piix_talk import config


def test_default_database_is_in_the_repository_data_folder(monkeypatch):
    monkeypatch.delenv("PIIX_TALK_DB", raising=False)
    monkeypatch.delenv("PII_TALK_DB", raising=False)
    repo = Path(__file__).resolve().parent.parent
    assert config.DATA_DIR == repo / "data"
    assert config.db_path().parent == repo / "data"


def test_database_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("PIIX_TALK_DB", str(tmp_path / "x.db"))
    assert config.db_path() == tmp_path / "x.db"


def test_old_variable_name_still_works(monkeypatch, tmp_path):
    monkeypatch.delenv("PIIX_TALK_DB", raising=False)
    monkeypatch.setenv("PII_TALK_DB", str(tmp_path / "old.db"))
    assert config.db_path() == tmp_path / "old.db"


def test_lmstudio_url_drops_the_trailing_slash(monkeypatch):
    monkeypatch.setenv("LMSTUDIO_URL", "http://127.0.0.1:9999/v1/")
    try:
        assert importlib.reload(config).LMSTUDIO_URL == "http://127.0.0.1:9999/v1"
    finally:
        monkeypatch.delenv("LMSTUDIO_URL")
        importlib.reload(config)


def test_env_file_fills_in_what_the_environment_does_not_set(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    lines = ["# a comment", "", "PIIX_T_A=plain", 'export PIIX_T_B="quoted value"', "PIIX_T_C='single'"]
    env.write_text("\n".join([*lines, "PIIX_T_D=from-file", "no equals", ""]))
    for key in ("PIIX_T_A", "PIIX_T_B", "PIIX_T_C"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PIIX_T_D", "from-shell")
    config.load_env_file(env)
    assert [config.os.environ[k] for k in ("PIIX_T_A", "PIIX_T_B", "PIIX_T_C", "PIIX_T_D")] == [
        "plain",
        "quoted value",
        "single",
        "from-shell",
    ]
    for key in ("PIIX_T_A", "PIIX_T_B", "PIIX_T_C"):
        monkeypatch.delenv(key)


def test_missing_env_file_is_fine(tmp_path):
    config.load_env_file(tmp_path / "nope.env")
