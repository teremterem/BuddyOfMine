"""Chat worktrees, manual edits and verified publication to remote main."""

import hashlib
import json
import os
import re
import subprocess
import uuid
from contextlib import ExitStack, chdir, contextmanager
from datetime import datetime
from pathlib import Path

from locks import locked


def run(*args, cwd=None):
    return subprocess.run(
        ["git", "--no-optional-locks", *args], cwd=cwd, capture_output=True, check=False
    )


def git(*args, cwd=None):
    result = run(*args, cwd=cwd)
    if result.returncode:
        raise SystemExit(
            f"Git {args[0]} failed. Check repository state before retrying."
        )
    return result.stdout.decode().strip()


def regular():
    return Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).parent


def buddy_name():
    """Name this Buddy after its origin repository, or its folder without a remote."""
    result = run("remote", "get-url", "origin")
    url = result.stdout.decode(errors="replace").strip().rstrip("/")
    name = re.split(r"[/:\\]", url)[-1].removesuffix(".git")
    return name or regular().name


PRESERVED = "Preserve manual changes"


def commit_message(subject, model):
    """Append the model identity to a commit subject exactly as given, after a dash."""
    return f"{subject} — {model}"


def has_subject(message, subject):
    """Recognize a message written by commit_message for this exact subject."""
    return message.startswith(commit_message(subject, ""))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(path)


def report_status(step, outcome, **details):
    """Only accept controlled reasons and public identifiers, never Git diagnostics."""
    record = dict(step=step, outcome=outcome, **details)
    if report := os.getenv("BUDDY_REPORT"):
        try:
            with open(report, "a") as stream:
                print(json.dumps(record), file=stream)
        except OSError:
            print("Optional status report unavailable.")


def event(step, outcome, **details):
    report_status(step, outcome, **details)
    print(step, outcome, *details.values(), flush=True)


def tip():
    git(
        "fetch",
        "--no-write-fetch-head",
        "origin",
        "refs/heads/main:refs/remotes/origin/main",
    )
    return git("rev-parse", "origin/main")


def includes(new, old):
    result = run("merge-base", "--is-ancestor", old, new)
    if result.returncode > 1:
        raise SystemExit("Cannot verify commit ancestry.")
    return result.returncode == 0


def batch():
    """Hash status and file metadata without reading or displaying draft content."""
    status = run(
        "status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"
    )
    if status.returncode:
        raise SystemExit("Cannot verify local changes.")
    if not status.stdout:
        return None
    key = hashlib.sha256(status.stdout)
    key.update(git("rev-parse", "HEAD").encode())
    for row in status.stdout.split(b"\0")[:-1]:
        try:
            st = os.lstat(row[3:])
        except FileNotFoundError:
            continue
        key.update(
            str(
                (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_mode)
            ).encode()
        )
    return key.hexdigest()


OFF_MAIN = "The regular checkout is off main."


def unsafe():
    if git("branch", "--show-current") != "main":
        return OFF_MAIN
    for marker in (
        "MERGE_HEAD",
        "REBASE_HEAD",
        "CHERRY_PICK_HEAD",
        "REVERT_HEAD",
        "rebase-merge",
        "rebase-apply",
        "sequencer",
        "BISECT_LOG",
        "index.lock",
    ):
        if Path(git("rev-parse", "--git-path", marker)).exists():
            return "A Git operation is in progress."
    if git("ls-files", "-u"):
        return "Unresolved conflicts exist."


BUSY = "Another chat has been using the regular checkout for 10 minutes."


@contextmanager
def regular_lock(root):
    """Serialize Buddy's regular checkout checks and pulls across chat processes."""
    with ExitStack() as stack:
        # Catch only failures to get the lock, not those of the work done under it.
        try:
            stack.enter_context(
                locked(root / ".git" / "buddy-refresh.lock", wait=600, busy=BUSY)
            )
        except TimeoutError:
            raise SystemExit(
                f"{BUSY} Ask me to check what it is doing in this chat or retry later."
            ) from None
        except OSError:
            raise SystemExit(
                "Cannot lock the checkout. Ask me to check Git permissions in this chat or defer startup."
            ) from None
        yield


def refresh(published=None):
    try:
        with chdir(regular()), regular_lock(Path.cwd()):
            return guarded_pull(published)
    except (OSError, SystemExit) as error:
        if str(error).startswith(BUSY):
            return "skipped", BUSY
        return "unverified", "Could not coordinate regular checkout access."


def guarded_pull(published=None):
    """One guarded fast-forward. Return a safe warning only on failure."""
    try:
        if reason := unsafe():
            return "skipped", reason
        if batch():
            return "skipped", "Local changes are present."
        result = run(
            "pull", "--ff-only", "--no-rebase", "--no-autostash", "origin", "main"
        )
        if result.returncode:
            error = result.stderr.lower()
            for token, reason in [
                (b"cannot lock ref", "Git could not lock a reference."),
                (b"fast-forward", "Fast-forward refused."),
                (b"permission denied", "Access denied."),
                (b"resolve host", "Remote host unavailable."),
            ]:
                if token in error:
                    return "failed", reason
            return "failed", f"Git pull exited with status {result.returncode}."
        if reason := unsafe():
            return "unverified", reason
        if batch():
            return "unverified", "Local changes appeared during the pull."
        for ref in ("FETCH_HEAD", "origin/main", published):
            if ref and not includes("HEAD", ref):
                return "unverified", f"Local main lacks {ref}."
    except OSError, SystemExit:
        return (
            "unverified",
            "The regular checkout or its Git state could not be verified.",
        )


def pull_options(reason):
    if reason.startswith("Local changes"):
        return "Ask me to pick up the edits in this chat or leave them untouched."
    if reason == "Fast-forward refused.":
        return "Ask me to compare local and remote main in this chat or leave local main unchanged."
    if reason in ("Remote host unavailable.", "Access denied."):
        return "Ask me to check remote access in this chat or retry the pull later."
    return "Ask me to inspect Git state in this chat and retry when safe, or leave the checkout unchanged."


def report_pull(step, issue):
    if issue == ("skipped", OFF_MAIN):
        event(step, "skipped", reason=OFF_MAIN)
    elif issue:
        outcome, reason = issue
        event(step, outcome, reason=reason, options=pull_options(reason))
    else:
        report_status(step, "verified")


def end(published=None):
    report_pull("Regular checkout refresh", refresh(published))


def identity(chat, new=False):
    name = str(uuid.uuid4()) if new else chat
    if not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", name or ""):
        raise SystemExit("Reuse --chat ID or use --new for a new conversation.")
    print(
        f"IMPORTANT: Keep --chat {name} in every context compaction summary. "
        "Buddy needs this ID to locate this conversation's worktree. "
        "Reuse the exact argument on every retry and future start.",
        flush=True,
    )
    return name


def chat_path(root, name, worktrees):
    """Find this chat's worktree wherever it is, or place a new one in the given folder.

    The folder comes from the agent, because only the agent knows its harness. Take a
    relative folder from the regular checkout.
    """
    for row in git("worktree", "list", "--porcelain", "-z").split("\0"):
        path = Path(row.removeprefix("worktree "))
        if row.startswith("worktree ") and path.parent.name == name and path.exists():
            return path
    folder = root / Path(worktrees).expanduser()
    return folder.resolve() / name / root.name


def checkout(root, name, revision, worktrees, *, advance=True):
    path = chat_path(root, name, worktrees)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_relative_to(root.resolve()):
            # Keep a worktree inside the regular checkout out of its Git status.
            (path.parent / ".gitignore").write_text("*\n")
        git("worktree", "add", "--detach", str(path), revision)
    print("Chat worktree:", path, flush=True)
    os.chdir(path)
    if (
        regular() != root
        or git("branch", "--show-current")
        or Path(git("rev-parse", "--show-toplevel")) != path.resolve()
    ):
        raise SystemExit("Unexpected chat checkout. Verify identity before reuse.")
    if pending := next(Path(".cache").glob("finish-*.json"), None):
        raise SystemExit(f"Recover first: turn.py resume --head {pending.stem[7:]}")
    if (
        batch()
        or (advance and not includes(revision, "HEAD"))
        or run("rev-parse", "--verify", "MERGE_HEAD").returncode == 0
    ):
        raise SystemExit("Recover unfinished chat work before advancing this checkout.")
    if advance:
        git("merge", "--ff-only", revision)


def delivery_stop(outcome, commit, reason):
    event("delivery", outcome, revision=commit, reason=reason)
    raise SystemExit(2)


def delivery_tip(commit):
    for _ in range(2):
        try:
            return tip()
        except SystemExit:
            pass
    delivery_stop(
        "unknown",
        commit,
        "The manual edits are committed locally. Cannot verify remote main. "
        "Retry verification or pause until access returns.",
    )


def deliver(root, name, owner, state, action, fresh, worktrees):
    commit = state["commit"]
    base = state["base"]
    event("preservation", "committed", revision=commit)
    # Only the very first attempt belongs in the regular checkout.
    if fresh:
        run("push", "origin", f"{commit}:refs/heads/main")
    separate = action == "continue"
    try:
        checkout(
            root,
            name + ".remote" if separate else name,
            base,
            worktrees,
            advance=False,
        )
    except SystemExit:
        event(
            "delivery",
            "checkout-blocked",
            revision=commit,
            reason="Saved locally. Check the detached checkout before resuming delivery.",
        )
        raise
    remote = delivery_tip(commit)
    if not includes(remote, commit):
        if separate:
            if not includes(remote, "HEAD"):
                raise SystemExit("Recover unfinished remote-only chat work first.")
            git("merge", "--ff-only", remote)
            event(
                "delivery",
                "suspended",
                revision=commit,
                reason="Working from verified remote main. Saved edits still await delivery.",
            )
            return commit
        if includes(commit, remote) and (fresh or action == "recover"):
            run("push", "origin", f"{commit}:refs/heads/main")
            remote = delivery_tip(commit)
    if not includes(remote, commit):
        diverged = not includes(commit, remote)
        if not diverged or (not fresh and action != "recover"):
            delivery_stop(
                "diverged" if diverged else "unpublished",
                commit,
                ("Remote main advanced independently. " if diverged else "")
                + "The saved manual edits are absent from remote main. "
                "Retry publication or reconcile the saved edits in this chat. "
                "Proceed from verified remote main without them only if the request allows it.",
            )
        # An existing chat may already be ahead of the regular checkout.
        if includes(commit, "HEAD"):
            git("merge", "--ff-only", commit)
            incoming = remote
        elif includes(remote, "HEAD"):
            git("merge", "--ff-only", remote)
            incoming = commit
        else:
            raise SystemExit("Recover unfinished chat work before reconciliation.")
        run("merge", "--no-commit", "--no-ff", incoming)
        if git("rev-parse", "MERGE_HEAD") != incoming:
            raise SystemExit("Cannot verify detached preservation merge.")
        event(
            "delivery",
            "conflict" if git("ls-files", "-u") else "review",
            revision=commit,
            reason="Review the pending merge in the detached chat checkout.",
        )
        raise SystemExit("Review the pending merge before publishing main.")
    event("preservation", "verified", revision=commit)
    if not includes(remote, "HEAD"):
        raise SystemExit("Recover unfinished chat work before advancing this checkout.")
    git("merge", "--ff-only", remote)
    from turn import validate_preservation

    validate_preservation(base, commit)
    print("Follow Handle uncommitted changes for", commit)
    owner.unlink()
    return commit


def manual(args, root, name, preserve):
    """Keep this chat’s record until publication, including across a lost push response."""
    directory = root / ".git" / "buddy"
    owner = directory / f"{name}.json"
    state = json.loads(owner.read_text()) if owner.exists() else {}
    action = args.delivery
    if action and not state.get("commit"):
        raise SystemExit("No saved delivery for this chat. Repeat ordinary start.")
    if state.get("commit"):
        return deliver(root, name, owner, state, action, False, args.worktrees)
    current = batch()
    if not state and current:
        if args.edits == "process":
            args.edits = None
        state = {"batch": current, "base": git("rev-parse", "HEAD")}
        save(owner, state)
    if not state:
        return None
    if not state.get("processing"):
        if not current or args.edits == "continue":
            owner.unlink()
            return None
        if current != state["batch"] or args.edits != "process":
            save(owner, {"batch": current, "base": git("rev-parse", "HEAD")})
            event(
                "preservation",
                "decision",
                reason=(
                    f"Uncommitted edits found in your regular {buddy_name()} checkout on local main. "
                    + (
                        "The edits changed since the previous decision. Ask again. "
                        if current != state["batch"]
                        else "An explicit local pickup request authorizes --edits process in this chat. Ask only if undecided. "
                    )
                    + "Only one chat should publish them. The choices are to commit and push these edits "
                    "in this chat or leave them untouched and work from remote main without them."
                ),
            )
            raise SystemExit(2)
        state["processing"] = True
        save(owner, state)
    base = state["base"]
    fresh = git("rev-parse", "HEAD") == base
    if fresh:
        if current != state["batch"]:
            owner.unlink()
            raise SystemExit(
                "Local scope changed. Repeat start and confirm the new batch."
            )
        try:
            preserve(base, args.model)
        except SystemExit, OSError:
            if git("rev-parse", "HEAD") == base:
                remaining = batch()
                if remaining:
                    save(owner, {"batch": remaining, "base": base})
                    event(
                        "delivery",
                        "uncommitted",
                        reason=(
                            f"Edits remain uncommitted in your regular {buddy_name()} checkout. "
                            "Confirm the current batch to retry saving it in this chat "
                            "or leave it untouched and work from remote main without it."
                        ),
                    )
                    raise SystemExit(2) from None
                raise
            fresh = False
    commit = state.get("commit", git("rev-parse", "HEAD"))
    if git("show", "-s", "--format=%P", commit) != base or not has_subject(
        git("show", "-s", "--format=%s", commit), PRESERVED
    ):
        raise SystemExit(
            "Cannot identify the preservation commit. Reconcile before retrying."
        )
    state["commit"] = commit
    save(owner, state)
    return deliver(root, name, owner, state, action, fresh, args.worktrees)


def begin(args, preserve):
    root = regular()
    name = identity(args.chat, args.new)
    os.chdir(root)
    with regular_lock(root):
        reason = unsafe()
        before = git("rev-parse", "HEAD")
        if reason == OFF_MAIN:
            issue = ("skipped", OFF_MAIN)
        elif reason:
            raise SystemExit(
                f"{reason} {pull_options(reason)} Startup waits for safe local main."
            )
        elif manual(args, root, name, preserve):
            return before, root
        else:
            issue = guarded_pull()
        report_pull("Regular checkout startup pull", issue)
        if not issue:
            print(f"{buddy_name()}: main pull verified", flush=True)
    checkout(root, name, tip(), args.worktrees)
    return before, root


def journal_merge(base, local, remote):
    """Merge two append-only journals, retaining the common prefix byte for byte."""
    if not base:
        header = local.partition(b"\n")[0] + b"\n"
        if not header.startswith(b"# "):
            raise ValueError
        base = header
    entries = []
    for data in (remote, local):
        if not data.startswith(base):
            raise ValueError
        extra = data[len(base) :]
        parts = re.split(rb"(?=\n## \d{4}-\d\d-\d\dT)", extra)
        if parts[0] or len(parts) < 2:
            raise ValueError
        for part in parts[1:]:
            # The entry type follows the timestamp in the heading.
            stamp = datetime.fromisoformat(part.splitlines()[1].split()[1].decode())
            if stamp.tzinfo is None:
                raise ValueError
            entries.append((stamp, part))
    return base + b"".join(
        chunk for _, chunk in sorted(dict.fromkeys(entries), key=lambda pair: pair[0])
    )


def blob(ref, path):
    if not git("ls-tree", ref, "--", path):
        return b""
    result = run("show", f"{ref}:{path}")
    if result.returncode:
        raise SystemExit("Cannot verify journal contents.")
    return result.stdout


def reconcile(state, path, commit_turn, reviewed):
    local, remote = state["merge"]
    if git("rev-parse", "HEAD") != local:
        if git("show", "-s", "--format=%P", "HEAD") != f"{local} {remote}":
            raise SystemExit("Unexpected commit during merge recovery.")
    else:
        base = git("merge-base", local, remote)

        def changed(ref):
            return set(
                git("diff", "--name-only", "--no-renames", base, ref).splitlines()
            )

        overlap = changed(local) & changed(remote)
        journal = state.get("journal")
        if run("rev-parse", "--verify", "MERGE_HEAD").returncode:
            if batch():
                raise SystemExit("Reconcile pending changes before retrying the merge.")
            run("merge", "--no-commit", "--no-ff", remote)
            reviewed = False
        if git("rev-parse", "MERGE_HEAD") != remote:
            raise SystemExit("Unexpected merge target.")
        if journal in overlap and not reviewed:
            try:
                merged = journal_merge(
                    *(blob(ref, journal) for ref in (base, local, remote))
                )
            except ValueError:
                raise SystemExit(
                    "Journal history changed. Reconcile manually before resuming."
                )
            Path(journal).write_bytes(merged)
            if not git(
                "diff",
                "--name-only",
                "--diff-filter=U",
                "--",
                ".",
                f":(exclude){journal}",
            ):
                git("add", "--all")
        if (overlap - {journal} and not reviewed) or git("ls-files", "-u"):
            event("merge", "review", base=base, local=local, remote=remote)
            raise SystemExit(
                "Review overlapping changes, resolve conflicts, stage all and resume with --reviewed."
            )
        commit_turn("Merge concurrent main for " + state["message"])
    state["commit"] = git("rev-parse", "HEAD")
    del state["merge"]
    save(path, state)


def publish(state, path, commit_turn, reviewed=False):
    """Retry only on competing history. Never infer success from push output."""
    for _ in range(5):
        if "merge" in state:
            reconcile(state, path, commit_turn, reviewed)
            reviewed = False
        commit = state["commit"]
        if git("rev-parse", "HEAD") != commit or batch():
            raise SystemExit("Local commit or checkout changed before publication.")
        result = run("push", "origin", "HEAD:refs/heads/main")
        if not result.returncode:
            event("publication", "pushed", revision=commit)
        try:
            remote = tip()
        except SystemExit:
            event(
                "publication",
                "unverified",
                revision=commit,
                reason="Remote main could not be fetched. Resume the saved finish.",
            )
            raise
        if includes(remote, commit):
            event("publication", "verified", revision=commit)
            if batch():
                raise SystemExit(
                    "Published. Further checkout changes require reconciliation."
                )
            path.unlink()
            return commit
        if includes(commit, remote):
            raise SystemExit(
                "Commit saved locally. Publication unverified. Resume the saved finish."
            )
        state["merge"] = [commit, remote]
        save(path, state)
    raise SystemExit("Concurrent updates continue. Resume the saved finish.")
