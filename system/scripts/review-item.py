"""Verify an implementation commit and print the links for its review item.

Check that the commit belongs to the open standing PR. Each commit gets a review of its
own, so the script takes only one. Write the review item itself by hand, because its
place and wording take judgment.
"""

import argparse
import os
import re

from checkpoint import output, standing
from items import ROOT


def review_links(commit):
    """Return Markdown links to the standing PR and to the commit's diff in it.

    Stop unless exactly one standing PR is open and contains the commit.
    """
    if not re.fullmatch("[0-9a-f]{7,40}", commit):
        raise SystemExit("Provide a commit SHA with 7 to 40 characters.")
    sha = output("git", "rev-parse", "--verify", commit + "^{commit}")
    prs = standing()
    if len(prs) != 1:
        raise SystemExit("Expected one standing PR.")
    url = prs[0]["url"]
    repo = url.split("github.com/")[1].split("/pull/")[0]
    published = output(
        "gh",
        "api",
        "--paginate",
        f"repos/{repo}/pulls/{prs[0]['number']}/commits",
        "--jq",
        ".[].sha",
    ).splitlines()
    if sha not in published:
        raise SystemExit(f"Commit {sha[:7]} is not in the standing PR. Push first.")
    return f"[PR #{prs[0]['number']}]({url}), [commit {sha[:7]}]({url}/commits/{sha})"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit", help="the one commit that the review covers")
    args = parser.parse_args()
    os.chdir(ROOT)
    print(review_links(args.commit))
