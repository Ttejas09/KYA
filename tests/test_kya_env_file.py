"""kya.py reads .env for the commands that make data, never for tests."""

from __future__ import annotations

import kya


def test_env_file_fills_only_what_the_shell_left_unset(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# a comment\nKYA_T_SALT=from-file\nKYA_T_SHELL=from-file\nKYA_T_EMPTY=\nnot a line\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("KYA_T_SALT", raising=False)
    monkeypatch.delenv("KYA_T_EMPTY", raising=False)
    monkeypatch.setenv("KYA_T_SHELL", "from-shell")
    kya.load_env_file(env_file)
    import os

    assert os.environ["KYA_T_SALT"] == "from-file"
    assert os.environ["KYA_T_SHELL"] == "from-shell"  # the shell wins
    assert "KYA_T_EMPTY" not in os.environ  # KYA_SCORER_URL= keeps record mode on
    for name in ("KYA_T_SALT",):
        monkeypatch.delenv(name)


def test_tests_and_setup_never_read_the_env_file():
    assert {"setup", "test", "lint"} <= kya.NO_ENV_FILE
