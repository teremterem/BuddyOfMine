from datetime import UTC, datetime
from unittest.mock import Mock

import pytest

from system.scripts import notebook


@pytest.fixture
def origin(monkeypatch):
    """Let a test choose the origin URL Git reports."""
    result = Mock(returncode=0)
    monkeypatch.setattr(notebook.subprocess, "run", Mock(return_value=result))
    return result


@pytest.mark.parametrize("suffix", [".git", "", "/"])
@pytest.mark.parametrize(
    "prefix", ["git@github.com:", "ssh://git@github.com/", "https://github.com/"]
)
def test_origin_formats(origin, prefix, suffix):
    origin.stdout = f"{prefix}example/my.notes{suffix}\n"
    assert notebook.github_url() == "https://github.com/example/my.notes"


@pytest.mark.parametrize(
    "url",
    [
        "https://user:password@github.com/example/repo",
        "https://github.com.invalid/example/repo",
        "/tmp/local",
    ],
)
def test_rejected_origins(origin, url):
    origin.stdout = url
    with pytest.raises(SystemExit):
        notebook.github_url()


WINTER = datetime(2025, 1, 1, tzinfo=UTC)
SUMMER = datetime(2025, 7, 1, tzinfo=UTC)


def test_clock_defaults_to_local_time(monkeypatch):
    monkeypatch.setenv("BUDDY_TIMEZONE", "")
    assert notebook.notebook_time(WINTER).isoformat() == WINTER.astimezone().isoformat()


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (WINTER, "2024-12-31T19:00:00-05:00"),
        (SUMMER, "2025-06-30T20:00:00-04:00"),
    ],
)
def test_clock_uses_configured_zone(monkeypatch, moment, expected):
    monkeypatch.setenv("BUDDY_TIMEZONE", "America/New_York")
    assert notebook.notebook_time(moment).isoformat() == expected


def test_clock_rejects_unknown_zone(monkeypatch):
    monkeypatch.setenv("BUDDY_TIMEZONE", "Invalid/Zone")
    with pytest.raises(SystemExit, match="BUDDY_TIMEZONE"):
        notebook.notebook_time()
