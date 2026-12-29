"""Tests for the leak check behind the /commit command."""
import subprocess

import pytest

from rays_core.git_status_summarizer import GitStatusSummarizer


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def stage_and_scan(repo, name, content):
    (repo / name).write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "-f", name], cwd=repo, check=True)
    helper = GitStatusSummarizer(repo, ai_client=None, config={})
    return helper.find_leaks(helper.git("diff", "--cached"))


def test_clean_file_has_no_leaks(repo):
    assert stage_and_scan(repo, "app.py", "print('hello')\n") == []


def test_env_file_is_flagged(repo):
    assert stage_and_scan(repo, ".env", "PASSWORD=dummy\n") == [".env"]


def test_env_example_is_allowed(repo):
    assert stage_and_scan(repo, ".env.example", "PASSWORD=\n") == []


@pytest.mark.parametrize("prefix", ["sk-", "AIza"])
def test_api_key_is_flagged(repo, prefix):
    fake_key = prefix + "a" * 35  # built here so this file holds no key-like string
    leaks = stage_and_scan(repo, "settings.py", f'KEY = "{fake_key}"\n')
    assert leaks == ["API key in staged changes"]