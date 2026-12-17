"""Apply safe Ruff fixes and formatting to a staged Python blob.

The hook supplies a filename for configuration lookup and the staged bytes on stdin.
Write the replacement to stdout without opening the working file.
"""

import subprocess
import sys


def main():
    """Pass Ruff's fixed output directly to its formatter using the same filename.

    Propagate subprocess failures to the hook. Keep a nonempty replacement even if the
    only statement was an unused import.
    """
    filename = sys.argv[1]
    options = ["--stdin-filename", filename, "-"]
    fixed = subprocess.run(
        ["ruff", "check", "--fix-only", "--no-unsafe-fixes", *options],
        stdout=subprocess.PIPE,
        check=True,
    )
    # Keep a blank line if the last import went.
    subprocess.run(
        ["ruff", "format", *options], input=fixed.stdout or b"\n", check=True
    )


if __name__ == "__main__":
    main()
