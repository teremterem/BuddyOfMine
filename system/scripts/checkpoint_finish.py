"""Finish an already merged checkpoint without requesting another merge.

Verify and publish the tag, reconcile main, record completion and establish the
successor draft. Reuse matching journal records and PRs after interruption.
"""

import json
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from time import monotonic

import notebook
import turn
from checkpoint import ancestor, output, tag_name
from parallel import has_subject


@contextmanager
def phase(label):
    """Report elapsed seconds for a checkpoint phase on success or failure."""
    start = monotonic()
    try:
        yield
    finally:
        print(f"{label} took {monotonic() - start:.1f}s", flush=True)


def tips():
    """Read live main and curated commit IDs from origin keyed by branch name."""
    return {
        ref.split("/")[-1]: sha
        for sha, ref in (
            line.split()
            for line in output(
                "git", "ls-remote", "origin", "refs/heads/main", "refs/heads/curated"
            ).splitlines()
        )
    }


def git_remote_main():
    """Resolve the local origin/main tracking ref without contacting the server."""
    return output("git", "rev-parse", "origin/main")


def guard(main, curated):
    """Stop if local work appeared or either remote branch moved since inspection."""
    if (
        turn.dirty()
        or turn.head() != main
        or tips() != {"main": main, "curated": curated}
    ):
        raise SystemExit("Checkout or branch tips changed. Refresh before continuing.")


def publish(tag, merged, local, remote):
    """Publish a missing checkpoint tag and verify its remote commit.

    Refuse conflicting targets. Prefer the peeled remote value when an annotated tag
    exists so the comparison uses the commit ID.
    """
    ref = "refs/tags/" + tag
    if any(value and value != merged for value in (local, remote)):
        raise SystemExit("Tag collision.")
    if not remote:
        if not local:
            turn.git("tag", "--no-sign", tag, merged)
        turn.git("push", "origin", f"{merged}:{ref}")
    refs = {
        refname: sha
        for sha, refname in (
            line.split()
            for line in output(
                "git", "ls-remote", "origin", ref, ref + "^{}"
            ).splitlines()
        )
    }
    if refs.get(ref + "^{}", refs.get(ref)) != merged:
        raise SystemExit("Remote tag could not be verified.")


def recorded(marker):
    """Check for a literal marker in the checkpoint entries committed at HEAD.

    Any other entry could quote the marker, so only Checkpoint entries count. A failed
    Git search must stop recovery because an unknown result could lead to a duplicate
    journal entry.
    """
    result = subprocess.run(
        [
            "git",
            "grep",
            "-l",
            "-z",
            "-F",
            marker,
            "HEAD",
            "--",
            "journal/",
        ],
        capture_output=True,
        check=False,
    )
    if result.returncode not in (0, 1):
        raise SystemExit("Cannot verify checkpoint journal.")
    return any(
        kind == notebook.CHECKPOINT and marker in text
        for name in result.stdout.split(b"\0")
        if name
        for _, _, kind, text in notebook.parse(turn.git("show", name).decode())
    )


def record(subject, body, model):
    """Run the ordinary finish helper at the current HEAD with body on stdin.

    Wait for the journal commit and push to complete before advancing the checkpoint.
    """
    subprocess.run(
        [
            sys.executable,
            "system/scripts/turn.py",
            "finish",
            "--head",
            turn.head(),
            "--model",
            model,
            "--subject",
            subject,
            "--type",
            notebook.CHECKPOINT,
        ],
        input=body,
        text=True,
        check=True,
    )


def recover(number):
    """Resume pending completion or successor records for this PR number.

    Allow an outstanding journal edit owned by the saved finish. Stop if any other
    path has changed so recovery cannot commit unrelated work.
    """
    for path in Path(".cache").glob("finish-*.json"):
        state = json.loads(path.read_text())
        if any(
            has_subject(state["message"], subject)
            for subject in (
                f"Record checkpoint #{number}",
                f"Record successor of #{number}",
            )
        ):
            # A pending finish may own a journal edit, never unrelated work.
            if turn.dirty():
                page = state["journal"]
                if turn.git(
                    "status",
                    "--porcelain=v1",
                    "-z",
                    "--untracked-files=all",
                    "--",
                    ".",
                    f":(exclude){page}",
                ):
                    raise SystemExit("Unrelated changes during checkpoint recovery.")
            subprocess.run(
                [
                    sys.executable,
                    "system/scripts/turn.py",
                    "resume",
                    "--head",
                    state["head"],
                ],
                check=True,
            )


def pull(repo, base, head, title, body, draft, existing_only=False):
    """Find or create an open PR for the requested repository and branch pair.

    Reject ambiguous matches. In existing-only mode stop if the previously recorded PR
    disappeared. Verify the returned direction in either case.
    """
    endpoint = f"repos/{repo}/pulls"
    rows = json.loads(
        output(
            "gh",
            "api",
            "--method",
            "GET",
            endpoint,
            "-f",
            "state=open",
            "-f",
            "base=" + base,
            "-f",
            "head=" + repo.split("/")[0] + ":" + head,
        )
    )
    if len(rows) > 1:
        raise SystemExit("Ambiguous open PRs.")
    if rows:
        pr = rows[0]
    elif existing_only:
        raise SystemExit("Recorded draft is no longer open.")
    else:
        pr = json.loads(
            output(
                "gh",
                "api",
                endpoint,
                "-f",
                "base=" + base,
                "-f",
                "head=" + head,
                "-f",
                "title=" + title,
                "-f",
                "body=" + body,
                "-F",
                "draft=" + str(draft).lower(),
            )
        )
    verify_pull(pr, repo, base, head)
    return pr


def verify_pull(pr, repo, base, head):
    """Require an open PR with both named branches in the expected repository."""
    if pr["state"] != "open" or any(
        pr[key]["ref"] != branch or pr[key]["repo"]["full_name"] != repo
        for key, branch in [("base", base), ("head", head)]
    ):
        raise SystemExit("Unexpected PR direction or state.")


def replacement(repo, number, main, merged, already=False):
    """Return a verified successor draft at the specified main and curated tips.

    Accept the initial placeholder while assigning the creation-time title. Fetch
    again after any rename and verify the draft, title and both revisions.
    """
    placeholder = f"Checkpoint after #{number}"
    pr = pull(
        repo,
        "curated",
        "main",
        placeholder,
        f"Standing checkpoint after #{number}.",
        True,
        already,
    )
    title = tag_name({"createdAt": pr["created_at"]})
    if (
        not pr["draft"]
        or pr["head"]["sha"] != main
        or pr["base"]["sha"] != merged
        or pr["title"] not in (placeholder, title)
    ):
        raise SystemExit("Inspect unexpected replacement PR before proceeding.")
    endpoint = f"repos/{repo}/pulls/{pr['number']}"
    if pr["title"] != title:
        output(
            "gh",
            "api",
            "--method",
            "PATCH",
            endpoint,
            "-f",
            "title=" + title,
            "--silent",
        )
    result = json.loads(output("gh", "api", endpoint))
    verify_pull(result, repo, "curated", "main")
    if (
        not result["draft"]
        or result["title"] != title
        or result["head"]["sha"] != main
        or result["base"]["sha"] != merged
    ):
        raise SystemExit("Replacement verification failed.")
    return result


def complete(number, model, inspect):
    """Finish a merged PR using the supplied inspection callback.

    Fetch and verify the result before publishing the tag. Recover interrupted journal
    work and local fast-forwards, then use committed markers to avoid recording
    completion or the successor draft twice.
    """
    if turn.git("rev-parse", "--show-prefix").strip() or turn.git(
        "branch", "--show-current"
    ).strip() not in (b"main", b""):
        raise SystemExit(
            "Run from repository root on main or a detached chat checkout."
        )
    with phase("Verification and tag"):
        turn.git("fetch", "origin", "main", "curated")
        result = inspect(number, False, True)
        if not result:
            raise SystemExit("Expected an already merged PR.")
        pr, main, merged, local, remote = result
        url = pr["url"]
        repo = url.split("github.com/")[-1].split("/pull/")[0]
        if output("git", "remote", "get-url", "origin").removesuffix(".git") not in (
            f"git@github.com:{repo}",
            f"https://github.com/{repo}",
            f"ssh://git@github.com/{repo}",
        ):
            raise SystemExit("Verify origin matches the GitHub repository.")
        tag = tag_name(pr)
        if tips() != {"main": main, "curated": merged}:
            raise SystemExit("Remote tips changed.")
        publish(tag, merged, local, remote)
        turn.parallel.report_status("checkpoint", "merged", url=url, revision=merged)
    with phase("Return to main and completion record"):
        recover(number)
        turn.git(
            "fetch",
            "origin",
            "refs/heads/main:refs/remotes/origin/main",
            "refs/heads/curated:refs/remotes/origin/curated",
        )
        refs = {
            name: output("git", "rev-parse", "origin/" + name)
            for name in ("main", "curated")
        }
        main = refs["main"]
        if turn.dirty() or refs["curated"] != merged:
            raise SystemExit("Checkout or curated changed.")
        if turn.head() != main and ancestor(turn.head(), main):
            turn.git("merge", "--ff-only", main)
        pr_link = f"[PR #{number}]({url})"
        marker = f"Merged checkpoint {pr_link}"
        successor = f"Successor to {pr_link}"
        if turn.head() == merged and main != merged and main == pr["headRefOid"]:
            # Interrupted after the local fast-forward.
            if output("git", "rev-parse", main + "^{tree}") != output(
                "git", "rev-parse", merged + "^{tree}"
            ):
                raise SystemExit("Local and remote trees differ.")
            if tips() != refs:
                raise SystemExit("Remote tips changed.")
            turn.git("push", "origin", "HEAD:refs/heads/main")
            main = merged
        if turn.head() != main or turn.dirty():
            raise SystemExit("Local work diverged. Reconcile before retrying.")
        if not recorded(marker):
            status = synchronize(repo, url, tag, main, merged)
            record(
                f"Record checkpoint #{number}",
                f"{marker} at [commit {merged[:7]}](https://github.com/{repo}/commit/{merged}) with tag `{tag}`. {status}",
                model,
            )
        main = turn.head()
    with phase("Replacement draft and link"):
        guard(main, merged)
        already = recorded(successor)
        draft = replacement(repo, number, main, merged, already)
        link = draft["html_url"]
        turn.parallel.report_status("draft", "verified", url=link, revision=main)
        print("Verified draft", link)
        if already and not recorded(f"]({link})"):
            raise SystemExit("The recorded replacement differs from the current draft.")
        if not already:
            guard(main, merged)
            record(
                f"Record successor of #{number}",
                f"{successor} is draft [PR #{draft['number']}]({link}), titled `{draft['title']}`.",
                model,
            )


def synchronize(repo, url, tag, main, merged):
    """Reconcile checkpoint ancestry and return text for the completion journal.

    Keep main if it already contains the merge. Open or reuse a reverse review for
    content differences. With equal trees, push only a verified fast-forward and stop
    on divergent history.
    """
    if ancestor(merged, main):
        if turn.head() != main or git_remote_main() != main:
            raise SystemExit("Main changed during checkpoint verification.")
        return "Verified checkpoint ancestry on main. No synchronization needed."
    if output("git", "rev-parse", main + "^{tree}") != output(
        "git", "rev-parse", merged + "^{tree}"
    ):
        reason = f"Trees differ for {url} ({tag}). Checked main {main} and curated {merged}. Synchronization awaits a decision."
        guard(main, merged)
        review = pull(
            repo,
            "main",
            "curated",
            f"Review curated → main differences — {tag}",
            reason,
            False,
        )
        turn.parallel.event(
            "synchronization", "decision", url=review["html_url"], merged=merged
        )
        return f"{reason} [Review differences]({review['html_url']})."
    if not ancestor(main, merged):
        raise SystemExit(
            "Equal trees with divergent ancestry. Follow guarded merge procedure."
        )
    turn.git("merge", "--ff-only", merged)
    if (
        turn.head() != merged
        or turn.dirty()
        or tips() != {"main": main, "curated": merged}
    ):
        raise SystemExit("Branch changed before push.")
    turn.git("push", "origin", "HEAD:refs/heads/main")
    if not ancestor(merged, turn.head()) or git_remote_main() != turn.head():
        raise SystemExit("Checkpoint synchronization failed.")
    return "Verified matching trees and checkpoint ancestry on main."
