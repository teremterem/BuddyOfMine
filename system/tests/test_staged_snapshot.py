"""Exercise the staged snapshot with real Git batch framing."""

import os
import subprocess
import sys
from pathlib import Path


def test_only_staged_public_blobs_reach_checker(tmp_path):
    checker = Path(__file__).resolve().parents[2] / "system/scripts/check-staged.py"
    root = tmp_path
    env = {
        key: value for key, value in os.environ.items() if not key.startswith("GIT_")
    }

    def run(*args):
        return subprocess.run(
            args, check=False, cwd=root, env=env, capture_output=True, text=True
        )

    run("git", "init", "--quiet").check_returncode()
    (root / "system/scripts").mkdir(parents=True)
    (root / "system/scripts/check-links.py").write_text(
        """import os
from pathlib import Path
os.chdir(Path(__file__).resolve().parents[2])
assert Path('a file.bin').read_bytes() == bytes(range(256)) * 5000
assert Path('empty').read_bytes() == b''
assert not Path('.hidden').exists()
assert list(Path('public/empty').iterdir()) == []
assert not Path('public/.hidden').exists()
assert not Path('other').exists()
assert not Path('linked').exists()
assert not Path('content/backstage').exists()
assert not Path('shortcut').exists()
assert Path('source.md').read_text() == '[target](target.md)'
assert Path('target.md').exists(), 'missing staged destination'
"""
    )
    (root / "a file.bin").write_bytes(bytes(range(256)) * 5000)
    (root / "empty").touch()
    (root / ".hidden").touch()
    for path in (
        "public/empty",
        "public/.hidden",
        "content/backstage/private",
    ):
        (root / path).mkdir(parents=True)
        (root / path / ".gitkeep").touch()
    (root / "other").mkdir()
    (root / "other/.ignored").touch()
    (root / "linked").mkdir()
    (root / "linked/.gitkeep").symlink_to("../target.md")
    (root / "content/backstage/example").touch()
    (root / "shortcut").symlink_to("target.md")
    (root / "source.md").write_text("[target](target.md)")
    (root / "target.md").touch()
    run("git", "add", "--all").check_returncode()
    (root / "public/empty/.gitkeep").unlink()
    (root / "source.md").write_text("unstaged")
    result = run(sys.executable, str(checker))
    assert result.returncode == 0, result.stderr
    run("git", "rm", "--cached", "target.md").check_returncode()
    result = run(sys.executable, str(checker))
    assert result.returncode != 0
    assert "missing staged destination" in result.stderr
