#!/usr/bin/env python3
"""Pull the live inputs for the dashboard with the GitHub CLI.

Writes, next to this file:
  data.json       contribution calendar (GraphQL, as returned)
  languages.json  bytes per language summed over every owned, non-fork repo (totals only,
                  no repo names, so private repos never leak into the public folder)
  releases.json   publish timestamps of software releases per lane (public repos)

Numbers that are agreed facts (stars, downloads, tests...) live in stats.json and are edited
by hand; this script only refreshes what GitHub can tell us directly.

usage: python3 src/fetch.py [--cutoff 2026-12-01T04:00:00Z]
"""
import argparse, json, subprocess
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
USER = "Horace-Maxwell"
CAL_Q = ('{user(login:"%s"){contributionsCollection{contributionCalendar{totalContributions '
         'weeks{contributionDays{date contributionCount}}}}}}' % USER)
# Release lanes (anything with a publish time counts, as in the FACTS.md snapshot). ai4math-results publishes paper archives for Zenodo, not software, so it is
# not part of the "releases shipped" count (FACTS.md: 385).
LANES = [
    ("Horosa · macOS", ["Horosa-Web-App-comprehensively-improved-MacOS"]),
    ("horosa-skill", ["horosa-skill"]),
    ("Horosa · Windows", ["Horosa-Web-App-comprehensively-improved-Windows"]),
    ("UI-Evaluator", ["UI-Evaluator"]),
    ("others", ["Moira_APP_MacOS_ARM", "Easy-SillyTavern", "factpack", "Horosa-PhoneAPP-Mac"]),
]


def gh(*args):
    return subprocess.run(["gh", "api", *args], capture_output=True, text=True, check=True).stdout


def lines(*args):
    return [l for l in gh(*args).splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", default=None, help="ignore releases published at or after this UTC time")
    a = ap.parse_args()

    (HERE / "data.json").write_text(gh("graphql", "-f", f"query={CAL_Q}"))

    # every owned repo the token can see; private ones only add to the totals
    names = set(lines("--paginate", f"users/{USER}/repos?per_page=100&type=owner",
                      "--jq", ".[] | select(.fork|not) | .name"))
    try:
        names |= set(lines("--paginate", "user/repos?per_page=100&affiliation=owner",
                           "--jq", ".[] | select(.fork|not) | .name"))
    except subprocess.CalledProcessError:
        pass  # token without repo scope: public repos only
    tot = Counter()
    for n in sorted(names):
        tot.update(json.loads(gh(f"repos/{USER}/{n}/languages")))
    (HERE / "languages.json").write_text(json.dumps(
        {"scope": "all owned repos, public and private, forks excluded", "repos": len(names),
         "bytes": dict(tot.most_common())}, indent=1))

    lanes = []
    for label, repos in LANES:
        stamps = []
        for r in repos:
            stamps += lines("--paginate", f"repos/{USER}/{r}/releases?per_page=100",
                            "--jq", ".[] | select(.published_at != null) | .published_at")
        if a.cutoff:
            stamps = [s for s in stamps if s < a.cutoff]
        lanes.append({"label": label, "repos": repos, "published": sorted(stamps)})
    (HERE / "releases.json").write_text(json.dumps({"cutoff": a.cutoff, "lanes": lanes}, indent=1))
    print("calendar, languages (%d repos), releases (%s)" % (
        len(names), ", ".join(f"{l['label']} {len(l['published'])}" for l in lanes)))


if __name__ == "__main__":
    main()
