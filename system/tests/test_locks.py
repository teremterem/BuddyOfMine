"""Check the shared lock between real processes."""

import subprocess
import sys
from pathlib import Path

import pytest

from system.scripts.locks import locked

HOLDER = """
import sys
from pathlib import Path
from locks import locked

with locked(Path("job.lock"), wait=0, busy="taken"):
    print("held", flush=True)
    sys.stdin.readline()
"""


class TestLock:
    @pytest.fixture(autouse=True)
    def holder(self, tmp_path, monkeypatch):
        """Hold the lock in another process until it is told to stop."""
        monkeypatch.chdir(tmp_path)
        scripts = Path(__file__).resolve().parents[1] / "scripts"
        monkeypatch.setenv("PYTHONPATH", str(scripts))
        with subprocess.Popen(
            [sys.executable, "-c", HOLDER],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as self.other:
            assert self.other.stdout.readline() == "held\n"
            yield
            self.other.kill()

    def test_running_out_of_time_reports_the_message(self):
        with (
            pytest.raises(TimeoutError, match="Busy for too long"),
            locked(Path("job.lock"), wait=0.2, busy="Busy for too long"),
        ):
            pytest.fail("Two processes held the lock")

    def test_waiting_ends_when_the_other_process_finishes(self):
        waiting = subprocess.Popen(
            [sys.executable, "-c", HOLDER.replace("wait=0", "wait=30")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        with waiting:
            with pytest.raises(subprocess.TimeoutExpired):
                waiting.wait(0.5)
            self.other.communicate("\n")
            assert waiting.communicate("\n", timeout=30)[0] == "held\n"
        assert waiting.returncode == 0

    def test_a_crash_releases_the_lock(self):
        self.other.kill()
        self.other.wait()
        with locked(Path("job.lock"), wait=5, busy="taken"):
            pass
        assert Path("job.lock").read_bytes() == b""


def test_an_unusable_lock_file_is_not_reported_as_busy(tmp_path):
    with (
        pytest.raises(OSError, match="Cannot open the lock") as error,
        locked(tmp_path / "missing/job.lock", wait=0, busy="taken"),
    ):
        pass
    assert not isinstance(error.value, TimeoutError)


def test_errors_in_the_protected_work_pass_through(tmp_path):
    with (
        pytest.raises(ValueError, match="mine"),
        locked(tmp_path / "job.lock", wait=0, busy="taken"),
    ):
        raise ValueError("mine")
