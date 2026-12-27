"""Prepare a chat worktree and publish recoverable turns to remote main."""

import argparse
import hashlib
import json
import shlex
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter

import buddy_tools
import items
import journal_tools
import notebook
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
    journal_tools.report_pending()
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
        commit_message(parallel.PRESERVED, model),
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
    journal_tools.open_manual(commit)
    print(
        f"The journal entry for {commit} waits for a description. Follow Handle "
        "uncommitted changes, then run journal_tools.py manual before finishing.",
        flush=True,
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


def plan_items(page, drafts):
    """Reconcile items in memory and close the checked ones into a journal page.

    Return the checked lines by ID and the note changes to save. Leave items checked
    in a manual commit that another chat is still describing.
    """
    elsewhere = journal_tools.handled_elsewhere(drafts)

    def skip(key, line):
        return key in elsewhere or journal_tools.label(line) in elsewhere

    try:
        with items.locked():
            notes = items.read_notes()
            originals = items.original_text(notes)
            closed = items.read_closures()
            assigned = items.update(notes, closed)
            rows = items.close(notes, page, closed, skip)
            changes = items.planned_changes(notes, originals)
    except (TimeoutError, ValueError) as error:
        raise SystemExit(str(error)) from None
    for key, domain, priority in assigned:
        print(f"New item {key} | {domain} | {'closed' if key in rows else priority}")
    items.report_waiting(notes)
    planned = {
        str(path): {
            "before": digest((originals[path] or "").encode()),
            "content": content,
        }
        for path, content in changes.items()
    }
    return rows, planned


def write_items(state, path):
    """Save the planned note changes once, continuing after an interruption."""
    with items.locked():
        for name, change in state.get("items", {}).items():
            note = Path(name)
            # Planning read the note as text, which turns CRLF line endings into LF.
            current = digest(note.read_text().encode() if note.exists() else b"")
            if current == digest((change["content"] or "").encode()):
                continue
            if current != change["before"]:
                raise SystemExit(
                    f"{name} changed since the finish was prepared. Restore its earlier "
                    "contents, resume, then make the change again."
                )
            items.write_note(note, change["content"])
    state["items"] = {}
    parallel.save(path, state)


def compose_entries(kind, body, drafts, rows):
    """Order this finish's entries and put each closed item where it was checked.

    The user's own edits come first, then the request, then what was deleted. An item
    the user checked by hand belongs to that manual change. The rest belong to the
    request. Everything deleted in one commit shares one entry. Deletions without a
    commit are Buddy's own and land together in the one this finish creates.
    """
    rows = dict(rows)
    manual, deleted = [], {}
    for _, draft in drafts:
        if draft["type"] == notebook.DELETED:
            deleted.setdefault(draft["commit"], []).append(draft)
            continue
        text = journal_tools.render_manual(draft)
        checked = journal_tools.checked_by_hand(draft["commit"])
        by_hand = [
            rows.pop(key)
            for key, row in list(rows.items())
            if key in checked or journal_tools.label(row.splitlines()[0]) in checked
        ]
        manual.append((draft["type"], journal_tools.with_closed(text, by_hand)))
    request = (kind, journal_tools.with_closed(body, list(rows.values())))
    deletions = [
        (notebook.DELETED, journal_tools.render_deleted(group))
        for group in deleted.values()
    ]
    return [*manual, request, *deletions]


def finish(args):
    """Prepare a resumable finish from CLI arguments and a journal body on stdin.

    Verify HEAD and hook configuration, then plan the item changes and format the
    prospective journal in memory. Save both with the commit message exclusively, then
    delegate the actual writes, commit and push to resume.
    """
    if head() != args.head:
        raise SystemExit(
            "HEAD changed. Reconcile the turn with current main before finishing."
        )
    if not all((args.model.strip(), args.subject.strip())):
        raise SystemExit("Provide the model identity and commit subject.")
    body = journal_tools.require_text(sys.stdin.read())
    kind = getattr(args, "type", notebook.USER_REQUEST)
    # Checkpoint records leave waiting entries for the user's next request.
    drafts = journal_tools.ready() if kind == notebook.USER_REQUEST else []
    advance(args)
    path = state_path(args.head)
    if path.exists():
        raise SystemExit(f"A finish is pending. Use turn.py resume --head {args.head}.")
    prettier = buddy_tools.prepare() / "prettier"
    now = notebook_time()
    page = Path("journal") / now.strftime("%Y/%m/%d.md")
    page.parent.mkdir(parents=True, exist_ok=True)
    new_day = not page.exists() or page.stat().st_size == 0
    prefix = f"# {now:%B} {now.day}, {now:%Y}\n" if new_day else ""
    rows, planned = {}, {}
    if kind == notebook.USER_REQUEST:
        with timed("Item planning"):
            rows, planned = plan_items(page, drafts)
    entries = compose_entries(kind, body, drafts, rows)
    entry = prefix + journal_tools.compose(now, entries)
    before = page.read_bytes() if page.exists() else b""
    with timed("Journal formatting"):
        formatted = subprocess.run(
            [prettier, "--stdin-filepath", str(page)],
            input=before + entry.encode(),
            capture_output=True,
            check=True,
        ).stdout
    state = {
        "head": args.head,
        "journal": str(page),
        "entry": entry,
        "before": digest(before),
        "formatted": digest(formatted),
        "message": commit_message(args.subject, args.model),
        "drafts": [str(draft) for draft, _ in drafts],
        "items": planned,
    }
    path.parent.mkdir(exist_ok=True)
    with path.open("x") as stream:
        json.dump(state, stream)
    if rows:
        print("Closed in the journal:", ", ".join(rows))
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

    Accept the original journal or the expected raw or formatted append, then save the
    planned item changes if that has not happened yet. If HEAD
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
    page = Path(state["journal"])
    entry = state["entry"].encode()
    if head() != args.head:
        # A commit may have succeeded immediately before interruption.
        if (
            git("show", "-s", "--format=%P", "HEAD").decode().strip() != args.head
            or git("show", "-s", "--format=%B", "HEAD").decode().strip()
            != state["message"]
        ):
            raise SystemExit("HEAD moved to another change. Reconcile before resuming.")
        content = git("show", f"HEAD:{page}")
        if digest(content) != state["formatted"] and (
            not content.endswith(entry)
            or digest(content[: -len(entry)]) != state["before"]
        ):
            raise SystemExit("The committed journal does not match this turn.")
    else:
        content = page.read_bytes() if page.exists() else b""
        if digest(content) == state["before"]:
            items.write_note(page, (content + entry).decode())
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
        write_items(state, path)
        commit_turn(state["message"])
    return publish(state, path)


def publish(state, path):
    state["commit"] = head()
    parallel.save(path, state)
    # The commit now holds the entries that were waiting.
    for draft in state.get("drafts", []):
        Path(draft).unlink(missing_ok=True)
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
    opening.add_argument(
        "--worktrees",
        required=True,
        metavar="FOLDER",
        help="where your harness keeps Git worktrees, absolute or relative to the "
        "regular checkout, or .cache/worktrees if it has no such folder",
    )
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
        if action == "finish":
            close.add_argument(
                "--type",
                choices=(notebook.USER_REQUEST, notebook.CHECKPOINT),
                default=notebook.USER_REQUEST,
                help="journal entry type, set to Checkpoint only by the checkpoint script",
            )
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
