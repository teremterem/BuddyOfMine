"""Report PR feedback or Git divergence."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

from checkpoint import output, standing
from parallel import report_status


def feedback(number=None, head=None, ready=None):
    """Collect review, conversation and thread data for a standing PR revision.

    Fetch independent inventories concurrently, then verify the head and GraphQL
    pagination. When ready supplies an expected title and base SHA, require a non-
    draft PR with no feedback before automatic merging.
    """
    report_status("feedback", "pending", reason="Inventory incomplete")
    if number is None:
        prs = standing()
        if len(prs) != 1:
            raise SystemExit("Expected one standing PR.")
        number = prs[0]["number"]
    repo = output(
        "gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"
    )
    owner, name = repo.split("/")
    root = f"repos/{repo}/pulls/{number}"

    def verify():
        """Fetch the PR and return its head SHA after checking direction and state.

        Enforce any supplied revision and readiness constraints against this fresh
        response.
        """
        pr = json.loads(output("gh", "api", root))
        if ready and (
            pr["draft"] or pr["title"] != ready[0] or pr["base"]["sha"] != ready[1]
        ):
            raise SystemExit("Draft status, title or base changed.")
        if (
            pr["state"] != "open"
            or pr["head"]["ref"] != "main"
            or pr["base"]["ref"] != "curated"
            or pr["head"]["repo"]["full_name"] != repo
            or (head and head != pr["head"]["sha"])
        ):
            raise SystemExit("Standing PR or revision changed. Refresh checks.")
        return pr["head"]["sha"]

    revision = head or verify()
    query = """query($owner:String!, $repo:String!, $number:Int!, $endCursor:String) {
      repository(owner:$owner,name:$repo){pullRequest(number:$number){
        reviewThreads(first:100,after:$endCursor){pageInfo{hasNextPage endCursor}
          nodes{id isResolved comments(first:1){nodes{databaseId}}}}}}}"""
    requests = [
        ("user", "--jq", ".login"),
        (
            root + "/reviews",
            "--paginate",
            "--jq",
            ".[] | {user:.user.login,state,body,html_url}",
        ),
        (
            f"repos/{repo}/issues/{number}/comments",
            "--paginate",
            "--jq",
            ".[] | {user:.user.login,body,html_url}",
        ),
        (
            "graphql",
            "--paginate",
            "--slurp",
            "-f",
            "query=" + query,
            "-f",
            "owner=" + owner,
            "-f",
            "repo=" + name,
            "-F",
            f"number={number}",
        ),
        (
            root + "/comments",
            "--paginate",
            "--jq",
            ".[] | {id,in_reply_to_id,user:.user.login,body,html_url}",
        ),
    ]
    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        login, reviews, conversation, threads, replies = pool.map(
            lambda args: output("gh", "api", *args), requests
        )
    if verify() != revision:
        raise SystemExit("Head changed during feedback collection.")
    pages = json.loads(threads)
    if (
        not pages
        or any(page.get("errors") for page in pages)
        or pages[-1]["data"]["repository"]["pullRequest"]["reviewThreads"]["pageInfo"][
            "hasNextPage"
        ]
    ):
        raise SystemExit("Incomplete feedback inventory.")
    present = bool(
        reviews
        or conversation
        or replies
        or any(
            page["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
            for page in pages
        )
    )
    report_status(
        "feedback", "inspect" if present else "empty", revision=revision, pr=number
    )
    print("Authenticated reviewer:", login, "PR", number, revision)
    print(reviews, conversation, sep="\n")
    for page in pages:
        for thread in page["data"]["repository"]["pullRequest"]["reviewThreads"][
            "nodes"
        ]:
            print("Thread", json.dumps(thread))
    print(replies)
    if ready and present:
        raise SystemExit(
            "Read feedback before continuing under the merge ritual. Capture is already pushed."
        )


def recovery():
    """Print local ahead and behind counts and whether the index has conflicts.

    Compare against the last fetched origin/main without fetching or merging.
    """
    ahead, behind = output(
        "git", "rev-list", "--left-right", "--count", "main...origin/main"
    ).split()
    conflicts = bool(output("git", "ls-files", "--unmerged"))
    print(
        f"Compared with fetched origin/main: {ahead} ahead, {behind} behind; unresolved conflicts: {conflicts}."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", choices=["feedback", "recovery"])
    parser.add_argument("--pr", type=int)
    parser.add_argument("--head")
    parser.add_argument("--require-empty", nargs=2, metavar=("TITLE", "BASE_SHA"))
    args = parser.parse_args()
    if args.report == "feedback":
        feedback(args.pr, args.head, args.require_empty)
    else:
        recovery()
