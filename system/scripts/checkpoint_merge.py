"""Merge an authorized standing checkpoint at a verified main revision.

Bind capture and recovery to the original turn and PR. Recheck readiness and feedback
after capture, then pass the confirmed GitHub merge result to completion.
"""

import json
import re
import subprocess
import sys
import time

import checkpoint
import journal_tools
import turn
from checkpoint import output
from checkpoint_finish import complete, phase


def ready(number, pr):
    """Poll briefly for mergeability and acceptable check results.

    Revalidate PR identity, branches and revisions on refresh. Stop immediately on
    conflicts, unexpected states or failed checks. Exhausting the retry delays leaves
    the merge pending.
    """
    identity = (
        "url",
        "title",
        "headRefOid",
        "baseRefOid",
        "headRefName",
        "baseRefName",
    )
    current = pr
    for delay in (0, 1, 2, 4, 8, 12):
        if delay:
            time.sleep(delay)
        if delay or pr["isDraft"]:
            current = checkpoint.snapshot(number)
        if (
            current["state"] != "OPEN"
            or current["isDraft"]
            or current["isCrossRepository"]
            or any(current[key] != pr[key] for key in identity)
        ):
            raise SystemExit("PR changed while waiting for readiness.")
        if current["mergeable"] == "CONFLICTING":
            raise SystemExit("Merge conflict. Inspect the PR.")
        pending = []
        for check in current["statusCheckRollup"]:
            state = check.get("conclusion") or check.get("state") or check.get("status")
            if state in ("SUCCESS", "SKIPPED", "NEUTRAL"):
                continue
            label = check.get("name") or check.get("context")
            if state not in (
                "QUEUED",
                "PENDING",
                "IN_PROGRESS",
                "WAITING",
                "REQUESTED",
                "EXPECTED",
            ):
                raise SystemExit(f"Check needs attention: {label} ({state})")
            pending.append(label)
        if current["mergeable"] == "MERGEABLE" and not pending:
            return
    raise SystemExit(
        f"Readiness still uncertain: {current['mergeable']}, pending {pending}. Retry by number."
    )


def merge(args):
    """Capture the checkpoint request, merge its exact head and finish the checkpoint.

    Resume a matching pending capture or recognize its commit by parent and message.
    Mark a draft ready before polling. Require an empty feedback report for automatic
    merging. A retry naming an already merged PR goes directly to completion.
    """
    if (
        not re.fullmatch("[0-9a-f]{40}", args.head)
        or output("git", "rev-parse", "--show-prefix")
        or output("git", "branch", "--show-current") not in ("main", "")
    ):
        raise SystemExit(
            "Supply the full turn HEAD from the repository root on main or a detached chat checkout."
        )
    if args.number is None:
        if turn.head() != args.head:
            raise SystemExit("For recovery supply the original PR number.")
        rows = checkpoint.standing()
        if len(rows) != 1:
            raise SystemExit("Expected one standing PR.")
        args.number = rows[0]["number"]
    number = args.number
    print(
        f"Recovery: checkpoint.py {number} --merge --head {args.head} --model MODEL",
        flush=True,
    )
    args.subject = f"Record checkpoint request for PR #{number}"
    message = turn.commit_message(args.subject, args.model)
    with phase("Checkpoint preparation"):
        info = checkpoint.snapshot(number)
        repo = info["url"].split("github.com/")[-1].split("/pull/")[0]
        if output("git", "remote", "get-url", "origin").removesuffix(".git") not in (
            f"git@github.com:{repo}",
            f"https://github.com/{repo}",
            f"ssh://git@github.com/{repo}",
        ):
            raise SystemExit("Verify origin matches the PR repository.")
        if info["state"] == "MERGED":
            complete(number, args.model, checkpoint.inspect)
            return
        if (
            info["state"] != "OPEN"
            or info["isCrossRepository"]
            or info["headRefName"] != "main"
            or info["baseRefName"] != "curated"
        ):
            raise SystemExit("Expected an open main to curated PR.")
        path = turn.state_path(args.head)
        if path.exists():
            state = json.loads(path.read_text())
            if state["message"] != message or state["head"] != args.head:
                raise SystemExit("Unrelated turn finish pending.")
            turn.resume(args)
            info = checkpoint.snapshot(number)
        if turn.dirty():
            raise SystemExit(
                "Preserve outstanding changes before automated capture. Use manual steps for mixed turns."
            )
        pr = checkpoint.inspect(number, False, preparing=True, current=info)
        if not pr or pr["headRefOid"] != turn.head() or pr["url"] != info["url"]:
            raise SystemExit("Check the title and local and remote revisions.")
        needs_capture = turn.head() == args.head
        if not needs_capture and (
            output("git", "show", "-s", "--format=%P", "HEAD") != args.head
            or output("git", "show", "-s", "--format=%B", "HEAD") != message
        ):
            raise SystemExit(
                "HEAD is not the original checkpoint capture. Reconcile before continuing."
            )
        if needs_capture:
            journal_tools.ready()
        if pr["isDraft"]:
            output("gh", "pr", "ready", str(number), "--repo", repo)
        ready(number, pr)
        if needs_capture:
            if turn.dirty():
                raise SystemExit("Checkout changed before capture.")
            turn.finish(args)
    with phase("Final checks and merge"):
        revision = turn.head()
        final = (
            pr
            if revision == pr["headRefOid"]
            else checkpoint.inspect(number, False, preparing=True)
        )
        if (
            not final
            or final["headRefOid"] != revision
            or final["baseRefOid"] != pr["baseRefOid"]
            or final["url"] != pr["url"]
            or turn.dirty()
        ):
            raise SystemExit("PR or checkout changed after capture.")
        if final is not pr:
            ready(number, final)
        subprocess.run(
            [
                sys.executable,
                "system/scripts/ritual-reports.py",
                "feedback",
                "--pr",
                str(number),
                "--head",
                revision,
                "--require-empty",
                final["title"],
                final["baseRefOid"],
            ],
            check=True,
        )
        result = json.loads(
            output(
                "gh",
                "api",
                "--method",
                "PUT",
                f"repos/{repo}/pulls/{number}/merge",
                "-f",
                "merge_method=merge",
                "-f",
                f"sha={revision}",
                "-f",
                f"commit_message=Checkpoint {final['title']}\n\nModel: {args.model}",
            )
        )
        if not result.get("merged") or not result.get("sha"):
            raise SystemExit(
                "Merge unconfirmed. Inspect the original PR before retrying."
            )
        print("Merged", number, result["sha"], flush=True)

    def verified_merge(number, manual, complete):
        """Bind the completion inspection to this API response and submitted head.

        Reject a different curated tip or PR revision before completion can publish a
        tag.
        """
        checked = checkpoint.inspect(number, manual, complete)
        if (
            not checked
            or checked[2] != result["sha"]
            or checked[0]["headRefOid"] != revision
        ):
            raise SystemExit("Merge result differs from the verified revision.")
        return checked

    complete(number, args.model, verified_merge)
