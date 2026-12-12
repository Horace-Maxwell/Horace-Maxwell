#!/usr/bin/env python3
"""Pull every number the profile shows, live, with the GitHub CLI (and PyPI's JSON API).

Writes, next to this file:
  data.json       contribution calendar (GraphQL, as returned)
  languages.json  bytes per language summed over owned, non-fork repos (totals only, no repo
                  names, so a private repo never leaks into the public folder)
  live.json       stars, release counts, installer downloads and versions

Runs daily in .github/workflows/refresh.yml. With the workflow's own token it sees public repos
only; a token in the PROFILE_TOKEN secret that can read private repos adds them to the language
totals (nothing else changes). Locally it uses whatever `gh` is logged in as; set PUBLIC_ONLY=1
to get exactly what the workflow sees.

usage: python3 src/fetch.py
"""
import json, os, re, subprocess, urllib.request
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
USER = "Horace-Maxwell"
CAL_Q = ('{user(login:"%s"){contributionsCollection{contributionCalendar{totalContributions '
         'weeks{contributionDays{date contributionCount}}}}}}' % USER)

# Releases shipped: every published release in a public repo, except paper archives
# (ai4math-results publishes papers for Zenodo, not software).
NOT_SOFTWARE = {"ai4math-results"}

# Installer downloads, one file counted per install. Anything else (component archives that one
# macOS install pulls ~8 of, wheels, update manifests, signatures, checksums, blockmaps) is left out.
INSTALLERS = {
    "Horosa-Windows": r"^Horosa-Setup-.*\.exe$",
    "Horosa-MacOS": r"^Horosa-(Installer|Desktop)-.*\.(pkg|zip|dmg)$",
    "Horosa-Linux": r"^Horosa-Desktop-linux-.*\.(AppImage|deb)$",  # the runtime tarball is a component
    "horosa-skill": r"^horosa-runtime-(win32|darwin|linux)-.*\.(zip|tar\.gz)$",
    "Moira_APP_MacOS_ARM": r"^Moira.*\.(dmg|exe|zip)$",
    "Horosa-PhoneAPP-Mac": r"\.dmg$",
}

PYPI = ["factpack"]
AI_WIKI = ("AI-Wiki", "docs/coverage.json")  # written topics = actual.bilingualTopics


def gh(*args):
    return subprocess.run(["gh", "api", *args], capture_output=True, text=True, check=True).stdout


def lines(*args):
    return [l for l in gh(*args).splitlines() if l.strip()]


def main():
    (HERE / "data.json").write_text(gh("graphql", "-f", f"query={CAL_Q}"))

    repos = json.loads(gh("--paginate", "--slurp", f"users/{USER}/repos?per_page=100&type=owner"))
    repos = [r for page in repos for r in page if not r["fork"]]
    public = sorted(r["name"] for r in repos)

    # languages: public repos, plus private ones if the token can list them
    names = set(public)
    if os.environ.get("PUBLIC_ONLY") != "1":
        try:
            names |= set(lines("--paginate", "user/repos?per_page=100&affiliation=owner",
                               "--jq", ".[] | select(.fork|not) | .name"))
        except subprocess.CalledProcessError:
            pass  # the workflow's own token cannot list a user's repos: public only
    tot = Counter()
    for n in sorted(names):
        tot.update(json.loads(gh(f"repos/{USER}/{n}/languages")))
    scope = "public and private" if len(names) > len(public) else "public"
    (HERE / "languages.json").write_text(json.dumps(
        {"scope": f"owned {scope} repos, forks excluded", "repos": len(names),
         "bytes": dict(tot.most_common())}, indent=1) + "\n")

    stars = {r["name"]: r["stargazers_count"] for r in repos}
    releases, downloads = {}, {}
    for n in public:
        rel = json.loads(gh("--paginate", "--slurp", f"repos/{USER}/{n}/releases?per_page=100"))
        rel = [x for page in rel for x in page if x.get("published_at") and not x["draft"]]
        if rel and n not in NOT_SOFTWARE:
            releases[n] = len(rel)
        if n in INSTALLERS:
            pat = re.compile(INSTALLERS[n])
            downloads[n] = sum(a["download_count"] for x in rel for a in x["assets"] if pat.search(a["name"]))

    versions = {}
    for p in PYPI:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{p}/json", timeout=30) as r:
            versions[p] = json.load(r)["info"]["version"]

    cov = json.loads(subprocess.run(
        ["gh", "api", f"repos/{USER}/{AI_WIKI[0]}/contents/{AI_WIKI[1]}",
         "-H", "Accept: application/vnd.github.raw"], capture_output=True, text=True, check=True).stdout)

    live = {
        "stars": stars, "stars_total": sum(stars.values()),
        "releases": releases, "releases_total": sum(releases.values()),
        "downloads": downloads, "downloads_total": sum(downloads.values()),
        "versions": versions,
        "ai_wiki_topics": cov["actual"]["bilingualTopics"],
    }
    (HERE / "live.json").write_text(json.dumps(live, indent=1, sort_keys=True) + "\n")
    print(f"languages: {len(names)} {scope} repos; stars {live['stars_total']}; "
          f"releases {live['releases_total']}; downloads {live['downloads_total']}; "
          f"versions {versions}; AI Wiki topics {live['ai_wiki_topics']}")


if __name__ == "__main__":
    main()
