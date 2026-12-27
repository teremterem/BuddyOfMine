"""Let one script at a time do a job, using an empty SQLite file as the lock.

See system/docs/script-locks.md for what each lock protects.
"""

import sqlite3
from contextlib import closing, contextmanager


@contextmanager
def locked(path, *, wait, busy):
    """Hold an exclusive lock on a file, creating it in an existing folder.

    Wait up to the given number of seconds, then raise TimeoutError with the busy
    message. Any other failure to lock raises OSError. The operating system releases
    the lock when the process ends, even after a crash.
    """
    try:
        connection = sqlite3.connect(path, timeout=wait)
    except sqlite3.Error as error:
        raise OSError(f"Cannot open the lock {path.name}: {error}") from error
    with closing(connection):
        try:
            connection.execute("BEGIN EXCLUSIVE")
        except sqlite3.Error as error:
            if error.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                raise TimeoutError(busy) from None
            raise OSError(f"Cannot use the lock {path.name}: {error}") from error
        yield
