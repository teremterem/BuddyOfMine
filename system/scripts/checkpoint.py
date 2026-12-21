"""Inspect the standing checkpoint or dispatch an explicit merge or completion.

The default report compares GitHub metadata with remote branches, tags and local
history. Mutation modes delegate to separate modules so inspection alone never
publishes a checkpoint.
"""

import argparse
import json
import subprocess
from datetime import datetime

from notebook import github_url, notebook_time


def output(*args):
    """Return trimmed command output or stop with a short command diagnostic.

    Capture both streams and report the command prefix and exit code on failure.
    """
    p = subprocess.run(args, check=False, capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(
            f"{args[0]} {args[1]} failed ({p.returncode}). Check access and fetched revisions."
        )
    return p.stdout.strip()


def private_repo():
    """Resolve the notebook from origin and reject redirects or public targets."""
    repo = github_url().removeprefix("https://github.com/")
    info = json.loads(
        output("gh", "repo", "view", repo, "--json", "nameWithOwner,isPrivate")
    )
    if info.get("nameWithOwner") != repo or info.get("isPrivate") is not True:
        raise SystemExit("Verify that origin names the private notebook directly.")
    return repo


def verify_pr(repo, number, pr):
    """Reject a response for another repository or pull request."""
    if pr.get("url") != f"https://github.com/{repo}/pull/{number}":
        raise SystemExit("Pull request does not match the notebook origin.")
    return pr


def standing():
    """List open same-repository PRs from main into curated.

    Return GitHub records with numbers and URLs so callers can handle zero or multiple
    matches before selecting a checkpoint.
    """
    repo = private_repo()
    rows = json.loads(
        output(
            "gh",
            "pr",
            "list",
            "--repo",
            repo,
            "--base",
            "curated",
            "--head",
            "main",
            "--state",
            "open",
            "--json",
            "number,url,isCrossRepository",
        )
    )
    return [verify_pr(repo, p["number"], p) for p in rows if not p["isCrossRepository"]]


def tag_name(pr):
    """Format the PR creation instant as the notebook’s checkpoint title and tag.

    Include the UTC offset in effect at creation so retries across clock changes
    derive the same name.
    """
    return notebook_time(datetime.fromisoformat(pr["createdAt"])).strftime(
        "%Y-%m-%dT%H%M%S%z"
    )


def matches_timestamp(title, tag):
    """Allow an optional description after the verified creation timestamp."""
    return title == tag or (
        title.startswith(tag + " ") and bool(title[len(tag) :].strip())
    )


def ancestor(a, b):
    """Test whether commit a is reachable from b using local history.

    Treat Git's negative ancestry result separately from an error reading history.
    """
    rc = subprocess.run(
        ["git", "merge-base", "--is-ancestor", a, b], check=False, capture_output=True
    ).returncode
    if rc > 1:
        raise SystemExit("Missing history. Fetch origin main and curated, then retry.")
    return rc == 0


def snapshot(number):
    """Fetch one PR's branch tips, merge metadata and reported checks as a dict."""
    fields = (
        "url,title,createdAt,state,baseRefName,headRefName,isCrossRepository,"
        "headRefOid,baseRefOid,isDraft,mergeCommit,mergeable,statusCheckRollup"
    )
    repo = private_repo()
    pr = json.loads(
        output("gh", "pr", "view", str(number), "--repo", repo, "--json", fields)
    )
    return verify_pr(repo, number, pr)


def inspect(number, manual, complete=False, preparing=False, current=None):
    """Report checkpoint state and optionally return verified inputs for the next step.

    Use current when supplied to reuse a PR snapshot. Preparation returns an open PR
    after title and tip checks. Completion returns the merged PR, branch tips and
    local and remote tag targets after verifying merge structure. Manual inspection
    tests a prospective merge when curated ancestry is missing.
    """
    pr = current or snapshot(number)
    if (
        pr["isCrossRepository"]
        or pr["baseRefName"] != "curated"
        or pr["headRefName"] != "main"
        or pr["state"] not in {"OPEN", "MERGED"}
        or (manual and pr["state"] != "MERGED")
    ):
        raise SystemExit("Unexpected PR state or branches for this checkpoint.")
    tag = tag_name(pr)
    ref = "refs/tags/" + tag
    output("git", "check-ref-format", ref)
    refs = dict(
        line.split()[::-1]
        for line in output(
            "git",
            "ls-remote",
            "origin",
            "refs/heads/main",
            "refs/heads/curated",
            ref,
            ref + "^{}",
        ).splitlines()
    )
    # An annotated tag has its own object ID. Compare the peeled commit instead.
    remote = refs.get(ref + "^{}", refs.get(ref))
    local = output("git", "tag", "--list", tag)
    if local:
        local = output("git", "rev-parse", ref + "^{}")
    merged = (pr["mergeCommit"] or {}).get("oid") if pr["state"] == "MERGED" else None
    print(pr["url"], pr["state"], "head", pr["headRefOid"], "expected tag", tag)
    print(
        "Mergeability:",
        pr["mergeable"],
        "Reported checks:",
        json.dumps(
            [
                (
                    c.get("name") or c.get("context"),
                    c.get("conclusion") or c.get("state") or c.get("status"),
                )
                for c in pr["statusCheckRollup"]
            ]
        ),
    )
    if any(value and value != merged for value in (local, remote)):
        raise SystemExit("Checkpoint tag collision. Inspect before continuing.")
    if not matches_timestamp(pr["title"], tag):
        print("Next: correct the PR title.")
    elif preparing and pr["state"] == "OPEN":
        if any(
            refs.get("refs/heads/" + branch) != pr[field]
            for branch, field in (("main", "headRefOid"), ("curated", "baseRefOid"))
        ):
            raise SystemExit("Remote tips differ from PR. Refresh before proceeding.")
        return pr
    elif pr["state"] == "OPEN":
        print(
            "Next: complete pre-merge checks and capture; verify the head before merging."
        )
    if not merged:
        if pr["state"] == "MERGED":
            raise SystemExit("Missing merge result.")
        return
    main, curated = (refs["refs/heads/" + branch] for branch in ("main", "curated"))
    print(
        "Merge result",
        merged,
        "remote tag",
        remote or "missing",
        "main",
        main,
        "curated",
        curated,
    )
    parents = output("git", "show", "-s", "--format=%P", merged).split()
    regular = len(parents) == 2 and parents[1] == pr["headRefOid"]
    if not regular:
        print(
            "Original head is not the second merge parent. Review history before synchronization."
        )
    if not remote:
        print("Tag step pending: verify and publish the exact merge-result tag.")
    if ancestor(curated, main):
        sync = "curated ancestry already present"
    else:
        tree = output("git", "rev-parse", main + "^{tree}")
        if manual:
            result = subprocess.run(
                ["git", "merge-tree", "--write-tree", main, curated],
                check=False,
                capture_output=True,
            )
            if result.returncode not in (0, 1):
                raise SystemExit("Prospective merge could not be computed.")
            same = (
                result.returncode == 0
                and result.stdout.splitlines()[0].decode() == tree
            )
        else:
            same = output("git", "rev-parse", curated + "^{tree}") == tree
        sync = (
            "equal trees"
            if same
            else "content difference or conflict; follow reverse review procedure"
        )
    print(
        "Return-to-main check:",
        sync,
        "| checkpoint ancestor of main:",
        ancestor(merged, main),
    )
    if complete:
        if not regular or not matches_timestamp(pr["title"], tag) or curated != merged:
            raise SystemExit("Unexpected merge parents, title or curated tip.")
        return pr, main, curated, local, remote
    replacements = standing()
    if not replacements:
        print("Replacement PR pending. Record completion before opening it.")
    for replacement in replacements:
        info = snapshot(replacement["number"])
        print(
            "Replacement",
            replacement["url"],
            "title",
            "verified"
            if matches_timestamp(info["title"], tag_name(info))
            else "needs correction",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", nargs="?", type=int)
    parser.add_argument(
        "--manual", action="store_true", help="Audit a specific user-merged PR"
    )
    parser.add_argument(
        "--complete", action="store_true", help="Finish a verified merged checkpoint"
    )
    parser.add_argument("--model")
    parser.add_argument(
        "--merge", action="store_true", help="Run an explicitly requested checkpoint"
    )
    parser.add_argument("--head", help="Original turn HEAD for --merge")
    args = parser.parse_args()
    if args.merge:
        if (
            args.manual
            or args.complete
            or not args.head
            or not (args.model or "").strip()
        ):
            parser.error(
                "Use --merge with --head and --model only, optionally with NUMBER."
            )
        from checkpoint_merge import merge

        merge(args)
        raise SystemExit
    if args.head:
        parser.error("--head requires --merge")
    if args.complete:
        if not args.number or args.manual or not (args.model or "").strip():
            parser.error("Provide the merged PR number and --model for --complete.")
        from checkpoint_finish import complete

        complete(args.number, args.model, inspect)
        raise SystemExit
    if args.number is None:
        current = standing()
        if args.manual or len(current) != 1:
            parser.error("Supply the checkpoint PR number.")
        args.number = current[0]["number"]
    inspect(args.number, args.manual)
