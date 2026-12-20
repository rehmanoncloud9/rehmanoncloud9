# Source
- `update_github_stats.py` (stdlib only) queries GitHub's GraphQL API, writes `../data/github-activity.json`, renders `../assets/github-proof.svg` (linear weekly sum, partial-week indicator), and updates the marked stats block in `../README.md`. Runs automatically every Monday via `.github/workflows/update-stats.yml` (`--offline` regenerates from local JSON).
- `render_readme_assets.py` regenerates the static editorial WebP/PNG plates in `../assets/` using the self-contained fonts and pre-cropped screenshots in `src/assets/` (no external repo required). Supports `--only hero` and env vars `CHROME_BIN`, `CHROME_NO_SANDBOX=1`.
- `assets/` holds vendored minimal fonts + pre-cropped screenshots (`~454 KB`).
- `film/` holds the earlier 30 s promo film source (`film.html`, `audio.py`, `render.js`).
