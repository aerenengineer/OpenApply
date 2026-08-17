"""Tests for tools/pre_publish_check.py's detection logic (imported
directly - it's a standalone script, not a package, so sys.path is used)."""
import importlib.util
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1] / "tools"
spec = importlib.util.spec_from_file_location("pre_publish_check", TOOLS_DIR / "pre_publish_check.py")
pre_publish_check = importlib.util.module_from_spec(spec)
sys.modules["pre_publish_check"] = pre_publish_check
spec.loader.exec_module(pre_publish_check)


def test_detects_anthropic_style_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr(pre_publish_check, "ROOT_DIR", tmp_path)
    (tmp_path / "leaky.py").write_text(
        'API_KEY = "sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789"\n', encoding="utf-8"
    )
    findings = pre_publish_check.check_secrets_and_pii()
    assert any("Anthropic API key" in f for f in findings)


def test_clean_repo_snippet_produces_no_secret_findings(tmp_path, monkeypatch):
    monkeypatch.setattr(pre_publish_check, "ROOT_DIR", tmp_path)
    (tmp_path / "clean.py").write_text("def hello():\n    return 'world'\n", encoding="utf-8")
    findings = pre_publish_check.check_secrets_and_pii()
    assert findings == []


def test_example_json_with_real_looking_email_is_flagged(tmp_path, monkeypatch):
    monkeypatch.setattr(pre_publish_check, "ROOT_DIR", tmp_path)
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "profile.example.json").write_text(
        '{"email": "a.real.person@gmail.com"}', encoding="utf-8"
    )
    findings = pre_publish_check.check_secrets_and_pii()
    assert any("real email" in f for f in findings)


def test_example_json_with_placeholder_email_is_not_flagged(tmp_path, monkeypatch):
    monkeypatch.setattr(pre_publish_check, "ROOT_DIR", tmp_path)
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    (config_dir / "profile.example.json").write_text(
        '{"email": "you@example.com"}', encoding="utf-8"
    )
    findings = pre_publish_check.check_secrets_and_pii()
    assert findings == []


def test_stray_db_file_outside_user_data_is_flagged(tmp_path, monkeypatch):
    monkeypatch.setattr(pre_publish_check, "ROOT_DIR", tmp_path)
    (tmp_path / "oops.db").write_bytes(b"")
    findings = pre_publish_check.check_stray_db_files()
    assert findings


def test_db_file_inside_user_data_is_not_flagged(tmp_path, monkeypatch):
    monkeypatch.setattr(pre_publish_check, "ROOT_DIR", tmp_path)
    user_data = tmp_path / "user_data"
    user_data.mkdir()
    (user_data / "applications.db").write_bytes(b"")
    findings = pre_publish_check.check_stray_db_files()
    assert findings == []


def test_main_returns_zero_on_clean_repo(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pre_publish_check, "ROOT_DIR", tmp_path)
    (tmp_path / ".gitignore").write_text("user_data/*\n", encoding="utf-8")
    exit_code = pre_publish_check.main()
    out = capsys.readouterr().out
    assert exit_code == 0
    assert "PASS" in out


def test_main_returns_one_when_user_data_has_untracked_real_files_in_a_git_repo(tmp_path, monkeypatch, capsys):
    import subprocess

    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / ".gitignore").write_text("", encoding="utf-8")  # deliberately missing user_data rule
    user_data = tmp_path / "user_data"
    user_data.mkdir()
    (user_data / "profile.json").write_text("{}", encoding="utf-8")

    monkeypatch.setattr(pre_publish_check, "ROOT_DIR", tmp_path)
    exit_code = pre_publish_check.main()
    out = capsys.readouterr().out
    assert exit_code == 1
    assert "BLOCKED" in out
    assert "profile.json" in out
