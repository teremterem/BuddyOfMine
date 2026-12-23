"""Prepare a chat worktree and publish recoverable turns to remote main."""

import argparse
import hashlib
import json
import shlex
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

import buddy_tools
import parallel
from notebook import notebook_time
from parallel import commit_message


@contextmanager
def timed(label):
    """Print elapsed seconds for the labeled block, even when it raises.

    Use a monotonic counter and flush each measurement so the last completed phase
    remains visible during a long operation.
    """
    started = perf_counter()
    try:
        yield
    finally:
        print(f"{label} {perf_counter() - started:.2f}s", flush=True)


def git(*args):
    # Git diagnostics and diffstats can contain private filenames.
    """Return raw Git stdout without echoing paths from either output stream.

    On failure, stop with the subcommand and exit code. Callers decode text only when
    needed, preserving binary and NUL-delimited results.
    """
    result = subprocess.run(["git", *args], check=False, capture_output=True)
    if result.returncode:
        raise SystemExit(
            f"git {args[0]} failed ({result.returncode}). Resume at this step."
        )
    return result.stdout


def head():
    """Resolve HEAD to its full commit ID for comparison across turn phases."""
    return git("rev-parse", "HEAD").decode().strip()


def dirty():
    """Detect staged, unstaged or untracked changes without listing their names."""
    return bool(git("status", "--porcelain=v1", "-z", "--untracked-files=all"))


def prepare_connected(root):
    # Load the registry helper only after Buddy's own startup attempt.
    from repositories import prepare

    prepare(root=root)


def report_buddy():
    """Report Git status for the regular checkout and this chat's worktree."""
    from repositories import report_status

    name = parallel.buddy_name()
    root = parallel.regular()
    print(f"{name} regular checkout:\n{report_status(root)}", flush=True)
    if Path.cwd() != root:
        print(f"{name} chat worktree:\n{report_status(Path.cwd())}", flush=True)


def end(published=None):
    """Refresh the regular checkout, then report every checkout without pulling others."""
    parallel.end(published)
    from repositories import report_connected

    report_buddy()
    report_connected(parallel.regular())


def start(args):
    """Enter a clean detached checkout and report instruction changes."""
    try:
        before, root = parallel.begin(args, preserve)
    except SystemExit:
        # A Buddy-only startup decision must not suppress other reports or pulls.
        report_buddy()
        prepare_connected(parallel.regular())
        raise
    report_buddy()
    prepare_connected(root)
    buddy_tools.prepare()
    after = head()
    paths = (
        "AGENTS.md",
        "system/rituals",
        "system/docs/structure.md",
        "system/docs/item-workflow.md",
    )
    instructions = git(
        "diff",
        "--name-only",
        "--no-renames",
        before,
        after,
        "--",
        *paths,
    )
    if instructions:
        print("Read updated instructions:\n" + instructions.decode().rstrip())
    version = digest(git("ls-tree", "-r", "-z", after, "--", *paths))
    print(f"Instruction version {version[:16]}")
    state = "Pending hook fixes" if dirty() else "Clean checkout"
    print(f"{state}. HEAD {after}")
    model = shlex.quote(args.model or "<actual model>")
    print(
        "Follow system/rituals/capture.md. Even a read-only question needs a journal entry. "
        "Finish once per ordinary turn in the chat worktree with the entry on stdin:\n"
        f"uv run python system/scripts/turn.py finish --head {after} "
        f'--model {model} --subject "<commit subject>"'
    )


def preserve(start_head, model):
    """Commit approved changes as found for publication by the caller.

    Require the expected HEAD and a model identity. Bypass the formatting hook to
    retain the original edits for separate snapshot validation.
    """
    if head() != start_head or not model.strip():
        raise SystemExit(
            "Preservation requires the current starting HEAD and model. Check both before retrying."
        )
    if not dirty():
        print(f"Clean checkout. HEAD {start_head}")
        return
    git("add", "--all")
    git(
        "commit",
        "--quiet",
        "--no-verify",
        "-m",
        commit_message("Preserve manual changes", model),
    )
    commit = head()
    print(
        f"Preserved {commit}. Use this commit for the summary.",
        flush=True,
    )


def validate_preservation(start_head, commit):
    """Validate the original snapshot even if another chat has advanced main."""
    if parallel.git("branch", "--show-current"):
        raise SystemExit("Preservation validation requires a detached checkout.")
    if git("rev-parse", commit + "^").decode().strip() != start_head:
        raise SystemExit("Preservation parent differs from the observed batch.")
    buddy_tools.prepare()
    result = subprocess.run(
        [
            sys.executable,
            Path(__file__).with_name("pre_commit.py"),
            "--preserved",
            commit,
        ],
        check=False,
    )
    if result.returncode:
        print(
            "Record the validation findings and address them in the follow-up commit.",
            flush=True,
        )
    timestamp = int(git("show", "-s", "--format=%ct", commit))
    day = notebook_time(datetime.fromtimestamp(timestamp, UTC))
    print(
        f"Summary path: journal/manual-changes/{day:%Y/%m/%d}/{commit}.md", flush=True
    )


def advance(args):
    if head() != args.head:
        raise SystemExit("HEAD changed. Reconcile before finishing.")
    latest = parallel.tip()
    if latest != args.head:
        if not parallel.includes(latest, args.head):
            raise SystemExit(
                "Unexpected divergent HEAD. Reconcile local changes first."
            )
        print(
            f"Incoming main {args.head}..{latest}. Review relevant concurrent changes."
        )
        git("merge", "--ff-only", "--no-autostash", latest)
        args.head = head()
        print(f"Updated turn HEAD {args.head}", flush=True)


def finish(args):
    """Prepare a resumable finish from CLI arguments and a journal body on stdin.

    Verify HEAD and hook configuration before formatting the prospective journal in
    memory. Save its expected hashes and commit message exclusively, then delegate the
    actual write, commit and push to resume.
    """
    if head() != args.head:
        raise SystemExit(
            "HEAD changed. Reconcile the turn with current main before finishing."
        )
    body = sys.stdin.read().strip()
    if not all((body, args.model.strip(), args.subject.strip())):
        raise SystemExit("Provide a journal entry, model identity and commit subject.")
    advance(args)
    prettier = buddy_tools.prepare() / "prettier"
    now = notebook_time()
    journal = Path("journal") / now.strftime("%Y/%m/%d.md")
    journal.parent.mkdir(parents=True, exist_ok=True)
    new_day = not journal.exists() or journal.stat().st_size == 0
    prefix = f"# {now:%B} {now.day}, {now:%Y}\n" if new_day else ""
    entry = prefix + f"\n## {now.isoformat(timespec='seconds')}\n\n{body}\n"
    before = journal.read_bytes() if journal.exists() else b""
    with timed("Journal formatting"):
        formatted = subprocess.run(
            [prettier, "--stdin-filepath", str(journal)],
            input=before + entry.encode(),
            capture_output=True,
            check=True,
        ).stdout
    state = {
        "head": args.head,
        "journal": str(journal),
        "entry": entry,
        "before": digest(before),
        "formatted": digest(formatted),
        "message": commit_message(args.subject, args.model),
    }
    path = state_path(args.head)
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        raise SystemExit(f"A finish is pending. Use turn.py resume --head {args.head}.")
    with path.open("x") as stream:
        json.dump(state, stream)
    return resume(args)


def digest(data):
    """Return the SHA-256 hex digest of exact bytes, including line endings."""
    return hashlib.sha256(data).hexdigest()


def state_path(base):
    """Build the local retry filename from a full lowercase Git commit ID.

    Reject abbreviated IDs and path components before using the argument on disk.
    """
    if len(base) != 40 or any(c not in "0123456789abcdef" for c in base):
        raise SystemExit("Supply the full starting commit SHA.")
    return Path(".cache") / f"finish-{base}.json"


def resume(args):
    """Continue a saved finish without duplicating the journal entry or commit.

    Accept the original journal or the expected raw or formatted append. If HEAD
    advanced, verify the parent, message and committed journal before retrying the
    push. Keep the retry record until the push succeeds.
    """
    path = state_path(args.head)
    state = json.loads(path.read_text())
    if "commit" in state:
        return parallel.publish(
            state, path, commit_turn, getattr(args, "reviewed", False)
        )
    if "journal" not in state:
        if head() == args.head:
            commit_turn(state["message"])
        elif (
            git("show", "-s", "--format=%P", "HEAD").decode().strip() != args.head
            or git("show", "-s", "--format=%B", "HEAD").decode().strip()
            != state["message"]
        ):
            raise SystemExit("Unexpected follow-up commit.")
        return publish(state, path)
    journal = Path(state["journal"])
    entry = state["entry"].encode()
    if head() != args.head:
        # A commit may have succeeded immediately before interruption.
        if (
            git("show", "-s", "--format=%P", "HEAD").decode().strip() != args.head
            or git("show", "-s", "--format=%B", "HEAD").decode().strip()
            != state["message"]
        ):
            raise SystemExit("HEAD moved to another change. Reconcile before resuming.")
        content = git("show", f"HEAD:{journal}")
        if digest(content) != state["formatted"] and (
            not content.endswith(entry)
            or digest(content[: -len(entry)]) != state["before"]
        ):
            raise SystemExit("The committed journal does not match this turn.")
    else:
        content = journal.read_bytes() if journal.exists() else b""
        if digest(content) == state["before"]:
            from items import write_note

            write_note(journal, (content + entry).decode())
        elif digest(content) != state["formatted"] and (
            not content.endswith(entry)
            or digest(content[: -len(entry)]) != state["before"]
        ):
            raise SystemExit(
                "The journal changed independently. Reconcile before resuming."
            )
        print(
            f"Journal prepared. To retry: turn.py resume --head {args.head}", flush=True
        )
        commit_turn(state["message"])
    return publish(state, path)


def publish(state, path):
    state["commit"] = head()
    parallel.save(path, state)
    parallel.event("turn", "committed", revision=head())
    with timed("Push"):
        return parallel.publish(state, path, commit_turn)


def followup(args):
    """Publish a linked review without adding another journal entry."""
    if not args.model.strip() or not args.subject.strip():
        raise SystemExit("Provide the model identity and commit subject.")
    advance(args)
    path = state_path(args.head)
    path.parent.mkdir(exist_ok=True)
    with path.open("x") as out:
        json.dump(
            {"head": args.head, "message": commit_message(args.subject, args.model)},
            out,
        )
    print(f"To retry: turn.py resume --head {args.head}", flush=True)
    return resume(args)


def commit_turn(message):
    """Synchronize items, stage all changes and commit through the configured hook.

    Propagate failures so the saved finish remains available for a retry.
    """
    with timed("Item sync"):
        subprocess.run(
            ["uv", "run", "python", "system/scripts/items.py", "sync"], check=True
        )
    git("add", "--all")
    # The hook reports validation findings. Quiet commit suppresses changed paths.
    with timed("Commit including hook"):
        result = subprocess.run(
            ["git", "commit", "--quiet", "-m", message], check=False
        )
        if result.returncode:
            parallel.event(
                "commit",
                "failed",
                reason="Check staged validation and retry the saved finish.",
            )
            result.check_returncode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    opening = commands.add_parser("start")
    opening.add_argument("--model")
    identity = opening.add_mutually_exclusive_group(required=True)
    identity.add_argument(
        "--new", action="store_true", help="generate a worktree UUID once"
    )
    identity.add_argument("--chat", help="reuse the ID printed by start")
    choice = opening.add_mutually_exclusive_group()
    choice.add_argument("--delivery", choices=("recover", "continue"))
    choice.add_argument("--edits", choices=("process", "continue"))
    preparing = commands.add_parser("prepare")
    preparing.add_argument("names", nargs="+")
    commands.add_parser("refresh")
    retry = commands.add_parser("resume")
    retry.add_argument("--head", required=True)
    retry.add_argument("--reviewed", action="store_true")
    for action in ("finish", "followup"):
        close = commands.add_parser(action)
        for option in ("head", "model", "subject"):
            close.add_argument("--" + option, required=True)
    args = parser.parse_args()
    if git("rev-parse", "--show-prefix").strip():
        raise SystemExit("Run from the repository root.")
    if args.command == "start":
        if args.edits == "process" and not args.model:
            raise SystemExit("Processing requires --model.")
        print("Start time", notebook_time().isoformat())
        with timed("Start total"):
            start(args)
    elif args.command == "prepare":
        from repositories import prepare

        sys.exit(0 if prepare(args.names, parallel.regular()) else 1)
    elif args.command == "refresh":
        end()
    else:
        if git("branch", "--show-current").strip():
            raise SystemExit("Finish in the detached chat checkout.")
        published = None
        try:
            with timed("Finish total"):
                published = {"finish": finish, "resume": resume, "followup": followup}[
                    args.command
                ](args)
        finally:
            end(published)
            print("Finish time", notebook_time().isoformat())
