# Images and numbers in the profile README

Everything here refreshes itself once a day (`.github/workflows/refresh.yml`, 04:23 UTC; it can also be run by hand from the Actions tab). No third-party stats service is used.

```bash
python3 src/fetch.py    # pull live numbers into data.json, languages.json, live.json (needs gh, logged in)
python3 src/render.py   # redraw assets/name, cal, made, shipped (dark + light) and the numbers in README.md
```

- **Contribution calendar**: GitHub's public calendar through yesterday (today is still being counted).
- **Codebase**: bytes per language over owned, non-fork repos. Article text (MDX, Markdown) is left out. The workflow counts public repos; add a read-only token that can see private repos as the `PROFILE_TOKEN` secret to include them.
- **Releases**: every published release in a public repo, except ai4math-results (paper archives, not software).
- **Installer downloads**: one file per install (Windows `.exe`, macOS `.pkg`/`.zip`/`.dmg`, horosa-skill's platform runtime). Component archives, wheels, update manifests, signatures and checksums are not counted. The patterns are in `fetch.py`.
- **Stars**: all owned public repos, forks excluded.
- **README.md**: numbers sit between `<!--n:…-->` and `<!--/n-->` markers (stars, downloads, releases, the FactPack version on PyPI, AI Wiki's written topics from its `docs/coverage.json`). Text outside the markers is never touched.
