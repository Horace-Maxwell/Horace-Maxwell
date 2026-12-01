# Images in the profile README

The SVGs in `assets/` are drawn by `render.py` from the JSON files here. No third-party stats service is used.

```bash
python3 src/fetch.py    # refresh data.json, languages.json, releases.json from GitHub (needs gh, logged in)
python3 src/render.py   # redraw assets/name, cal, made, shipped (dark + light)
```

`stats.json` holds the numbers GitHub cannot report and is edited by hand: installer downloads are counted one file per install.
